import tempfile
from pathlib import Path
import unittest
import json
import workspace_admin
import conversation_history as h


class ConversationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        workspace_admin.initialize(self.root)
        h.initialize(self.root,confirmed=True)
        self.key=h.create(self.root,'generated',confirmed=True)['id']

    def append(self,rev,question='question',answer='reply'):
        return h.append(self.root,self.key,rev,question=question,answer=answer,model='fixture',digest='a'*64,confirmed=True)

    def test_retained_turns_and_stale(self):
        self.assertEqual(self.append(0)['status'],'recorded')
        self.assertEqual(self.append(0)['status'],'stale-or-archived')
        self.assertEqual(self.append(1,'second','second reply')['status'],'recorded')
        self.assertEqual([r['question'] for r in h.history(self.root,self.key)['turns']],['second','question'])

    def test_archive_preserves_and_blocks(self):
        self.append(0)
        self.assertEqual(h.archive(self.root,self.key,1,confirmed=True)['status'],'recorded')
        self.assertEqual(self.append(2)['status'],'stale-or-archived')
        self.assertEqual(h.preview(self.root,self.key,'new')['status'],'archived')
        self.assertEqual(len(h.history(self.root,self.key)['turns']),1)
        self.assertEqual(h.archive(self.root,self.key,2,archived=False,confirmed=True)['status'],'recorded')
        self.assertEqual(self.append(3)['status'],'recorded')

    def test_context_opt_in_order_and_scope(self):
        self.append(0,'old','reply old')
        self.append(1,'newer','reply newer')
        other=h.create(self.root,'other',confirmed=True)['id']
        h.append(self.root,other,0,question='outside',answer='outside',model='fixture',digest='a'*64,confirmed=True)
        self.assertEqual(h.preview(self.root,self.key,'current')['prompt'],'current')
        result=h.preview(self.root,self.key,'current',include_history=True)
        self.assertFalse(result['transmission_allowed'])
        self.assertEqual(result['turns_included'],2)
        self.assertEqual([x['user'] for x in json.loads(result['prompt'])['prior_turns']],['old','newer'])
        self.assertNotIn('outside',result['prompt'])

    def test_context_budget(self):
        self.append(0,'question','中'*5000)
        p=h.preview(self.root,self.key,'current',include_history=True)
        self.assertEqual(p['turns_included'],0)
        self.assertEqual(p['prompt'],'current')
        self.assertLessEqual(len(p['prompt'].encode()),8192)

    def test_no_save_without_consent(self):
        self.assertEqual(h.append(self.root,self.key,0,question='q',answer='a',model='fixture',digest='a'*64)['status'],'confirmation-required')
        self.assertEqual(h.history(self.root,self.key)['turns'],[])
