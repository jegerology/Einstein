import sqlite3
import tempfile
from pathlib import Path
import unittest
from activation_state import initialize, switch


class Activation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "state.sqlite"
        self.db = sqlite3.connect(path)
        self.addCleanup(self.db.close)
        self.other = sqlite3.connect(path)
        self.addCleanup(self.other.close)
        initialize(self.db)
        self.a, self.b = "a"*64, "b"*64
        self.policy = dict(trusted=frozenset((self.a, self.b)), revoked=frozenset(), verified=frozenset((self.a, self.b)))

    def record(self, generation, digest, **patch):
        return switch(self.db, "example", generation, digest, **(self.policy | patch))

    def state(self):
        return self.other.execute("SELECT digest,generation FROM activation_state WHERE id='example'").fetchone()

    def test_install_update_rollback_metadata(self):
        self.assertEqual(self.record(-1, self.a), "recorded")
        self.assertEqual(self.record(0, self.b), "recorded")
        self.assertEqual(self.record(1, self.a), "recorded")
        self.assertEqual(self.state(), (self.a, 2))

    def test_stale_writer(self):
        self.record(-1, self.a)
        self.assertEqual(switch(self.other, "example", -1, self.b, **self.policy), "stale")
        self.assertEqual(self.state(), (self.a, 0))

    def test_revoked_rollback(self):
        self.record(-1, self.a)
        self.record(0, self.b)
        self.assertEqual(self.record(1, self.a, revoked=frozenset((self.a,))), "hold")
        self.assertEqual(self.state(), (self.b, 1))

    def test_missing_trust_or_verification(self):
        for patch in (dict(trusted=frozenset()), dict(verified=frozenset())):
            self.assertEqual(self.record(-1, self.a, **patch), "hold")
            self.assertIsNone(self.state())

    def test_idempotent(self):
        self.record(-1, self.a)
        self.assertEqual(self.record(0, self.a), "unchanged")
        self.assertEqual(self.state(), (self.a, 0))

    def test_invalid_and_transaction_guard(self):
        with self.assertRaises(ValueError):
            self.record(True, self.a)
        with self.assertRaises(ValueError):
            self.record(-1, self.a, trusted={self.a})
        self.db.execute("BEGIN")
        with self.assertRaises(ValueError):
            self.record(-1, self.a)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()

    def test_sql_failure_rolls_back(self):
        self.record(-1, self.a)
        self.db.execute("CREATE TRIGGER stop_update BEFORE UPDATE ON activation_state BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.record(0, self.b)
        self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.state(), (self.a, 0))
