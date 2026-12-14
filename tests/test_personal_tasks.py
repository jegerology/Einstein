import tempfile
from pathlib import Path
from contextlib import closing
import sqlite3
import unittest

import personal_tasks as tasks
import workspace_admin as workspace
from backup_dialog import export_snapshot


class PersonalTaskTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        self.root=self.base/'workspace';self.root.mkdir()
        workspace.initialize(self.root)

    def setup_tasks(self):
        tasks.initialize(self.root,confirmed=True)

    def test_no_implicit_changes(self):
        before=(self.root/workspace.DB_NAME).read_bytes()
        self.assertEqual(tasks.listing(self.root)['status'],'not-initialized')
        self.assertEqual(tasks.create(self.root,title='test',confirmed=True)['status'],'not-initialized')
        self.assertEqual(tasks.initialize(self.root)['status'],'confirmation-required')
        self.assertEqual((self.root/workspace.DB_NAME).read_bytes(),before)

    def test_revision_history_and_archive(self):
        self.setup_tasks()
        a=tasks.create(self.root,title='实验',notes='原记录',due_date='2026-12-15',confirmed=True)['task']
        def change(rev,state,title='实验',notes='新记录'):
            return tasks.change(self.root,a['task_id'],rev,title=title,notes=notes,due_date='2026-12-15',state=state,confirmed=True)
        self.assertEqual(change(0,'archived')['status'],'transition-rejected')
        self.assertEqual(change(0,'done')['status'],'recorded')
        self.assertEqual(change(0,'cancelled')['status'],'stale')
        self.assertEqual(change(1,'archived')['status'],'recorded')
        self.assertEqual(tasks.listing(self.root,state='open')['tasks'],[])
        self.assertEqual(tasks.listing(self.root,state='archived')['tasks'][0]['revision'],2)
        h=tasks.history(self.root,a['task_id'])['revisions']
        self.assertEqual([r['state'] for r in h],['archived','done','open'])
        self.assertEqual(h[-1]['notes'],'原记录')
        self.assertEqual(change(2,'open')['status'],'recorded')

    def test_calendar_filter_and_pagination(self):
        self.setup_tasks()
        for day in ('2026-12-15','2026-12-15','2026-12-16',None):
            tasks.create(self.root,title='fixture',due_date=day,confirmed=True)
        p=tasks.listing(self.root,day='2026-12-15',limit=1)
        self.assertTrue(p['more'])
        q=tasks.listing(self.root,day='2026-12-15',limit=1,offset=p['next_offset'])
        self.assertNotEqual(p['tasks'][0]['task_id'],q['tasks'][0]['task_id'])
        self.assertFalse(q['more'])
        self.assertEqual(len(tasks.listing(self.root)['tasks']),4)

    def test_invalid_fields_no_writes(self):
        self.setup_tasks()
        for changes in ({'title':' '},{'due_date':'2026-02-30'},{'notes':'x'*4001},{'title':'x\x00'}):
            with self.assertRaises(ValueError):
                tasks.create(self.root,confirmed=True,**({'title':'fixture'}|changes))
        self.assertEqual(tasks.listing(self.root)['tasks'],[])

    def test_snapshot_includes_task_history(self):
        self.setup_tasks()
        a=tasks.create(self.root,title='fixture',confirmed=True)['task']
        tasks.change(self.root,a['task_id'],0,title='edited',notes='',due_date=None,state='done',confirmed=True)
        dest=self.base/'backup';dest.mkdir()
        snap=dest/'state.sqlite'
        self.assertEqual(export_snapshot(self.root,snap,confirmed=True)['status'],'exported')
        with closing(sqlite3.connect(snap)) as db:
            self.assertEqual(db.execute('SELECT title,state FROM personal_task_revisions ORDER BY revision').fetchall(),
                             [('fixture','open'),('edited','done')])
