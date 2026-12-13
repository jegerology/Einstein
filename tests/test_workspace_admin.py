from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import task_ledger
from workspace_admin import DB_NAME, initialize, overview, set_preferences


class WorkspaceAdmin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / '合成'; self.root.mkdir()
        self.path = self.root / DB_NAME

    def cli(self,*args):
        p = subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'workspace_admin.py'),'--directory',str(self.root),*args],capture_output=True,timeout=10)
        return p.returncode,json.loads(p.stdout) if p.stdout else None

    def test_absent_read_does_not_create(self):
        result = overview(self.root)
        self.assertEqual(result['core'],'available')
        self.assertEqual(result['settings']['status'],'unavailable')
        self.assertFalse(self.path.exists())
        self.assertEqual(list(self.root.iterdir()),[])

    def test_real_cli_persists_preferences(self):
        self.assertEqual(self.cli('init')[0],2)
        self.assertEqual(self.cli('init','--confirm-private-directory')[0],0)
        self.assertEqual(self.cli('set-preferences','--revision','0','--theme','dark','--scale','125')[0],0)
        self.assertEqual(self.cli('set-preferences','--revision','0','--theme','light')[0],1)
        code,result = self.cli('overview')
        self.assertEqual(code,0)
        self.assertEqual(result['settings']['revision'],1)
        self.assertEqual(result['settings']['values']['theme'],'dark')
        self.assertEqual(result['settings']['values']['scale'],125)
        self.assertFalse(result['settings']['values']['autostart'])
        self.assertFalse(result['automatic_actions'])

    def test_refuse_existing_directory_contents(self):
        self.path.write_bytes(b'old')
        with self.assertRaises(ValueError): initialize(self.root)
        self.assertEqual(self.path.read_bytes(),b'old')

    def test_staged_init_failure(self):
        with patch('workspace_admin.os.link',side_effect=OSError('fixture')):
            with self.assertRaises(OSError): initialize(self.root)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_history_and_corrupt_settings_independent(self):
        initialize(self.root)
        with closing(sqlite3.connect(self.path)) as db:
            task_ledger.claim(db,'backup-check',100,'c1')
            task_ledger.finish(db,'backup-check',100,'c1','failed')
            task_ledger.claim(db,'backup-check',200,'c2')
            db.execute("UPDATE user_settings SET payload='invalid'"); db.commit()
        report = overview(self.root,limit=1)
        self.assertEqual(report['settings']['status'],'unavailable')
        self.assertEqual(report['tasks']['recent'],[dict(job='backup-check',slot=200,claim='c2',state='claimed')])
        with self.assertRaises(ValueError): set_preferences(self.root,0,theme='dark')
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT payload FROM user_settings').fetchone(),('invalid',))
            self.assertEqual(db.execute('SELECT count(*) FROM check_claims').fetchone(),(2,))

    def test_wrong_database_no_schema_changes(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE fixture (v TEXT)'); db.commit()
        original=self.path.read_bytes()
        self.assertEqual(overview(self.root)['tasks']['status'],'unavailable')
        with self.assertRaises(ValueError): set_preferences(self.root,0,theme='dark')
        self.assertEqual(self.path.read_bytes(),original)

    def test_invalid_change_and_history_limit(self):
        initialize(self.root)
        for kwargs in ({},{'scale':999}):
            with self.assertRaises(ValueError): set_preferences(self.root,0,**kwargs)
        with self.assertRaises(ValueError): overview(self.root,limit=101)
        self.assertEqual(overview(self.root)['settings']['revision'],0)

    def test_missing_task_table_does_not_hide_settings(self):
        initialize(self.root)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('DROP TABLE check_claims'); db.commit()
        report=overview(self.root)
        self.assertEqual(report['settings']['status'],'available')
        self.assertEqual(report['tasks']['status'],'unavailable')
