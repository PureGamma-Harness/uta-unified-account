"""Fresh synthetic inbox observations; no existing authority or observer input."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

from uta.durable_commands import (QueueStore, _QUEUE_HEALTH_SQL,
    _queue_health_metadata, _queue_health_time)
from uta.service import ExchangeService, ServiceError
from uta.storage import Database
from uta.writer_fence import WriterFence


class OpsQueueHealthTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="uta-health-fresh-synthetic-")
        self.addCleanup(temporary.cleanup)
        self.now = datetime(2026, 12, 11, tzinfo=timezone.utc)
        self.database = Database(Path(temporary.name) / "synthetic.sqlite3",
            fence_clock_ns=lambda: 1_000_000_000, fence_boot_id="synthetic-health")
        exchange = ExchangeService(self.database, {"USD": 2}, clock=lambda: self.now)
        exchange.create_account("alice")
        exchange.create_account("bob")
        self.queue = QueueStore(self.database, initialize=True, clock=lambda: self.now)
        fence = WriterFence(self.database)
        fence.enable("fresh-synthetic-health")
        self.writer = ExchangeService(self.database.for_writer(fence.acquire("synthetic-writer", 30)),
            {"USD": 2}, clock=lambda: self.now)

    def health(self, **options):
        return self.queue.ops_queue_health(**options)

    def submit(self):
        return self.queue.enqueue_submit("alice", "submit", "order", "X", "1", "100")

    def corrupt(self, assignments, *, text_bytes=False):
        # Deliberate damage of this test's new database only. Restore the exact
        # original trigger SQL so read-role integrity checks still execute.
        with closing(sqlite3.connect(self.database.path)) as connection, connection:
            triggers = list(connection.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='uta_command_inbox'"))
            for name, _ in triggers:
                connection.execute('DROP TRIGGER "' + name + '"')
            connection.execute("PRAGMA ignore_check_constraints=ON")
            connection.execute("UPDATE uta_command_inbox SET " + ",".join(
                name + ("=CAST(? AS TEXT)" if text_bytes else "=?") for name in assignments), tuple(assignments.values()))
            for _, sql in triggers:
                connection.execute(sql)

    def history(self, count):
        stamp = self.now.isoformat(timespec="microseconds")
        with self.writer.database.transaction() as connection:
            connection.executemany("INSERT INTO uta_command_inbox(command_id,kind,payload,state,enqueued_at) VALUES (?,'SET_HALT','{}','PENDING',?)",
                (("history-" + str(number), stamp) for number in range(count)))
            connection.execute("UPDATE uta_command_inbox SET state='SUCCEEDED',completed_at=?", (stamp,))

    def test_empty_has_fixed_buckets_and_no_oldest(self):
        report = self.health()
        self.assertEqual((report["status"], report["pending"]["status"], report["counts"]["total"]), ("OK", "OK", 0))
        self.assertEqual(sum(len(states) for states in report["kind_state_counts"].values()), 30)
        self.assertTrue(all(value == 0 for states in report["kind_state_counts"].values() for value in states.values()))
        self.assertIsNone(report["pending"]["oldest"])

    def test_single_snapshot_and_read_role_perform_no_writes(self):
        statements, transactions = [], []
        original_read = self.database.read_transaction
        original_validate = self.queue._validate_existing
        @contextmanager
        def observed_read():
            transactions.append(1)
            with original_read() as connection:
                connection.set_trace_callback(statements.append)
                yield connection
                self.assertEqual(connection.total_changes, 0)
        def interleave(connection):
            original_validate(connection)
            self.queue.enqueue_halt("arrived-after-snapshot", False)
        with patch.object(self.database, "read_transaction", observed_read), patch.object(self.queue, "_validate_existing", interleave):
            first = self.health()
        self.assertEqual(len(transactions), 1)
        self.assertEqual(first["counts"]["total"], 0)
        self.assertEqual(self.health()["counts"]["total"], 1)
        self.assertFalse(any(sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER")) for sql in statements))

    def test_oldest_sequence_and_exact_nonnegative_age(self):
        first = self.queue.enqueue_halt("oldest", True)
        self.now += timedelta(seconds=9, microseconds=125000)
        self.queue.enqueue_halt("newer", False)
        report = self.health()
        self.assertEqual(report["pending"]["oldest"], {"status": "OK", "sequence": first["sequence"], "age_seconds": 9.125})
        self.assertEqual(report["pending"]["timing"], {"due": 2, "backoff": 0, "unknown": 0})

    def test_terminal_history_has_no_pending_or_oldest(self):
        self.queue.enqueue_halt("terminal", True)
        self.assertEqual(self.queue.process_one(self.writer)["state"], "SUCCEEDED")
        report = self.health()
        self.assertEqual((report["counts"]["terminal"], report["counts"]["pending"]), (1, 0))
        self.assertEqual(report["kind_state_counts"]["SET_HALT"]["SUCCEEDED"], 1)
        self.assertIsNone(report["pending"]["oldest"])

    def test_paused_submit_keeps_same_account_fifo_and_other_account_progress(self):
        self.submit()
        self.queue.enqueue_cancel("alice", "cancel", "order")
        self.queue.enqueue_repay("alice", "repay", "USD", "1")
        self.queue.enqueue_cancel("bob", "other-account", "missing")
        dispatch = self.health(allow_submit=False)["pending"]["dispatch"]
        self.assertEqual((dispatch["paused_submit"], dispatch["predecessor_blocked"], dispatch["eligible"]), (1, 2, 1))
        self.assertEqual((dispatch["cancel_predecessor_blocked"], dispatch["repay_predecessor_blocked"]), (1, 1))
        self.assertEqual(self.queue.process_one(self.writer, allow_submit=False)["command_id"], "other-account")
        self.assertIsNone(self.queue.process_one(self.writer, allow_submit=False))
        self.assertEqual(self.health()["pending"]["dispatch"]["eligible"], 1)

    def test_null_account_control_lane_has_its_own_predecessor(self):
        self.queue.enqueue_halt("first", True)
        self.queue.enqueue_halt("second", False)
        self.queue.enqueue_cancel("bob", "financial", "missing")
        dispatch = self.health(allow_submit=False)["pending"]["dispatch"]
        self.assertEqual((dispatch["eligible"], dispatch["predecessor_blocked"], dispatch["paused_submit"]), (2, 1, 0))

    def test_backoff_precedes_pause_and_followers_remain_predecessor_blocked(self):
        self.submit()
        self.queue.enqueue_cancel("alice", "cancel", "order")
        future = (self.now + timedelta(seconds=5)).isoformat(timespec="microseconds")
        with self.writer.database.transaction() as connection:
            connection.execute("UPDATE uta_command_inbox SET attempts=1,next_attempt_at=? WHERE command_id='submit'", (future,))
        report = self.health(allow_submit=False)
        self.assertEqual(report["pending"]["timing"], {"due": 1, "backoff": 1, "unknown": 0})
        dispatch = report["pending"]["dispatch"]
        self.assertEqual((dispatch["backoff"], dispatch["predecessor_blocked"], dispatch["paused_submit"]), (1, 1, 0))
        self.now += timedelta(seconds=5)
        dispatch = self.health(allow_submit=False)["pending"]["dispatch"]
        self.assertEqual((dispatch["backoff"], dispatch["paused_submit"]), (0, 1))

    def test_allow_submit_requires_exact_boolean(self):
        for value in (0, 1, None, "false", [], {}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.health(allow_submit=value)

    def test_invalid_and_negative_clocks_are_503_without_details(self):
        for value in (None, 0, "private-error", datetime(2026, 12, 11), datetime(1969, 12, 31, tzinfo=timezone.utc)):
            with self.subTest(value=value), patch.object(self.queue, "clock", return_value=value), self.assertRaises(ServiceError) as caught:
                self.health()
            self.assertEqual((caught.exception.code, caught.exception.status), ("invalid_clock", 503))
        with patch.object(self.queue, "clock", side_effect=RuntimeError("private-clock-secret")), self.assertRaises(ServiceError) as caught:
            self.health()
        self.assertNotIn("secret", str(caught.exception))

    def test_clock_before_oldest_is_503(self):
        self.queue.enqueue_halt("future", False)
        self.now -= timedelta(microseconds=1)
        with self.assertRaises(ServiceError) as caught:
            self.health()
        self.assertEqual((caught.exception.code, caught.exception.status), ("invalid_clock", 503))

    def test_bad_metadata_is_unknown_and_never_zero_eligibility(self):
        self.submit()
        for metadata in ({"enqueued_at": "private-invalid-stamp"}, {"next_attempt_at": "bad"},
                {"attempts": -1}, {"attempts": sqlite3.Binary(b"x" * 5000)},
                {"completed_at": self.now.isoformat(timespec="microseconds")}, {"account_id": sqlite3.Binary(b"bad-account")}):
            with self.subTest(fields=list(metadata)):
                self.corrupt({"enqueued_at": self.now.isoformat(timespec="microseconds"),
                    "next_attempt_at": None, "attempts": 0, "completed_at": None, "account_id": "alice", **metadata})
                report = self.health()
                self.assertEqual((report["status"], report["pending"]["status"]), ("DEGRADED", "UNKNOWN"))
                self.assertEqual((report["counts"]["invalid_metadata"], report["pending"]["dispatch"]["unknown"]), (1, 1))

    def test_unknown_kind_and_state_have_fixed_unknown_buckets(self):
        self.queue.enqueue_halt("poison", False)
        self.corrupt({"kind": sqlite3.Binary(b"private-kind" * 5000)})
        report = self.health()
        self.assertEqual((report["status"], report["kind_state_counts"]["UNKNOWN"]["PENDING"]), ("DEGRADED", 1))
        self.assertEqual(report["pending"]["dispatch"]["unknown"], 1)
        self.corrupt({"kind": "SET_HALT", "state": "private-state"})
        report = self.health()
        self.assertEqual(report["kind_state_counts"]["SET_HALT"]["UNKNOWN"], 1)
        self.assertEqual(report["pending"]["status"], "UNKNOWN")
        self.assertEqual(report["pending"]["oldest"], {"status": "UNKNOWN", "sequence": None, "age_seconds": None})
        self.assertNotIn("private", json.dumps(report))

    def test_invalid_utf8_metadata_is_degraded_without_python_decode_failure(self):
        self.submit()
        for field in ("kind", "state", "account_id", "enqueued_at", "next_attempt_at", "completed_at"):
            with self.subTest(field=field):
                self.corrupt({"kind": "SUBMIT_ORDER", "state": "PENDING", "account_id": "alice",
                    "enqueued_at": self.now.isoformat(timespec="microseconds"),
                    "next_attempt_at": None, "completed_at": None})
                self.corrupt({field: b"\x80" + b"0" * 31}, text_bytes=True)
                report = self.health()
                self.assertEqual((report["status"], report["pending"]["status"]), ("DEGRADED", "UNKNOWN"))
                self.assertTrue(report["counts"]["unknown_kind"] or report["counts"]["unknown_state"]
                    or report["counts"]["invalid_metadata"])

    def test_schema_and_existing_integrity_fail_closed_503(self):
        with self.database.inbox_transaction() as connection:
            self.assertTrue(connection.in_transaction)
        with closing(sqlite3.connect(self.database.path)) as connection, connection:
            connection.execute("DROP INDEX uta_command_account_pending")
        with self.assertRaises(ServiceError) as caught:
            self.health()
        self.assertEqual((caught.exception.code, caught.exception.status), ("queue_health_unavailable", 503))

    def test_persistent_fence_integrity_is_not_bypassed(self):
        with closing(sqlite3.connect(self.database.path)) as connection, connection:
            name = connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'writer_fence_data_%' LIMIT 1").fetchone()[0]
            connection.execute('DROP TRIGGER "' + name + '"')
        with self.assertRaises(ServiceError) as caught:
            self.health()
        self.assertEqual(caught.exception.status, 503)

    def test_projection_does_not_publish_payload_ids_or_errors(self):
        self.queue.enqueue_halt("sensitive-command-id", False)
        self.corrupt({"payload": "secret-payload", "last_error": "secret-error", "error": "secret-error"})
        encoded = json.dumps(self.health())
        self.assertNotIn("sensitive-command-id", encoded)
        self.assertNotIn("secret", encoded)
        self.assertNotIn("alice", encoded)
        self.assertNotIn("payload", _QUEUE_HEALTH_SQL)
        self.assertNotIn("last_error", _QUEUE_HEALTH_SQL)

    def test_predecessor_plan_uses_two_indexed_equivalent_branches(self):
        with self.database.read_transaction() as connection:
            connection.create_function("uta_queue_health_time", 1, _queue_health_time)
            connection.create_function("uta_queue_health_meta", 8, _queue_health_metadata)
            plans = list(connection.execute("EXPLAIN QUERY PLAN " + _QUEUE_HEALTH_SQL, {"now_us": 0, "allow_submit": False}))
        searches = [row[3] for row in plans if "SEARCH p USING COVERING INDEX uta_command_account_pending" in row[3]]
        self.assertEqual(len(searches), 2, plans)
        self.assertTrue(all("account_id=? AND state=? AND sequence<?" in line for line in searches), searches)

    def test_large_history_has_fixed_result_and_bounded_python_memory(self):
        self.history(3000)
        tracemalloc.start()
        try:
            report = self.health()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual((report["counts"]["total"], report["counts"]["terminal"]), (3000, 3000))
        self.assertEqual(sum(len(states) for states in report["kind_state_counts"].values()), 30)
        self.assertLess(len(json.dumps(report)), 3000)
        self.assertLess(peak, 1_000_000)

    def test_large_history_is_rejected_by_fixed_actual_vm_budget(self):
        self.history(30000)
        with self.assertRaises(ServiceError) as caught:
            self.health()
        self.assertEqual((caught.exception.code, caught.exception.status), ("queue_health_budget_exceeded", 503))

    def test_existing_read_progress_hook_is_chained_and_restored(self):
        calls = []
        callback = lambda: calls.append(1) or 0
        with patch.object(self.database, "_read_progress_handler", return_value=callback):
            self.health()
        self.assertTrue(calls)


if __name__ == "__main__":
    unittest.main()
