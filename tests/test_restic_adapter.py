from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os
from restic_adapter import BackupError, Enrollment, _hash, backup, restore, inventory


class Adapter(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.repo = self.root / 'repo'; self.repo.mkdir()
        (self.repo / 'config').write_bytes(b'fixture')
        self.bin = self.root / 'engine'; self.bin.write_bytes(b'fixture engine')
        self.key = self.root / 'secret'; self.key.write_bytes(b'fixture secret'); self.key.chmod(0o600)
        self.source = self.root / 'source'; self.source.mkdir()
        (self.source / '历史.txt').write_bytes(b'fixture data')
        self.target = self.root / 'target'; self.target.mkdir()
        self.e = Enrollment(self.bin, _hash(self.bin), self.repo, _hash(self.repo / 'config'), self.key)
        self.receipt = dict(snapshot='a'*64, config_sha256=self.e.config_sha256, files={'file':'b'*64}, status='backup-recorded-not-restored')

    def test_confirmation_before_engine(self):
        with patch('restic_adapter._run') as run:
            with self.assertRaisesRegex(BackupError, 'explicit-confirmation'): backup(self.e,self.source)
            with self.assertRaisesRegex(BackupError, 'explicit-confirmation'): restore(self.e,self.receipt,self.target)
            run.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'Linux reference enrollment')
    def test_engine_and_repository_identity(self):
        with patch('restic_adapter._run') as run:
            self.bin.write_bytes(b'changed')
            with self.assertRaisesRegex(BackupError,'engine-identity'): backup(self.e,self.source,confirmed=True)
            self.bin.write_bytes(b'fixture engine')
            (self.repo / 'config').write_bytes(b'changed')
            with self.assertRaisesRegex(BackupError,'repository-identity'): backup(self.e,self.source,confirmed=True)
            run.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'Linux reference enrollment')
    def test_overlap_and_existing_destination(self):
        with patch('restic_adapter._run') as run:
            with self.assertRaisesRegex(BackupError,'overlapping-source'): backup(self.e,self.root,confirmed=True)
            (self.target / 'existing').write_bytes(b'keep')
            with self.assertRaisesRegex(BackupError,'destination-not-empty'): restore(self.e,self.receipt,self.target,confirmed=True)
            self.assertEqual((self.target / 'existing').read_bytes(),b'keep')
            run.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'Linux reference enrollment')
    def test_unverified_restore_not_published(self):
        def fake(e,*args):
            if args[0] == 'snapshots': return b'[{"id":"' + b'a'*64 + b'"}]'
            (Path(args[-1]) / 'file').write_bytes(b'bad')
            return b''
        with patch('restic_adapter._run',side_effect=fake):
            with self.assertRaisesRegex(BackupError,'restore-inventory-mismatch'): restore(self.e,self.receipt,self.target,confirmed=True)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_inventory(self):
        self.assertEqual(inventory(self.source), {'历史.txt':_hash(self.source / '历史.txt')})

    @unittest.skipUnless(os.name == 'posix', 'Linux reference enrollment')
    def test_symlink_and_password_permissions(self):
        (self.source / 'link').symlink_to(self.key)
        with self.assertRaisesRegex(BackupError,'unsupported-file'): inventory(self.source)
        self.key.chmod(0o644)
        with self.assertRaisesRegex(BackupError,'password-permissions'): self.e.checked()
