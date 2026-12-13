from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from check_coordinator import reserve_check
from task_ledger import initialize, claim, finish, recover_after_exclusive_restart


class Coordinator(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        path = Path(temp.name) / 'ledger.sqlite'
        self.a = sqlite3.connect(path); self.addCleanup(self.a.close)
        self.b = sqlite3.connect(path); self.addCleanup(self.b.close)
        initialize(self.a)
        self.p = dict(kind='backup-check', enabled=True, anchor=100, interval=60)

    def reserve(self, db, now, identifier, **kw):
        return reserve_check(db, self.p, now=now, claim_id=identifier, **kw)

    def test_coalesce_and_duplicate(self):
        self.assertEqual(self.reserve(self.a, 299, 'c1'), dict(status='recorded', slot=280, execute_allowed=False))
        self.assertEqual(self.reserve(self.b, 299, 'c2')['status'], 'not-due')
        self.assertEqual(self.reserve(self.b, 340, 'c2')['status'], 'blocked-unresolved')
        self.assertEqual(finish(self.a, 'backup-check', 280, 'c1', 'succeeded'), 'recorded')
        self.assertEqual(self.reserve(self.b, 340, 'c2')['status'], 'recorded')

    def test_unknown_blocks(self):
        self.reserve(self.a, 100, 'c1')
        recover_after_exclusive_restart(self.a)
        self.assertEqual(self.reserve(self.b, 160, 'c2')['status'], 'blocked-unresolved')

    def test_safe_mode_no_write(self):
        self.assertEqual(self.reserve(self.a, 100, 'c1', safe_mode=True)['status'], 'disabled')
        self.assertEqual(self.a.execute('SELECT count(*) FROM check_claims').fetchone(), (0,))

    def test_clock_regression(self):
        self.reserve(self.a, 220, 'c1')
        self.assertEqual(self.reserve(self.b, 160, 'c2')['status'], 'clock-regressed')

    def test_interleaved_claim(self):
        def competing(db, job, slot, identifier):
            self.assertEqual(claim(self.b, job, slot, 'other'), 'recorded')
            return claim(db, job, slot, identifier)
        with patch('check_coordinator.claim', side_effect=competing):
            result = self.reserve(self.a, 100, 'c1')
        self.assertEqual(result['status'], 'already-claimed-or-stale')
        self.assertEqual(self.a.execute('SELECT count(*) FROM check_claims').fetchone(), (1,))
