import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from backup_dialog import export_snapshot
from workspace_admin import initialize,DB_NAME,set_preferences
from recovery_cli import recover


class BackupExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.source=self.root/'source'
        self.dest=self.root/'snapshots'
        self.recovery=self.root/'recovered'
        for d in (self.source,self.dest,self.recovery): d.mkdir()
        initialize(self.source)
        set_preferences(self.source,0,theme='dark')
        self.file=self.dest/'snapshot.sqlite'

    def test_explicit_export_and_independent_recovery(self):
        before=(self.source/DB_NAME).read_bytes()
        self.assertEqual(export_snapshot(self.source,self.file)['status'],'confirmation-required')
        self.assertFalse(self.file.exists())
        result=export_snapshot(self.source,self.file,confirmed=True)
        self.assertEqual(result['sha256'],hashlib.sha256(self.file.read_bytes()).hexdigest())
        self.assertFalse(result['encrypted'])
        self.assertEqual(recover(self.file,self.recovery,result['sha256'])['status'],'restored')
        with closing(sqlite3.connect(self.recovery/'recovered.sqlite')) as db:
            self.assertEqual(db.execute('SELECT revision FROM user_settings').fetchone(),(1,))
        self.assertEqual((self.source/DB_NAME).read_bytes(),before)

    def test_refuse_overwrite_and_workspace_paths(self):
        self.file.write_bytes(b'keep')
        for path in (self.file,self.source/'copy.sqlite',self.root/'copy.sqlite'):
            with self.assertRaises(ValueError): export_snapshot(self.source,path,confirmed=True)
        self.assertEqual(self.file.read_bytes(),b'keep')
        self.assertFalse((self.source/'copy.sqlite').exists())

    def test_no_implicit_initialization(self):
        empty=self.root/'empty'
        empty.mkdir()
        with self.assertRaises(ValueError): export_snapshot(empty,self.file,confirmed=True)
        self.assertEqual(list(empty.iterdir()),[])
        self.assertFalse(self.file.exists())
