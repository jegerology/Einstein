import sqlite3
import unittest
from contextlib import closing
from task_ledger import initialize, claim, finish, recover_after_exclusive_restart, reconcile_unknown


class Reconciliation(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:'); self.addCleanup(self.db.close)
        initialize(self.db)
        claim(self.db, 'backup', 100, 'c1')
        recover_after_exclusive_restart(self.db)

    def reconcile(self, **kw):
        args = dict(job='backup', slot=100, claim_id='c1', outcome='failed', evidence_sha256='a'*64, confirmed=True)
        return reconcile_unknown(self.db, **(args | kw))

    def test_explicit_review_and_history(self):
        self.assertEqual(self.reconcile(confirmed=False), 'review-required')
        self.assertEqual(claim(self.db,'backup',200,'c2'),'blocked-unresolved')
        self.assertEqual(self.reconcile(), 'recorded')
        self.assertEqual(self.db.execute('SELECT claim,job,slot,outcome,evidence_sha256 FROM check_reconciliations').fetchall(), [('c1','backup',100,'failed','a'*64)])
        self.assertEqual(claim(self.db,'backup',100,'c3'),'already-claimed-or-stale')
        self.assertEqual(claim(self.db,'backup',200,'c2'),'recorded')
        self.assertEqual(self.reconcile(), 'no-match')

    def test_exact_match_and_outcome(self):
        self.assertEqual(self.reconcile(claim_id='wrong'), 'no-match')
        self.assertEqual(self.reconcile(slot=101), 'no-match')
        for kw in ({'outcome':'unknown'},{'evidence_sha256':'x'},{'confirmed':1}):
            with self.assertRaises(ValueError): self.reconcile(**kw)
        self.assertEqual(self.db.execute('SELECT state FROM check_claims').fetchone(), ('unknown',))

    def test_atomic_history_failure(self):
        self.reconcile(claim_id='wrong')
        self.db.execute("CREATE TRIGGER stop BEFORE INSERT ON check_reconciliations BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError): self.reconcile()
        self.assertEqual(self.db.execute('SELECT state FROM check_claims').fetchone(), ('unknown',))
        self.assertFalse(self.db.in_transaction)
