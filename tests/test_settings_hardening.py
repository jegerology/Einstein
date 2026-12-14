import json
import sqlite3
import unittest
from contextlib import closing
from settings_store import DEFAULTS, initialize, read, save


class SettingsHardening(unittest.TestCase):
    def test_duplicates_preserved(self):
        with closing(sqlite3.connect(':memory:')) as db:
            initialize(db)
            payload = json.dumps(DEFAULTS)[:-1] + ', "autostart": true}'
            db.execute('UPDATE user_settings SET payload=?', (payload,)); db.commit()
            with self.assertRaises(ValueError): read(db)
            with self.assertRaises(ValueError): save(db, 0, DEFAULTS)
            self.assertEqual(db.execute('SELECT payload FROM user_settings').fetchone(), (payload,))
            self.assertFalse(db.in_transaction)

    def test_size_and_storage_type(self):
        with closing(sqlite3.connect(':memory:')) as db:
            initialize(db)
            for payload in (json.dumps(DEFAULTS) + ' '*4096, json.dumps(DEFAULTS).encode()):
                db.execute('UPDATE user_settings SET payload=?', (payload,)); db.commit()
                with self.assertRaises(ValueError): read(db)
                self.assertEqual(db.execute('SELECT payload FROM user_settings').fetchone(), (payload,))

    def test_exported_default_mutation_cannot_enable_startup(self):
        previous = DEFAULTS.copy()
        try:
            DEFAULTS['autostart'] = True
            DEFAULTS['extra'] = 'fixture'
            with closing(sqlite3.connect(':memory:')) as db:
                initialize(db)
                self.assertEqual(read(db), (0, previous))
                with self.assertRaises(ValueError): save(db, 0, DEFAULTS)
        finally:
            DEFAULTS.clear(); DEFAULTS.update(previous)
