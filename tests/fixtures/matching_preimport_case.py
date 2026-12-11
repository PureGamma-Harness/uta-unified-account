"""Fresh-interpreter matching compatibility cases using private synthetic DBs.

This fixture intentionally imports service and storage before matching. It is
invoked by test_matching_preimport.py, once per process, so import ordering is
part of the regression rather than a reload approximation.
"""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
import sys
import tempfile
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from uta.decision_audit import DecisionAudit
from uta.market import MarketSnapshot
from uta.models import AssetSpec, InstrumentSpec
from uta.service import ExchangeService
from uta.storage import Database, DurableLedger


NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(NOW.timestamp(), tz=tz)


def state(exchange):
    with exchange.database._using(None) as connection:
        schema = [tuple(row) for row in connection.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {"schema": schema, "tables": {
            name: [tuple(row) for row in connection.execute(
                'SELECT rowid,* FROM "' + name + '" ORDER BY rowid')] for name in tables}}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def differential(folder):
    original_fill = ExchangeService._apply_fill

    def extension_fill(self, connection, *args):
        result = original_fill(self, connection, *args)
        if not getattr(self, "_preimport_new_order_inserted", False):
            self._preimport_new_order_inserted = True
            self._admit_order(connection, "carol", "new-ask", "BTC-PERP",
                              Decimal(-1), Decimal(100), reduce_only=False)
        return result

    # This class extension exists before matching's first ordinary import.
    ExchangeService._apply_fill = extension_fill
    from uta.matching import Matcher, _snapshot_supported
    from uta.reconciliation import reconcile_exchange
    scan_class = runpy.run_path(str(ROOT / "tests/fixtures/matching_scan_reference.py"))["ScanMatcher"]

    with patch("uta.service.datetime", FrozenDateTime):
        seed = ExchangeService(Database(folder / "seed.sqlite3"), {"USD": 8})
        seed.publish_market(MarketSnapshot(1, NOW,
            {"USD": AssetSpec(Decimal(1), Decimal(1))},
            {"BTC-PERP": InstrumentSpec(Decimal(100), Decimal(".1"), Decimal(".05"))}))
        seed.set_kill_switch(False)
        Matcher(seed)
        for account in ("alice", "bob", "carol"):
            seed.create_account(account)
            seed.deposit(account, "funding", "USD", Decimal(10000))
        seed.submit_order("alice", "bid", "BTC-PERP", Decimal(2), Decimal(100))
        seed.submit_order("bob", "first-ask", "BTC-PERP", Decimal(-1), Decimal(100))
        runs = []
        before_states, after_states = [], []
        for name, matcher_class in (("scan", scan_class), ("candidate", Matcher)):
            path = folder / (name + ".sqlite3")
            with sqlite3.connect(seed.database.path) as source, sqlite3.connect(path) as destination:
                source.backup(destination)
            path.chmod(0o600)
            exchange = ExchangeService(Database(path), {"USD": 8})
            matcher = matcher_class(exchange)
            before_states.append(state(exchange))
            eligible = _snapshot_supported(matcher)
            result = matcher.match_once("BTC-PERP")
            verification = matcher.verify(strict=True)
            reconciliation = reconcile_exchange(exchange)
            after_states.append(state(exchange))
            runs.append({"name": name, "snapshot_supported": eligible, "result": result,
                         "verification": verification, "reconcile_status": reconciliation["status"],
                         "before_sha256": digest(before_states[-1]),
                         "after_sha256": digest(after_states[-1])})
        return {"runs": runs, "initial_complete_states_equal": before_states[0] == before_states[1],
                "final_complete_states_equal": after_states[0] == after_states[1],
                "results_equal": runs[0]["result"] == runs[1]["result"]}


def gate_case(folder, mode):
    exchange = ExchangeService(Database(folder / "gate.sqlite3"), {"USD": 8},
                               decision_audit=mode == "audit-method")
    calls = []
    if mode == "callable-init":
        original_init = ExchangeService.__init__
        class ForwardInit:
            def __call__(self, *args, **kwargs):
                return original_init(*args, **kwargs)
        # A callable instance has no __code__. Importing matching must compare
        # against the definition-time constructor rather than inspect this hook.
        ExchangeService.__init__ = ForwardInit()
    elif mode in ("service-property", "added-service-property", "method-to-property"):
        name = {"service-property": "product_catalog",
                "added-service-property": "preimport_probe",
                "method-to-property": "_apply_fill"}[mode]
        def getter(self):
            calls.append(name)
            return None
        setattr(ExchangeService, name, property(getter))
    elif mode in ("database-method", "ledger-method", "audit-method"):
        cls, name = {"database-method": (Database, "_connect"),
                     "ledger-method": (DurableLedger, "post"),
                     "audit-method": (DecisionAudit, "record")}[mode]
        original = getattr(cls, name)
        def replacement(*args, **kwargs):
            return original(*args, **kwargs)
        setattr(cls, name, replacement)
    from uta.matching import Matcher, _snapshot_supported
    matcher = Matcher(exchange)
    if mode == "matcher-property":
        def getter(self):
            calls.append("matcher-property")
            return None
        Matcher.preimport_probe = property(getter)
    return {"snapshot_supported": _snapshot_supported(matcher), "getter_calls": calls}


def main():
    if "uta.matching" in sys.modules:
        raise RuntimeError("fixture requires matching's first import in this process")
    mode = sys.argv[1]
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        result = differential(folder) if mode == "class-fill" else gate_case(folder, mode)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
