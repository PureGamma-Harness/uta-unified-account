"""Ready shard reopening must not initialize a damaged or unrelated schema."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from uta.store import ShardedStore, StoreError


def increment(state):
    state["units"] += 1
    return state, {"units": state["units"]}


class ReadyShardSchemaTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "accounts.sqlite3"
        self.store = ShardedStore(self.path, shards=2)
        self.store.create("customer", {"units": 2})
        self.command = {"type": "increment"}
        self.receipt = self.store.apply("customer", "deposit", 0, self.command, increment)
        self.shard = self.store._for_account("customer").path
        # Every operation closes its connection, so no live WAL writer is copied.
        self.original = self.shard.read_bytes()
        self.events = self.store.events("customer")

    def assert_rejected_unchanged(self):
        damaged = self.shard.read_bytes()
        with self.assertRaises(StoreError):
            ShardedStore(self.path, shards=2)
        self.assertEqual(self.shard.read_bytes(), damaged)
        with closing(sqlite3.connect(self.store.directory / "manifest.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT ready FROM layout WHERE id = 1").fetchone(), (1,))

    def assert_restored_retry(self):
        self.shard.write_bytes(self.original)
        reopened = ShardedStore(self.path, shards=2)
        self.assertEqual(reopened.read("customer"), {"units": 3, "version": 1})
        self.assertEqual(reopened.apply(
            "customer", "deposit", 0, self.command,
            lambda _: self.fail("restored receipt must not execute the transition")), self.receipt)
        self.assertEqual(reopened.events("customer"), self.events)

    def test_ready_layout_rejects_empty_shard_without_initializing_it(self):
        self.shard.write_bytes(b"")
        self.assert_rejected_unchanged()
        self.assert_restored_retry()

    def test_ready_layout_rejects_missing_tables_without_recreating_them(self):
        for table in ("uta_accounts", "uta_events"):
            with self.subTest(table=table):
                self.shard.write_bytes(self.original)
                with closing(sqlite3.connect(self.shard)) as db, db:
                    db.execute(f"DROP TABLE {table}")
                self.assert_rejected_unchanged()
                with closing(sqlite3.connect(self.shard)) as db:
                    self.assertIsNone(db.execute(
                        "SELECT name FROM sqlite_master WHERE name = ?", (table,)).fetchone())
                self.assert_restored_retry()

    def test_ready_layout_rejects_missing_required_columns(self):
        columns = {
            "uta_accounts": ("account_id", "version", "snapshot"),
            "uta_events": ("account_id", "version", "command_id", "expected_version",
                           "command", "result", "created_at"),
        }
        for table, names in columns.items():
            for column in names:
                with self.subTest(table=table, column=column):
                    self.shard.write_bytes(self.original)
                    with closing(sqlite3.connect(self.shard)) as db, db:
                        db.execute(f"ALTER TABLE {table} RENAME COLUMN {column} TO unavailable_column")
                    self.assert_rejected_unchanged()
                    with closing(sqlite3.connect(self.shard)) as db:
                        self.assertIn("unavailable_column", [row[1] for row in db.execute(f"PRAGMA table_info({table})")])
                    self.assert_restored_retry()

    def test_ready_layout_rejects_unrelated_database_before_enabling_wal(self):
        self.shard.unlink()
        with closing(sqlite3.connect(self.shard)) as db, db:
            self.assertEqual(db.execute("PRAGMA journal_mode = DELETE").fetchone(), ("delete",))
            db.execute("CREATE TABLE unrelated (marker TEXT NOT NULL)")
            db.execute("INSERT INTO unrelated VALUES ('keep this evidence')")
        self.assert_rejected_unchanged()
        with closing(sqlite3.connect(self.shard)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("delete",))
            self.assertEqual(db.execute("SELECT marker FROM unrelated").fetchall(), [("keep this evidence",)])
        self.assert_restored_retry()


if __name__ == "__main__":
    unittest.main()
