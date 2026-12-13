from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import settings_store
import task_ledger
from workspace_admin import initialize, DB_NAME, overview
from workspace_migration import migrate_copy


class MigrationTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = Path(t.name).resolve()
        self.source = root / '旧'
        self.target = root / '新'
        self.source.mkdir()
        self.target.mkdir()
        initialize(self.source)
        self.path = self.source / DB_NAME
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('DROP TABLE activation_state')
            db.commit()
            settings_store.save(db, 0, settings_store.DEFAULTS | {'theme':'dark'})
            task_ledger.claim(db,'backup',100,'c1')
            task_ledger.finish(db,'backup',100,'c1','unknown')
            task_ledger.reconcile_unknown(db,'backup',100,'c1','failed','a'*64,confirmed=True)

    def migrate(self):
        return migrate_copy(self.source,self.target,confirmed=True)

    def test_copy_preserves_old_data_and_source(self):
        original = self.path.read_bytes()
        result = self.migrate()
        self.assertEqual(result['status'],'copied-not-activated')
        self.assertEqual(result['scope'],'sqlite-state-only')
        new = self.target / DB_NAME
        self.assertEqual(result['migrated_sha256'],hashlib.sha256(new.read_bytes()).hexdigest())
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(overview(self.source),overview(self.target))
        with closing(sqlite3.connect(new)) as db:
            self.assertEqual(db.execute('SELECT * FROM activation_state').fetchall(),[])
            self.assertEqual(db.execute('SELECT evidence_sha256 FROM check_reconciliations').fetchone(),('a'*64,))

    def test_no_confirmation_or_overlap(self):
        with self.assertRaises(ValueError):
            migrate_copy(self.source,self.target)
        with self.assertRaises(ValueError):
            migrate_copy(self.source,self.source,confirmed=True)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_never_overwrites(self):
        dest = self.target / DB_NAME
        dest.write_bytes(b'old')
        with self.assertRaises(ValueError): self.migrate()
        self.assertEqual(dest.read_bytes(),b'old')

    def test_reject_unknown_objects(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE foreign_data (x TEXT)')
            db.commit()
        with self.assertRaises(ValueError): self.migrate()
        self.assertEqual(list(self.target.iterdir()),[])

    def test_reject_current_schema(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE activation_state (id TEXT)')
            db.commit()
        with self.assertRaises(ValueError): self.migrate()
        self.assertEqual(list(self.target.iterdir()),[])

    def test_publication_failure_leaves_no_target(self):
        original = self.path.read_bytes()
        # First hard link is the snapshot publication; second is the final publication.
        import os
        link = os.link
        def controlled(src,dst):
            if Path(dst).parent == self.target:
                raise OSError('fixture')
            return link(src,dst)
        with patch('workspace_migration.os.link',side_effect=controlled):
            with self.assertRaises(OSError): self.migrate()
        self.assertEqual(list(self.target.iterdir()),[])
        self.assertEqual(self.path.read_bytes(),original)

    def test_invalid_settings_not_migrated(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE user_settings SET payload='invalid'")
            db.commit()
        with self.assertRaises(ValueError): self.migrate()
        self.assertEqual(list(self.target.iterdir()),[])
