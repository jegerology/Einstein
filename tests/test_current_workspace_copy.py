from contextlib import closing
from pathlib import Path
import tempfile
import unittest
import sqlite3

import current_workspace_copy as copy
import workspace_admin as admin
import personal_tasks as tasks
import conversation_history as chat
import ai_queue
import settings_store
from instance_guard import workspace_instance,InstanceUnavailable


class CurrentCopyTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root=Path(t.name).resolve()
        self.src=root/'旧';self.src.mkdir()
        self.dst=root/'新';self.dst.mkdir()
        admin.initialize(self.src)
        tasks.initialize(self.src,confirmed=True)
        chat.initialize(self.src,confirmed=True)
        a=tasks.create(self.src,title='实验',notes='原始',confirmed=True)['task']
        self.task=a['task_id']
        tasks.change(self.src,self.task,0,title='实验',notes='完成',due_date=None,state='done',confirmed=True)
        self.key=chat.create(self.src,'会话',confirmed=True)['id']
        chat.append(self.src,self.key,0,question='问题',answer='回答',model='fixture',digest='a'*64,confirmed=True)
        with closing(admin._connect(self.src,write=True)) as db:
            settings_store.save(db,0,settings_store.DEFAULTS|{'theme':'dark','autostart':True,'background':True})
            ai_queue.initialize(db)

    def test_copy_preserves_history_and_disables_startup(self):
        before=(self.src/admin.DB_NAME).read_bytes()
        r=copy.copy_current(self.src,self.dst,confirmed=True)
        self.assertEqual(r['status'],'copied-not-activated')
        self.assertEqual(r['counts']['personal_task_revisions'],2)
        self.assertEqual(r['counts']['conversation_turns'],1)
        self.assertEqual(tasks.history(self.src,self.task),tasks.history(self.dst,self.task))
        self.assertEqual(chat.history(self.src,self.key),chat.history(self.dst,self.key))
        self.assertEqual((self.src/admin.DB_NAME).read_bytes(),before)
        with closing(admin._connect(self.dst)) as db:
            _,prefs=settings_store.read(db)
            self.assertFalse(prefs['autostart']);self.assertFalse(prefs['background'])
            self.assertEqual(prefs['theme'],'dark')

    def test_no_confirmation_and_no_overwrite(self):
        self.assertEqual(copy.copy_current(self.src,self.dst)['status'],'confirmation-required')
        self.assertEqual(list(self.dst.iterdir()),[])
        (self.dst/'existing').write_bytes(b'keep')
        with self.assertRaises(ValueError): copy.copy_current(self.src,self.dst,confirmed=True)
        self.assertEqual((self.dst/'existing').read_bytes(),b'keep')

    def test_cooperative_open_workspace_refused(self):
        with workspace_instance(self.src):
            with self.assertRaises(InstanceUnavailable):
                copy.copy_current(self.src,self.dst,confirmed=True)
        self.assertEqual(list(self.dst.iterdir()),[])

    def test_unknown_schema_rejected(self):
        with closing(admin._connect(self.src,write=True)) as db,db:
            db.execute('CREATE TABLE foreign_data(x TEXT)')
        with self.assertRaises(ValueError): copy.copy_current(self.src,self.dst,confirmed=True)
        self.assertEqual(list(self.dst.iterdir()),[])

    def test_queued_ai_rejected_unknown_preserved(self):
        scope=('einstein','local-ui','fixture','a'*64)
        with closing(admin._connect(self.src,write=True)) as db:
            self.assertEqual(ai_queue.enqueue(db,'job',scope,'b'*64,grants=frozenset((scope,)),confirmed=True),'queued')
        with self.assertRaises(ValueError): copy.copy_current(self.src,self.dst,confirmed=True)
        with closing(admin._connect(self.src,write=True)) as db:
            ai_queue.claim_next(db,'claim',grants=frozenset((scope,)),confirmed=True)
            ai_queue.finish(db,'job','claim','unknown')
        copy.copy_current(self.src,self.dst,confirmed=True)
        with closing(admin._connect(self.dst)) as db:
            self.assertEqual(db.execute('SELECT state FROM ai_jobs').fetchone(),('unknown',))
