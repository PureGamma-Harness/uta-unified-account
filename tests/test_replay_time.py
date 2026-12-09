"""Stored decision times must fail predictably without changing audit records."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from uta.server import make_server
from uta.simulator import Simulator, SimulatorError


MISSING = object()


class ReplayTimeTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.sequence = 0

    def fixture(self, shards, now=None):
        self.sequence += 1
        now = now or datetime(2026, 1, 1, 12, 34, 56, 123456, tzinfo=timezone.utc)
        sim = Simulator(self.directory / f"case-{self.sequence}.sqlite3",
                        clock=lambda: now, shards=shards)
        sim.bootstrap("account")
        command = {"type": "place_order", "symbol": "BTC-PERP", "quantity": "0.01",
                   "limit_price": "60000", "fee_rate": "0.001"}
        receipt = sim.execute("account", "buy", 0, command)
        store = sim.store if shards == 1 else sim.store._for_account("account")
        with closing(sqlite3.connect(store.path)) as db:
            original = db.execute("SELECT result FROM uta_events "
                                  "WHERE account_id = 'account' AND version = 1").fetchone()[0]
        calls = []

        def forbidden_clock():
            calls.append(True)
            self.fail("replay and idempotent retry must not invoke the live clock")

        sim._clock = forbidden_clock
        return sim, store.path, command, receipt, original, calls

    @staticmethod
    def rows(path):
        with closing(sqlite3.connect(path)) as db:
            return (db.execute("SELECT * FROM uta_accounts ORDER BY account_id").fetchall(),
                    db.execute("SELECT * FROM uta_events ORDER BY account_id, version").fetchall())

    @staticmethod
    def write_receipt(path, raw):
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("UPDATE uta_events SET result = ? "
                           "WHERE account_id = 'account' AND version = 1", (raw,))

    def corrupt_time(self, path, original, value):
        receipt = json.loads(original)
        if value is MISSING:
            del receipt["evaluated_at"]
        else:
            receipt["evaluated_at"] = value
        self.write_receipt(path, json.dumps(receipt))

    def assert_restored(self, sim, path, command, receipt, original, calls):
        self.write_receipt(path, original)
        before = self.rows(path)
        self.assertEqual(sim.verify_replay("account"),
                         {"account_id": "account", "version": 1, "events_verified": 2})
        self.assertEqual(sim.execute("account", "buy", 0, command), receipt)
        self.assertEqual(self.rows(path), before)
        self.assertEqual(calls, [])

    def test_replay_rejects_invalid_recorded_times_without_writing(self):
        cases = (MISSING, None, True, 17, 0.5, [], {}, "", "not-a-time",
                 "2026-02-30T00:00:00+00:00", "2026-01-01", "2026-01-01T00:00:00")
        for shards in (1, 4):
            for value in cases:
                with self.subTest(shards=shards, value="missing" if value is MISSING else value):
                    sim, path, command, receipt, original, calls = self.fixture(shards)
                    self.corrupt_time(path, original, value)
                    before = self.rows(path)
                    error = None
                    try:
                        sim.verify_replay("account")
                    except Exception as exc:
                        error = exc
                    self.assertEqual(self.rows(path), before)
                    self.assertEqual(calls, [])
                    self.assert_restored(sim, path, command, receipt, original, calls)
                    self.assertIsInstance(error, SimulatorError)
                    self.assertEqual(str(error), "recorded evaluation time is invalid at version 1")

    def test_http_replay_reports_invalid_recorded_times_as_400(self):
        for shards in (1, 4):
            for value in (MISSING, True, "not-a-time", "2026-01-01T00:00:00"):
                with self.subTest(shards=shards, value="missing" if value is MISSING else value):
                    sim, path, command, receipt, original, calls = self.fixture(shards)
                    self.corrupt_time(path, original, value)
                    before = self.rows(path)
                    with make_server(sim) as server:
                        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
                        thread.start()
                        try:
                            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
                            try:
                                connection.request("GET", "/v1/accounts/account/replay")
                                response = connection.getresponse()
                                status, body = response.status, json.loads(response.read())
                            finally:
                                connection.close()
                        finally:
                            server.shutdown()
                            thread.join(timeout=2)
                        self.assertFalse(thread.is_alive())
                    self.assertEqual(self.rows(path), before)
                    self.assertEqual(calls, [])
                    self.assert_restored(sim, path, command, receipt, original, calls)
                    self.assertEqual(status, 400)
                    self.assertEqual(body, {"error": "recorded evaluation time is invalid at version 1"})

    def test_replay_preserves_timezone_offsets_and_fractional_seconds_without_live_clock(self):
        for shards in (1, 4):
            for offset in (timedelta(), timedelta(hours=5, minutes=30), timedelta(hours=-4)):
                with self.subTest(shards=shards, offset=offset):
                    now = datetime(2026, 1, 1, 12, 34, 56, 123456, tzinfo=timezone(offset))
                    sim, path, command, receipt, original, calls = self.fixture(shards, now)
                    self.assertEqual(receipt["evaluated_at"], now.isoformat())
                    self.assert_restored(sim, path, command, receipt, original, calls)


if __name__ == "__main__":
    unittest.main()
