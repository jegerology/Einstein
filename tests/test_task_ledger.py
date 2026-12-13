import sqlite3
import tempfile
import unittest
from pathlib import Path
from task_ledger import initialize, claim, finish, recover_after_exclusive_restart


class Ledger(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        path = Path(t.name) / 'test.sqlite'
        self.a = sqlite3.connect(path); self.addCleanup(self.a.close)
        self.b = sqlite3.connect(path); self.addCleanup(self.b.close)
        initialize(self.a)

    def test_duplicate_and_stale(self):
        self.assertEqual(claim(self.a,'backup',100,'c1'),'recorded')
        self.assertEqual(claim(self.b,'backup',100,'c2'),'already-claimed-or-stale')
        self.assertEqual(claim(self.b,'backup',99,'c3'),'already-claimed-or-stale')
        self.assertEqual(claim(self.b,'backup',200,'c4'),'blocked-unresolved')

    def test_finish_and_independent_jobs(self):
        claim(self.a,'backup',100,'c1')
        self.assertEqual(claim(self.b,'update',100,'c2'),'recorded')
        self.assertEqual(finish(self.b,'backup',100,'wrong','succeeded'),'no-match')
        self.assertEqual(finish(self.b,'backup',100,'c1','failed'),'recorded')
        self.assertEqual(finish(self.a,'backup',100,'c1','succeeded'),'no-match')
        self.assertEqual(claim(self.a,'backup',200,'c3'),'recorded')

    def test_restart_unknown_persists(self):
        claim(self.a,'backup',100,'c1')
        self.assertEqual(recover_after_exclusive_restart(self.b),1)
        self.assertEqual(claim(self.a,'backup',200,'c2'),'blocked-unresolved')
        self.assertEqual(finish(self.a,'backup',100,'c1','succeeded'),'no-match')
        self.assertEqual(recover_after_exclusive_restart(self.a),0)
        self.assertEqual(self.b.execute('SELECT state FROM check_claims').fetchone(),('unknown',))

    def test_reuse_id(self):
        claim(self.a,'backup',100,'c1')
        self.assertEqual(claim(self.b,'update',100,'c1'),'claim-id-reused')

    def test_invalid_and_transaction_guard(self):
        for slot in (True,-1,2**63):
            with self.assertRaises(ValueError): claim(self.a,'backup',slot,'c1')
        self.a.execute('BEGIN')
        with self.assertRaises(ValueError): claim(self.a,'backup',100,'c1')
        self.assertTrue(self.a.in_transaction); self.a.rollback()

    def test_injected_failure(self):
        self.a.execute("CREATE TRIGGER stop BEFORE INSERT ON check_claims BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError): claim(self.a,'backup',100,'c1')
        self.assertFalse(self.a.in_transaction)
        self.assertEqual(self.b.execute('SELECT count(*) FROM check_claims').fetchone(),(0,))
