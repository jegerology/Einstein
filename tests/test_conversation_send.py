from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import conversation_history as history
import conversation_send as chat
import workspace_admin


class ConversationSendTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        workspace_admin.initialize(self.root)
        history.initialize(self.root,confirmed=True)
        self.key=history.create(self.root,'fixture',confirmed=True)['id']

    def send(self,p,question='next',**kw):
        args=dict(model='fixture',digest='a'*64,prompt=p['prompt'],include_history=True,confirmed=True)
        return chat.send_reviewed(self.root,self.key,p['revision'],question,**(args|kw))

    def test_explicit_preview_send_and_save(self):
        history.append(self.root,self.key,0,question='first',answer='answer',model='fixture',digest='a'*64,confirmed=True)
        p=history.preview(self.root,self.key,'next',include_history=True)
        with patch('ai_dialog.submit',return_value={'status':'completed','text':'second reply'}) as submit:
            self.assertEqual(self.send(p,confirmed=False)['status'],'confirmation-required')
            submit.assert_not_called()
            self.assertEqual(self.send(p)['revision'],2)
            submit.assert_called_once_with(self.root,'fixture','a'*64,p['prompt'],confirmed=True,port=11434)
        self.assertEqual(history.history(self.root,self.key)['turns'][0]['question'],'next')

    def test_stale_or_modified_preview_never_sends(self):
        p=history.preview(self.root,self.key,'next',include_history=True)
        with patch('ai_dialog.submit') as submit:
            self.assertEqual(self.send(p,prompt='changed')['status'],'context-changed')
            history.append(self.root,self.key,0,question='other',answer='reply',model='fixture',digest='a'*64,confirmed=True)
            self.assertEqual(self.send(p)['status'],'context-changed')
            submit.assert_not_called()

    def test_unknown_never_saved_as_completed(self):
        p=history.preview(self.root,self.key,'next',include_history=True)
        with patch('ai_dialog.submit',return_value={'status':'outcome-unknown','text':None}) as submit:
            self.assertEqual(self.send(p)['status'],'outcome-unknown')
            submit.assert_called_once()
        self.assertEqual(history.history(self.root,self.key)['turns'],[])

    def test_save_failure_returns_reply_without_retry(self):
        p=history.preview(self.root,self.key,'next',include_history=True)
        with patch('ai_dialog.submit',return_value={'status':'completed','text':'keep this reply'}) as submit,patch('conversation_history.append',side_effect=OSError('disk')):
            r=self.send(p)
            self.assertEqual(r['status'],'completed-history-unconfirmed')
            self.assertEqual(r['text'],'keep this reply')
            self.assertFalse(r['automatic_retry'])
            submit.assert_called_once()
