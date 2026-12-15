import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import knowledge_ai
import text_index
import workspace_admin


class KnowledgeAITests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.workspace=root/'workspace';self.workspace.mkdir()
        self.index=root/'index';self.index.mkdir()
        self.source=root/'source';self.source.mkdir()
        workspace_admin.initialize(self.workspace)
        text_index.initialize(self.index,confirmed=True)
        (self.source/'a.txt').write_text('Catalysis 催化 mechanism',encoding='utf-8')
        (self.source/'b.txt').write_text('催化 separate private fixture',encoding='utf-8')
        text_index.rebuild(self.index,self.source,('a.txt','b.txt'),0,confirmed=True)

    def preview(self,paths=('a.txt',),**kw):
        return knowledge_ai.preview(self.index,paths,'催化','Explain the mechanism',**({'confirmed':True}|kw))

    def send(self,p,**kw):
        return knowledge_ai.send_reviewed(self.workspace,self.index,('a.txt',),'催化','Explain the mechanism',
            **(dict(revision=p['revision'],prompt=p['prompt'],model='fixture',digest='a'*64,confirmed=True)|kw))

    def test_preview_exact_selected_snapshot_and_no_io(self):
        with patch('ai_dialog.submit') as submit:
            self.assertEqual(self.preview(confirmed=False)['status'],'confirmation-required')
            p=self.preview()
            self.assertFalse(p['transmission_allowed'])
            self.assertTrue(p['normalized_text'])
            self.assertFalse(p['source_freshness_checked'])
            self.assertEqual(p['excerpts'][0]['relative_path'],'a.txt')
            self.assertIn('catalysis',p['prompt'])
            self.assertNotIn('separate private fixture',p['prompt'])
            self.assertEqual(self.preview(('missing.txt',))['status'],'selection-missing')
            submit.assert_not_called()

    def test_explicit_send_exact_payload(self):
        p=self.preview()
        with patch('ai_dialog.submit',return_value={'status':'completed','text':'reply'}) as submit:
            self.assertEqual(self.send(p,confirmed=False)['status'],'confirmation-required')
            submit.assert_not_called()
            self.assertEqual(self.send(p)['text'],'reply')
            submit.assert_called_once_with(self.workspace,'fixture','a'*64,p['prompt'],confirmed=True,port=11434)

    def test_stale_or_altered_context_never_sent(self):
        p=self.preview()
        with patch('ai_dialog.submit') as submit:
            self.assertEqual(self.send(p,prompt='changed')['status'],'context-changed')
            text_index.rebuild(self.index,self.source,('a.txt','b.txt'),1,confirmed=True)
            self.assertEqual(self.send(p)['status'],'context-changed')
            submit.assert_not_called()

    def test_only_snapshot_no_original_read(self):
        (self.source/'a.txt').unlink()
        p=self.preview()
        self.assertEqual(p['status'],'review-required')
        self.assertEqual(json.loads(p['prompt'])['excerpts'][0]['text'],'catalysis 催化 mechanism')

    def test_missing_keyword_and_bounds(self):
        self.assertEqual(knowledge_ai.preview(self.index,('a.txt',),'absent','q',confirmed=True)['status'],'selection-no-match')
        with self.assertRaises(ValueError):
            self.preview(('a.txt',)*5)
        with self.assertRaises(ValueError):
            knowledge_ai.preview(self.index,('a.txt',),'催化','x'*3001,confirmed=True)
