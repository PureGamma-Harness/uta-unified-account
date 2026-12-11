"""Fresh synthetic DB differential for a class extension before matcher import.

No worker, startup, lease, external database or benchmark is involved.
Invoke from the candidate root with output-directory and exact source commit.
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

sys.path.insert(0, str(Path.cwd()))

from uta.market import MarketSnapshot
from uta.models import AssetSpec, InstrumentSpec
from uta.service import ExchangeService
from uta.storage import Database


NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(NOW.timestamp(), tz=tz)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def state(exchange):
    with exchange.database._using(None) as connection:
        schema = [tuple(row) for row in connection.execute(
            "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {"schema": schema, "tables": {
            name: [tuple(row) for row in connection.execute(
                'SELECT rowid,* FROM "' + name + '" ORDER BY rowid')] for name in tables}}


def main():
    output, source_commit = Path(sys.argv[1]).resolve(), sys.argv[2]
    output.mkdir(parents=True, exist_ok=True)
    if "uta.matching" in sys.modules:
        raise RuntimeError("counterexample requires ordinary first matching import")
    original_fill = ExchangeService._apply_fill

    def extension_fill(self, connection, *args):
        result = original_fill(self, connection, *args)
        if not getattr(self, "_independent_new_order_inserted", False):
            self._independent_new_order_inserted = True
            self._admit_order(connection, "carol", "new-ask", "BTC-PERP",
                              Decimal(-1), Decimal(100), reduce_only=False)
        return result

    # This is the class-extension order which the import-time dynamic baseline
    # must not silently classify as the original native call graph.
    with patch.object(ExchangeService, "_apply_fill", extension_fill):
        from uta.matching import Matcher, _snapshot_supported
        from uta.reconciliation import reconcile_exchange
        scan_class = runpy.run_path(str(Path("tests/fixtures/matching_scan_reference.py")))["ScanMatcher"]
        with patch("uta.service.datetime", FrozenDateTime), tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            seed = ExchangeService(Database(folder / "seed.sqlite3"), {"USD": 8})
            seed.publish_market(MarketSnapshot(1, NOW, {"USD": AssetSpec(Decimal(1), Decimal(1))},
                {"BTC-PERP": InstrumentSpec(Decimal(100), Decimal(".1"), Decimal(".05"))}))
            seed.set_kill_switch(False)
            Matcher(seed)
            for account in ("alice", "bob", "carol"):
                seed.create_account(account)
                seed.deposit(account, "funding", "USD", Decimal(10000))
            seed.submit_order("alice", "bid", "BTC-PERP", Decimal(2), Decimal(100))
            seed.submit_order("bob", "first-ask", "BTC-PERP", Decimal(-1), Decimal(100))
            runs = []
            for name, matcher_class in (("scan", scan_class), ("candidate", Matcher)):
                path = folder / (name + ".sqlite3")
                with sqlite3.connect(seed.database.path) as origin, sqlite3.connect(path) as destination:
                    origin.backup(destination)
                path.chmod(0o600)
                exchange = ExchangeService(Database(path), {"USD": 8})
                matcher = matcher_class(exchange)
                before = state(exchange)
                eligible = _snapshot_supported(matcher)
                result = matcher.match_once("BTC-PERP")
                verification = matcher.verify(strict=True)
                reconciliation = reconcile_exchange(exchange)
                after = state(exchange)
                for phase, value in (("before", before), ("after", after)):
                    (output / (name + "-" + phase + ".json")).write_bytes(encoded(value) + b"\n")
                runs.append({"name": name, "snapshot_eligible": eligible, "result": result,
                             "verify": verification, "reconcile_status": reconciliation["status"],
                             "before_sha256": sha256(encoded(before)).hexdigest(),
                             "after_sha256": sha256(encoded(after)).hexdigest()})
    record = {
        "source_commit": source_commit,
        "matching_source_sha256": sha256(Path("uta/matching.py").read_bytes()).hexdigest(),
        "scope": "first-import class extension; private temporary synthetic SQLite twins",
        "manual_expectation": "class override must select scan and observe newly admitted sell",
        "manual_expected_confirmed_trades": 2,
        "initial_complete_states_equal": runs[0]["before_sha256"] == runs[1]["before_sha256"],
        "result_equal": runs[0]["result"] == runs[1]["result"],
        "final_complete_states_equal": runs[0]["after_sha256"] == runs[1]["after_sha256"],
        "runs": runs, "production_approved": False,
    }
    (output / "first-result.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("source_commit", "initial_complete_states_equal",
                     "result_equal", "final_complete_states_equal")}, sort_keys=True))
    print(json.dumps({r["name"]: {"snapshot_eligible": r["snapshot_eligible"],
                     "confirmed_trades": r["result"]["confirmed_trades"]} for r in runs}, sort_keys=True))
    return 0 if record["result_equal"] and record["final_complete_states_equal"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
