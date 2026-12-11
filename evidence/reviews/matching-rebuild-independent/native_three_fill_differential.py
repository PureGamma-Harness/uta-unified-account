"""One fixed synthetic native batch: correctness and query counts, never TPS."""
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
from uta.matching import Matcher, _BOOK_POINT_QUERY, _snapshot_supported
from uta.models import AssetSpec, InstrumentSpec
from uta.reconciliation import reconcile_exchange
from uta.service import ExchangeService
from uta.storage import Database


NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromtimestamp(NOW.timestamp(), tz=tz)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def full_state(exchange):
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
    scan_class = runpy.run_path(str(Path("tests/fixtures/matching_scan_reference.py")))["ScanMatcher"]
    with patch("uta.service.datetime", FrozenDateTime), tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        seed = ExchangeService(Database(folder / "seed.sqlite3"), {"USD": 8}, decision_audit=True)
        seed.publish_market(MarketSnapshot(1, NOW, {"USD": AssetSpec(Decimal(1), Decimal(1))},
            {"BTC-PERP": InstrumentSpec(Decimal(100), Decimal(".1"), Decimal(".05"))}))
        seed.set_kill_switch(False)
        Matcher(seed)
        for name in ("alice", "bob", "carol", "dave"):
            seed.create_account(name)
            seed.deposit(name, "independent-synthetic-fund", "USD", Decimal(10000))
        seed.submit_order("alice", "older-bid", "BTC-PERP", Decimal(3), Decimal(101))
        for index, name in enumerate(("bob", "carol", "dave")):
            seed.submit_order(name, "ask-" + str(index), "BTC-PERP", Decimal(-1), Decimal(100))
        runs = []
        for name, matcher_class in (("scan", scan_class), ("native", Matcher)):
            path = folder / (name + ".sqlite3")
            with sqlite3.connect(seed.database.path) as origin, sqlite3.connect(path) as destination:
                origin.backup(destination)
            path.chmod(0o600)
            exchange = ExchangeService(Database(path), {"USD": 8}, decision_audit=True)
            matcher = matcher_class(exchange)
            before = full_state(exchange)
            statements = []
            ordinary_connect = sqlite3.connect

            def trace_connection(*args, **kwargs):
                connection = ordinary_connect(*args, **kwargs)
                connection.set_trace_callback(statements.append)
                return connection

            eligible = _snapshot_supported(matcher)
            with patch("uta.storage.sqlite3.connect", side_effect=trace_connection):
                result = matcher.match_once("BTC-PERP")
            with exchange.database._using(None) as connection:
                point_plan = [dict(row) for row in connection.execute(
                    "EXPLAIN QUERY PLAN " + _BOOK_POINT_QUERY, ("alice", "older-bid"))]
            verified = matcher.verify(strict=True)
            reconciled = reconcile_exchange(exchange)
            after = full_state(exchange)
            for phase, state in (("before", before), ("after", after)):
                (output / (name + "-" + phase + ".json")).write_bytes(canonical(state) + b"\n")
            (output / (name + "-sql-trace.json")).write_bytes(canonical(statements) + b"\n")
            runs.append({"name": name, "snapshot_eligible": eligible, "result": result,
                "strict_verify": verified, "reconcile_status": reconciled["status"],
                "before_sha256": sha256(canonical(before)).hexdigest(),
                "after_sha256": sha256(canonical(after)).hexdigest(),
                "full_book_queries": sum("SELECT rowid AS book_sequence" in sql and
                                         "WHERE symbol=" in sql for sql in statements),
                "point_queries": sum("SELECT rowid AS book_sequence" in sql and
                                     "WHERE account_id=" in sql for sql in statements),
                "point_query_plan": point_plan})
    result = {"source_commit": source_commit,
        "scope": "one fixed audited native three-fill temporary synthetic batch; no throughput claim",
        "matching_source_sha256": sha256(Path("uta/matching.py").read_bytes()).hexdigest(),
        "before_equal": runs[0]["before_sha256"] == runs[1]["before_sha256"],
        "after_equal": runs[0]["after_sha256"] == runs[1]["after_sha256"],
        "result_equal": runs[0]["result"] == runs[1]["result"],
        "manual_expected_trade_count": 3, "manual_expected_maker_prices": ["101"] * 3,
        "runs": runs, "production_approved": False, "tps_claim": None}
    passed = (result["before_equal"] and result["after_equal"] and result["result_equal"]
              and all(r["result"]["confirmed_trades"] == 3 for r in runs)
              and all([t["price"] for t in r["result"]["trades"]] == ["101"] * 3 for r in runs)
              and not runs[0]["snapshot_eligible"] and runs[1]["snapshot_eligible"]
              and (runs[0]["full_book_queries"], runs[0]["point_queries"]) == (4, 0)
              and runs[1]["full_book_queries"] == 1
              and all(any("SEARCH uta_orders USING INDEX sqlite_autoindex_uta_orders_1" in
                          row["detail"] for row in r["point_query_plan"]) for r in runs))
    result["passed"] = passed
    (output / "first-result.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"source_commit": source_commit, "passed": passed,
                     "runs": [{k: r[k] for k in ("name", "snapshot_eligible", "full_book_queries",
                                                 "point_queries", "after_sha256")} for r in runs]}, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
