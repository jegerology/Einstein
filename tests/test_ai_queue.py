from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import ai_queue as q


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'queue.sqlite'
        self.db=sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        q.initialize(self.db)
        self.a=('wj','workspace','model:latest','a'*64)
        self.b=('zotero','workspace','model:latest','a'*64)
        self.grants=frozenset((self.a,self.b))

    def add(self,job,scope=None,**kw):
        return q.enqueue(self.db,job,self.a if scope is None else scope,'b'*64,
                         **(dict(grants=self.grants,confirmed=True)|kw))

    def claim(self,claim='c1',**kw):
        return q.claim_next(self.db,claim,**(dict(grants=self.grants,confirmed=True)|kw))

    def test_fifo_and_single_worker_two_connections(self):
        self.add('j1'); self.add('j2',self.b)
        self.assertEqual(self.claim()['job'],'j1')
        with closing(sqlite3.connect(self.path)) as other:
            self.assertEqual(q.claim_next(other,'c2',grants=self.grants,confirmed=True)['status'],'busy-or-unresolved')
            self.assertEqual(q.finish(other,'j1','wrong','succeeded'),'no-match')
        self.assertEqual(q.finish(self.db,'j1','c1','succeeded'),'recorded')
        self.assertEqual(self.claim('c2')['job'],'j2')

    def test_idempotency_and_conflict(self):
        self.assertEqual(self.add('j1'),'queued')
        self.assertEqual(self.add('j1'),'duplicate')
        self.assertEqual(self.add('j1',self.b),'id-conflict')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ai_jobs').fetchone(),(1,))

    def test_grant_checked_at_claim(self):
        self.add('j1')
        self.assertEqual(self.claim(grants=frozenset((self.b,)))['status'],'authorization-required')
        self.assertEqual(self.db.execute("SELECT state FROM ai_jobs").fetchone(),('queued',))

    def test_unknown_blocks_until_review(self):
        self.add('j1');self.add('j2')
        self.claim()
        self.assertEqual(q.recover_after_exclusive_restart(self.db,confirmed=True),1)
        self.assertEqual(self.claim('c2')['status'],'busy-or-unresolved')
        self.assertEqual(q.reconcile(self.db,'j1','c1','failed','c'*64),'review-required')
        self.assertEqual(q.reconcile(self.db,'j1','c1','failed','c'*64,confirmed=True),'recorded')
        self.assertEqual(self.claim('c2')['job'],'j2')
        self.assertEqual(self.db.execute("SELECT evidence FROM ai_jobs WHERE id='j1'").fetchone(),('c'*64,))

    def test_cancel_scope_and_running(self):
        self.add('j1');self.add('j2')
        self.assertEqual(q.cancel_queued(self.db,'j2',scope=self.b,grants=self.grants,confirmed=True),'no-match')
        self.assertEqual(q.cancel_queued(self.db,'j2',scope=self.a,grants=self.grants,confirmed=True),'recorded')
        self.claim()
        self.assertEqual(q.cancel_queued(self.db,'j1',scope=self.a,grants=self.grants,confirmed=True),'no-match')

    def test_quotas_and_history_cap(self):
        with patch('ai_queue.MAX_PER_APP',1),patch('ai_queue.MAX_PENDING',2):
            self.assertEqual(self.add('j1'),'queued')
            self.assertEqual(self.add('j2'),'app-quota')
            self.assertEqual(self.add('j2',self.b),'queued')
            self.assertEqual(self.add('j3',self.b),'queue-full')
        with patch('ai_queue.MAX_RECORDS',2):
            self.assertEqual(self.add('j3',self.b),'history-capacity')

    def test_unconfirmed_no_mutation(self):
        self.assertEqual(self.add('j1',confirmed=False),'authorization-required')
        self.assertEqual(self.add('j1',grants=frozenset()),'authorization-required')
        self.assertEqual(self.claim(confirmed=False)['status'],'confirmation-required')
        with self.assertRaises(ValueError): q.recover_after_exclusive_restart(self.db)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ai_jobs').fetchone(),(0,))

    def test_claim_never_reused_and_no_prompt_storage(self):
        self.add('j1'); self.claim()
        q.finish(self.db,'j1','c1','failed')
        self.add('j2')
        self.assertEqual(self.claim()['status'],'claim-reused')
        names=[r[1] for r in self.db.execute('PRAGMA table_info(ai_jobs)')]
        self.assertNotIn('prompt',names)
        self.assertNotIn('response',names)
