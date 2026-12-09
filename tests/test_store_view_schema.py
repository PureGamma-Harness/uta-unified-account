"""Ready shards require real main-schema tables before WAL setup."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from uta.store import ShardedStore, StoreError


def increment(state):
    state["units"] += 1
    return state, {"units": state["units"]}


class ReadyShardViewSchemaTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def fixture(self, label):
        path = self.directory / (label + ".sqlite3")
        store = ShardedStore(path, shards=2)
        # Make the affected shard first, so it is probed before any healthy peer.
        account = next(f"customer-{n}" for n in range(100)
                       if int(hashlib.sha256(f"customer-{n}".encode()).hexdigest(), 16) % 2 == 0)
        store.create(account, {"units": 2})
        command = {"type": "increment"}
        receipt = store.apply(account, "deposit", 0, command, increment)
        shard = store._for_account(account).path
        self.assertEqual(shard.name, "shard-00.sqlite3")
        return path, store, account, command, receipt, shard

    def test_ready_shards_reject_views_before_wal_even_with_temp_table_shadows(self):
        layouts = (("uta_accounts",), ("uta_events",), ("uta_accounts", "uta_events"))
        real_connect = sqlite3.connect
        for index, views in enumerate(layouts):
            for shadow in (False, True):
                with self.subTest(views=views, temp_tables=shadow):
                    path, store, account, command, receipt, shard = self.fixture(f"views-{index}-{shadow}")
                    original = shard.read_bytes()
                    events = store.events(account)
                    with closing(real_connect(shard)) as db, db:
                        self.assertEqual(db.execute("PRAGMA journal_mode = DELETE").fetchone(), ("delete",))
                        columns = {table: [row[1] for row in db.execute(f"PRAGMA table_info({table})")]
                                   for table in ("uta_accounts", "uta_events")}
                        for table in views:
                            db.execute(f"DROP TABLE {table}")
                            projection = ", ".join(f'NULL AS "{column}"' for column in columns[table])
                            db.execute(f"CREATE VIEW {table} AS SELECT {projection} WHERE 0")
                        self.assertEqual({row[0] for row in db.execute(
                            "SELECT name FROM main.sqlite_master WHERE type = 'view'")}, set(views))
                    before = shard.read_bytes()
                    statements = []

                    def traced_connect(*args, **kwargs):
                        db = real_connect(*args, **kwargs)
                        if str(args[0]).startswith(shard.as_uri() + "?"):
                            db.set_trace_callback(statements.append)
                            if shadow:
                                # An unqualified catalog/probe must not accept these
                                # TEMP tables instead of the required main tables.
                                for table, names in columns.items():
                                    definitions = ", ".join(f'"{name}"' for name in names)
                                    db.execute(f"CREATE TEMP TABLE {table} ({definitions})")
                        return db

                    with patch("uta.store.sqlite3.connect", side_effect=traced_connect):
                        with self.assertRaises(StoreError):
                            ShardedStore(path, shards=2)
                    self.assertFalse(any("PRAGMA JOURNAL_MODE" in sql.upper() for sql in statements),
                                     "invalid main schema reached WAL setup")
                    self.assertEqual(shard.read_bytes(), before)
                    with closing(real_connect(shard)) as db:
                        self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("delete",))
                        self.assertEqual({row[0] for row in db.execute(
                            "SELECT name FROM main.sqlite_master WHERE type = 'view'")}, set(views))
                    with closing(real_connect(store.directory / "manifest.sqlite3")) as db:
                        self.assertEqual(db.execute("SELECT ready FROM layout WHERE id = 1").fetchone(), (1,))

                    # Restore the exact synthetic original and recover its old receipt.
                    shard.write_bytes(original)
                    reopened = ShardedStore(path, shards=2)
                    self.assertEqual(reopened.read(account), {"units": 3, "version": 1})
                    self.assertEqual(reopened.apply(
                        account, "deposit", 0, command,
                        lambda _: self.fail("restored retry ran the transition")), receipt)
                    self.assertEqual(reopened.events(account), events)

    def test_real_tables_preserve_case_insensitive_names_and_writable_reopen(self):
        for uppercase in (False, True):
            with self.subTest(uppercase=uppercase):
                path, store, account, command, receipt, shard = self.fixture(f"tables-{uppercase}")
                with closing(sqlite3.connect(shard)) as db, db:
                    self.assertEqual(db.execute("PRAGMA journal_mode = DELETE").fetchone(), ("delete",))
                    if uppercase:
                        for table in ("uta_accounts", "uta_events"):
                            db.execute(f"ALTER TABLE {table} RENAME TO temporary_name")
                            db.execute(f"ALTER TABLE temporary_name RENAME TO {table.upper()}")
                reopened = ShardedStore(path, shards=2)
                self.assertEqual(reopened.read(account), {"units": 3, "version": 1})
                self.assertEqual(reopened.apply(
                    account, "deposit", 0, command,
                    lambda _: self.fail("existing receipt ran the transition")), receipt)
                self.assertEqual(reopened.apply(account, "next", 1, command, increment),
                                 {"units": 4, "version": 2})
                with closing(sqlite3.connect(shard)) as db:
                    self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
                    names = {row[0] for row in db.execute(
                        "SELECT name FROM main.sqlite_master WHERE type = 'table'")}
                    self.assertIn("UTA_ACCOUNTS" if uppercase else "uta_accounts", names)
                    self.assertIn("UTA_EVENTS" if uppercase else "uta_events", names)
                self.assertEqual([event["version"] for event in reopened.events(account)], [0, 1, 2])


if __name__ == "__main__":
    unittest.main()
