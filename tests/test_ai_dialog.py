import tempfile
from pathlib import Path
from contextlib import closing
import unittest
from unittest.mock import patch
import ai_dialog
import workspace_admin


class AIDialogTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        workspace_admin.initialize(self.root)

    def test_explicit_consent_and_validation(self):
        before=(self.root/workspace_admin.DB_NAME).read_bytes()
        self.assertEqual(ai_dialog.submit(self.root,'fixture','a'*64,'text')['status'],'confirmation-required')
        self.assertEqual(ai_dialog.submit(self.root,'fixture','bad','text',confirmed=True)['status'],'rejected')
        self.assertEqual((self.root/workspace_admin.DB_NAME).read_bytes(),before)

    def test_unknown_blocks_later_request_and_no_prompt_columns(self):
        with patch('local_ai.infer',return_value={'status':'outcome-unknown','text':None}) as infer:
            self.assertEqual(ai_dialog.submit(self.root,'fixture','a'*64,'private synthetic text',confirmed=True)['status'],'outcome-unknown')
            self.assertEqual(ai_dialog.submit(self.root,'fixture','a'*64,'second request',confirmed=True)['status'],'busy-or-unresolved')
            infer.assert_called_once()
        with closing(workspace_admin._connect(self.root)) as db:
            self.assertEqual(db.execute('SELECT state FROM ai_jobs').fetchall(),[('unknown',)])
            columns={r[1] for r in db.execute('PRAGMA table_info(ai_jobs)')}
            self.assertNotIn('prompt',columns)
            self.assertNotIn('response',columns)
