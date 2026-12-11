"""Real SQLite state differentials against the frozen public scan matcher.

All databases are private, synthetic and temporary. Query counts describe
selection work; they are not a throughput benchmark.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, Inexact, localcontext
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from uta.market import MarketSnapshot
from uta.matching import (Matcher, _BOOK_POINT_QUERY, _BOOK_QUERY,
                          _TransactionBook, _snapshot_supported)
from uta.models import AssetSpec, InstrumentSpec
from uta.reconciliation import reconcile_exchange
from uta.service import ExchangeService, ServiceError
from uta.storage import Database


ScanMatcher = runpy.run_path(str(Path(__file__).with_name("fixtures") /
                                "matching_scan_reference.py"))["ScanMatcher"]
NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


class FrozenDateTime(datetime):
    calls = 0
    stale_at = None

    @classmethod
    def now(cls, tz=None):
        cls.calls += 1
        value = NOW + (timedelta(minutes=10) if cls.stale_at and cls.calls >= cls.stale_at
                       else timedelta())
        return cls.fromtimestamp(value.timestamp(), tz=tz)


class MatchingSnapshotTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        # Exercise the actual default service clock's code and call graph with
        # deterministic wall time. No service/database/ledger method is replaced.
        self.clock_patch = patch("uta.service.datetime", FrozenDateTime)
        self.clock_patch.start()
        self.addCleanup(self.clock_patch.stop)
        FrozenDateTime.calls, FrozenDateTime.stale_at = 0, None
        self.seed = self.service(self.root / "seed.sqlite3")
        self.publish(self.seed)
        self.seed.set_kill_switch(False)
        Matcher(self.seed)
        for name in ("alice", "bob", "carol", "dave"):
            self.fund(self.seed, name)

    def service(self, path, *, decision_audit=False):
        return ExchangeService(Database(path), {"USD": 8}, decision_audit=decision_audit)

    def publish(self, exchange, version=1, mark="100"):
        exchange.publish_market(MarketSnapshot(version, NOW,
            {"USD": AssetSpec(D(1), D(1))},
            {"BTC-PERP": InstrumentSpec(D(mark), D(".1"), D(".05"))}))

    def fund(self, exchange, name, amount="10000"):
        exchange.create_account(name)
        exchange.deposit(name, "funding", "USD", D(amount))

    def order(self, exchange, account, identifier, quantity, price="100", reduce_only=False):
        return exchange.submit_order(account, identifier, "BTC-PERP", D(quantity), D(price),
                                     reduce_only=reduce_only)

    def state(self, exchange):
        with exchange.database._using(None) as connection:
            schema = [tuple(row) for row in connection.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name")]
            tables = [row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            # Include rowids (price/time authority), all business tables, ledger
            # hashes, event payloads, audit records and AUTOINCREMENT state.
            return schema, {name: [tuple(row) for row in connection.execute(
                'SELECT rowid,* FROM "' + name + '" ORDER BY rowid')] for name in tables}

    def twins(self):
        result = []
        for name, matcher_class in (("scan", ScanMatcher), ("snapshot", Matcher)):
            path = self.root / (name + ".sqlite3")
            with sqlite3.connect(self.seed.database.path) as source, sqlite3.connect(path) as destination:
                source.backup(destination)
            path.chmod(0o600)
            exchange = self.service(path, decision_audit=self.seed.audit is not None)
            matcher = matcher_class(exchange)
            self.assertEqual(_snapshot_supported(matcher), name == "snapshot")
            result.append((exchange, matcher))
        self.assertEqual(self.state(result[0][0]), self.state(result[1][0]))
        return result

    def compare(self, action):
        outcomes, states = [], []
        for exchange, matcher in self.twins():
            FrozenDateTime.calls, FrozenDateTime.stale_at = 0, None
            outcomes.append(action(exchange, matcher))
            FrozenDateTime.stale_at = None
            matcher.verify(strict=True)
            self.assertEqual(reconcile_exchange(exchange)["status"], "passed")
            states.append(self.state(exchange))
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(states[0], states[1])
        return outcomes[1]

    def test_sibling_reduce_only_cancelled_by_other_order_fill_is_reread(self):
        self.order(self.seed, "alice", "open-buy", "2")
        self.order(self.seed, "bob", "open-sell", "-2")
        Matcher(self.seed).match_once("BTC-PERP")
        # An ordinary close consumes capacity reserved by the older reduce-only
        # sibling. _apply_fill's final invalidation cancels that queued sibling.
        self.order(self.seed, "alice", "ordinary-close", "-1", "99")
        self.order(self.seed, "alice", "reduce-sibling", "-2", "100", True)
        self.order(self.seed, "carol", "counterparty", "2", "100")
        def action(exchange, matcher):
            result = matcher.match_once("BTC-PERP")
            self.assertEqual(result["confirmed_trades"], 1)
            sibling = next(row for row in exchange.orders("alice") if row["order_id"] == "reduce-sibling")
            self.assertEqual((sibling["status"], sibling["filled_quantity"]), ("CANCELLED", "0"))
            return result
        self.compare(action)

    def test_second_leg_margin_rejection_rolls_back_then_continues(self):
        self.publish(self.seed, 2, "1")
        self.fund(self.seed, "thin", ".1004")
        self.order(self.seed, "bob", "buy", "2", "1")
        self.order(self.seed, "thin", "bad-sell", "-1", "1")
        self.order(self.seed, "carol", "good-sell", "-2", "1")
        self.publish(self.seed, 3, "2")
        def action(exchange, matcher):
            result = matcher.match_once("BTC-PERP")
            self.assertEqual((result["confirmed_trades"], result["attempts"]), (1, 2))
            self.assertEqual(result["blocked"][0]["account_id"], "thin")
            self.assertEqual(result["trades"][0]["quantity"], "2")
            self.assertEqual(exchange.orders("bob")[0]["filled_quantity"], "2")
            return result
        self.compare(action)

    def test_native_decision_audit_and_legacy_scan_have_identical_complete_state(self):
        self.seed = self.service(self.root / "audited-seed.sqlite3", decision_audit=True)
        self.publish(self.seed)
        self.seed.set_kill_switch(False)
        Matcher(self.seed)
        for account in ("alice", "bob", "carol"):
            self.fund(self.seed, account)
        self.order(self.seed, "alice", "bid", "1.5", "101")
        self.order(self.seed, "bob", "ask-first", "-1", "99")
        self.order(self.seed, "carol", "ask-second", "-1", "100")
        def action(exchange, matcher):
            result = matcher.match_once("BTC-PERP")
            self.assertEqual(result["confirmed_trades"], 2)
            with exchange._transaction() as connection:
                decisions = connection.execute("SELECT COUNT(*) FROM uta_risk_decisions").fetchone()[0]
                self.assertGreater(decisions, 4)
                for row in connection.execute("SELECT execution_decision_id FROM uta_fills"):
                    self.assertIsNotNone(row[0])
            return result
        self.compare(action)

    def test_many_partials_reopen_new_order_and_maker_price(self):
        self.order(self.seed, "alice", "bid-first", "1", "101")
        self.order(self.seed, "bob", "bid-second", "2", "101")
        self.order(self.seed, "carol", "ask-first", "-1.5", "99")
        self.order(self.seed, "dave", "ask-second", "-2", "100")
        def action(exchange, matcher):
            first = matcher.match_once("BTC-PERP", 2)
            self.assertEqual([row["quantity"] for row in first["trades"]], ["1", "0.5"])
            self.assertEqual([row["price"] for row in first["trades"]], ["101", "101"])
            reopened = self.service(Path(exchange.database.path))
            next_matcher = type(matcher)(reopened)
            second = next_matcher.match_once("BTC-PERP")
            self.assertEqual(second["trades"][0]["quantity"], "1.5")
            self.order(reopened, "alice", "later-bid", ".5", "102")
            third = next_matcher.match_once("BTC-PERP")
            self.assertEqual(third["trades"][0]["price"], "100")
            return first, second, third
        self.compare(action)

    def test_exact_high_precision_priority_with_tiny_decimal_context(self):
        self.order(self.seed, "alice", "low", "0.00000001", "100000000000.00000001")
        self.order(self.seed, "bob", "high", "0.00000001", "100000000000.00000002")
        self.order(self.seed, "carol", "ask", "-0.00000002", "100")
        def action(exchange, matcher):
            with localcontext() as context:
                context.prec, context.Emax = 1, 1
                context.traps[Inexact] = True
                result = matcher.match_once("BTC-PERP")
            self.assertEqual([row["buy_order_id"] for row in result["trades"]], ["high", "low"])
            return result
        self.compare(action)

    def test_self_trade_cancels_newer_and_honors_attempt_budget(self):
        self.order(self.seed, "alice", "maker", "-20", "100")
        for index in range(5):
            self.order(self.seed, "alice", "self-" + str(index), "1", "101")
        self.order(self.seed, "bob", "other", "1", "100")
        def action(exchange, matcher):
            first = matcher.match_once("BTC-PERP", 1)
            self.assertEqual((first["attempts"], first["confirmed_trades"], first["batch_exhausted"]), (3, 0, True))
            second = matcher.match_once("BTC-PERP", 1)
            self.assertEqual((second["attempts"], second["confirmed_trades"]), (3, 1))
            self.assertEqual([row["order_id"] for row in first["cancelled_orders"]], ["self-0", "self-1", "self-2"])
            return first, second
        self.compare(action)

    def test_second_leg_transient_rolls_back_then_new_transaction_retries(self):
        self.order(self.seed, "alice", "bid", "1")
        self.order(self.seed, "bob", "ask", "-1")
        def action(exchange, matcher):
            before = self.state(exchange)
            # The real default wall clock can cross market freshness between
            # legs. Expire it at the seller's native _market call.
            FrozenDateTime.calls, FrozenDateTime.stale_at = 0, 4
            blocked = matcher.match_once("BTC-PERP")
            FrozenDateTime.stale_at = None
            self.assertEqual(blocked["confirmed_trades"], 0)
            self.assertEqual(blocked["blocked"][0]["code"], "market_unavailable")
            self.assertEqual(self.state(exchange), before)
            retry = matcher.match_once("BTC-PERP")
            self.assertEqual(retry["confirmed_trades"], 1)
            return blocked, retry
        self.compare(action)

    def test_unexpected_failure_after_prior_trade_rolls_back_whole_batch(self):
        self.order(self.seed, "alice", "bid", "2")
        self.order(self.seed, "bob", "ask-1", "-1")
        self.order(self.seed, "carol", "ask-2", "-1")
        with self.seed._transaction() as connection:
            connection.execute("""CREATE TRIGGER injected_receipt_failure BEFORE INSERT ON uta_matches
                WHEN (SELECT COUNT(*) FROM uta_matches)=1
                BEGIN SELECT RAISE(ABORT,'injected after prior trade'); END""")
        def action(exchange, matcher):
            before = self.state(exchange)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "after prior trade"):
                matcher.match_once("BTC-PERP")
            self.assertEqual(self.state(exchange), before)
            with exchange._transaction() as connection:
                connection.execute("DROP TRIGGER injected_receipt_failure")
            return matcher.match_once("BTC-PERP")
        self.compare(action)

    def test_sql_trace_one_fullbook_and_indexed_fresh_candidates(self):
        self.order(self.seed, "alice", "bid", "3")
        for index, account in enumerate(("bob", "carol", "dave")):
            self.order(self.seed, account, "ask-" + str(index), "-1")
        observations = []
        for exchange, matcher in self.twins():
            statements = []
            connect = sqlite3.connect
            def traced_connect(*args, **kwargs):
                connection = connect(*args, **kwargs)
                connection.set_trace_callback(statements.append)
                return connection
            # Attach instrumentation without replacing any guarded service or
            # database method, or bypassing the selection gate.
            with patch("uta.storage.sqlite3.connect", side_effect=traced_connect):
                result = matcher.match_once("BTC-PERP")
            with exchange._transaction() as connection:
                plan = [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + _BOOK_POINT_QUERY,
                                                            ("alice", "bid"))]
            full = [sql for sql in statements if "SELECT rowid AS book_sequence" in sql and "WHERE symbol=" in sql]
            point = [sql for sql in statements if "SELECT rowid AS book_sequence" in sql and "WHERE account_id=" in sql]
            observations.append((len(full), len(point)))
            self.assertEqual(result["confirmed_trades"], 3)
            self.assertTrue(any("SEARCH uta_orders USING INDEX sqlite_autoindex_uta_orders_1" in detail for detail in plan), plan)
        self.assertEqual(observations[0], (4, 0))
        self.assertEqual(observations[1][0], 1)
        self.assertGreaterEqual(observations[1][1], 6)

    def test_extension_hooks_keep_scan_semantics_for_insert_and_reprice(self):
        self.order(self.seed, "alice", "bid", "3")
        self.order(self.seed, "bob", "first-ask", "-1")
        self.order(self.seed, "carol", "later-ask", "-1", "110")
        def action(exchange, matcher):
            original = exchange._apply_fill
            inserted = False
            def extend(connection, *args):
                nonlocal inserted
                result = original(connection, *args)
                if not inserted:
                    inserted = True
                    connection.execute("UPDATE uta_orders SET limit_price='99' WHERE account_id='carol' AND order_id='later-ask'")
                    exchange._admit_order(connection, "dave", "inserted-ask", "BTC-PERP", D(-1), D(100), reduce_only=False)
                return result
            with patch.object(exchange, "_apply_fill", extend):
                self.assertFalse(_snapshot_supported(matcher))
                result = matcher.match_once("BTC-PERP")
            self.assertEqual([row["sell_order_id"] for row in result["trades"]], ["first-ask", "later-ask", "inserted-ask"])
            return result
        # Direct SQL amendments are extension compatibility evidence, not valid
        # financial audit events. Compare complete states without replay here.
        outcomes, states = [], []
        for exchange, matcher in self.twins():
            outcomes.append(action(exchange, matcher))
            states.append(self.state(exchange))
        self.assertEqual(outcomes[0], outcomes[1])
        self.assertEqual(states[0], states[1])

    def test_candidate_invariants_fail_closed_and_transaction_lifetime(self):
        self.order(self.seed, "alice", "bid", "2")
        mutations = (("rowid", 100), ("account_id", "bob"), ("order_id", "changed"),
                     ("symbol", "OTHER"), ("quantity", "3"),
                     ("limit_price", "101"), ("reduce_only", 1), ("created_at", "changed"),
                     ("filled_quantity", "-1"), ("filled_quantity", "3"))
        for column, value in mutations:
            with self.subTest(column=column, value=value), self.seed._transaction() as connection:
                book = _TransactionBook(connection, "BTC-PERP")
                connection.execute("SAVEPOINT mutation")
                connection.execute('UPDATE uta_orders SET "' + column + '"=? WHERE account_id=? AND order_id=?',
                                   (value, "alice", "bid"))
                with self.assertRaises(ServiceError) as caught:
                    book.best(1)
                self.assertEqual(caught.exception.code, "matching_corruption")
                connection.execute("ROLLBACK TO mutation")
                connection.execute("RELEASE mutation")
        with self.seed._transaction() as connection:
            book = _TransactionBook(connection, "BTC-PERP")
            connection.execute("SAVEPOINT mutation")
            connection.execute("DELETE FROM uta_orders WHERE account_id='alice' AND order_id='bid'")
            with self.assertRaises(ServiceError):
                book.best(1)
            connection.execute("ROLLBACK TO mutation")
            connection.execute("RELEASE mutation")
        # Keep the connection open to check the guard itself, not closed-SQLite
        # behavior after Database has disposed of a completed transaction.
        with sqlite3.connect(self.seed.database.path, isolation_level=None) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("BEGIN IMMEDIATE")
            book = _TransactionBook(connection, "BTC-PERP")
            connection.rollback()
            with self.assertRaises(ServiceError) as caught:
                book.best(1)
            self.assertEqual(caught.exception.code, "matching_corruption")

    def test_zero_remaining_terminal_rows_and_monotonic_partial_refresh(self):
        for index in range(4):
            self.order(self.seed, "alice", "bid-" + str(index), "2")
        with self.seed._transaction() as connection:
            book = _TransactionBook(connection, "BTC-PERP")
            connection.execute("UPDATE uta_orders SET status='CANCELLED' WHERE order_id='bid-0'")
            connection.execute("UPDATE uta_orders SET filled_quantity='2' WHERE order_id='bid-1'")
            self.assertEqual(book.best(1)["order_id"], "bid-2")
            connection.execute("UPDATE uta_orders SET filled_quantity='1',status='PARTIALLY_FILLED' WHERE order_id='bid-2'")
            self.assertEqual(book.best(1)["filled_quantity"], "1")
            connection.execute("UPDATE uta_orders SET filled_quantity='.5' WHERE order_id='bid-2'")
            with self.assertRaises(ServiceError) as caught:
                book.best(1)
            self.assertEqual(caught.exception.code, "matching_corruption")

    def test_public_extensions_conservatively_select_scan(self):
        matcher = Matcher(self.seed)
        self.assertTrue(_snapshot_supported(matcher))
        clock = self.seed.clock
        self.seed.clock = lambda: FrozenDateTime.now(timezone.utc)
        self.assertFalse(_snapshot_supported(matcher))
        self.seed.clock = clock
        with patch.object(ExchangeService, "_risk", wraps=ExchangeService._risk):
            self.assertFalse(_snapshot_supported(matcher))
        with patch.object(self.seed.database, "_connect", wraps=self.seed.database._connect):
            self.assertFalse(_snapshot_supported(matcher))
        with patch.object(self.seed.ledger, "post", wraps=self.seed.ledger.post):
            self.assertFalse(_snapshot_supported(matcher))
        class ExtendedMatcher(Matcher):
            pass
        self.assertFalse(_snapshot_supported(ExtendedMatcher(self.seed)))
        with patch.object(matcher, "_remaining", wraps=matcher._remaining):
            self.assertFalse(_snapshot_supported(matcher))
        self.assertTrue(_snapshot_supported(matcher))
