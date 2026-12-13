import sqlite3
import tempfile
import unittest
from pathlib import Path
from settings_store import initialize,read,save,portable_preferences,DEFAULTS


class Settings(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        p=Path(t.name)/'settings.sqlite'
        self.a=sqlite3.connect(p);self.addCleanup(self.a.close)
        self.b=sqlite3.connect(p);self.addCleanup(self.b.close)
        initialize(self.a)

    def test_defaults_and_reinitialize(self):
        self.assertEqual(read(self.b),(0,DEFAULTS))
        self.assertEqual(save(self.a,0,dict(DEFAULTS,theme='dark')),'recorded')
        initialize(self.b)
        self.assertEqual(read(self.a),(1,dict(DEFAULTS,theme='dark')))

    def test_cas(self):
        self.assertEqual(save(self.a,0,dict(DEFAULTS,scale=125)),'recorded')
        self.assertEqual(save(self.b,0,dict(DEFAULTS,theme='dark')),'stale')
        self.assertEqual(save(self.b,1,dict(DEFAULTS,scale=125)),'unchanged')
        self.assertEqual(read(self.a),(1,dict(DEFAULTS,scale=125)))

    def test_invalid_never_changes(self):
        for patch in ({'scale':True},{'scale':201},{'language':'unknown'},{'token':'fixture'},{'autostart':1}):
            with self.assertRaises(ValueError):save(self.a,0,dict(DEFAULTS,**patch))
        self.assertEqual(read(self.b),(0,DEFAULTS))

    def test_portable(self):
        self.assertEqual(portable_preferences(dict(DEFAULTS,theme='dark',autostart=True,background=True,scale=125)),{'theme':'dark','language':'system'})

    def test_corruption_fail_closed(self):
        self.a.execute("UPDATE user_settings SET payload='bad'");self.a.commit()
        with self.assertRaises(ValueError):read(self.b)
        with self.assertRaises(ValueError):save(self.b,0,DEFAULTS)
        self.assertFalse(self.b.in_transaction)
        self.assertEqual(self.a.execute('SELECT payload FROM user_settings').fetchone(),('bad',))

    def test_sql_failure(self):
        self.a.execute("CREATE TRIGGER stop BEFORE UPDATE ON user_settings BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.IntegrityError):save(self.a,0,dict(DEFAULTS,theme='dark'))
        self.assertEqual(read(self.b),(0,DEFAULTS))
