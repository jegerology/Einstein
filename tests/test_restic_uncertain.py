import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from restic_adapter import BackupError, BackupOutcomeUnknown, Enrollment, _hash, backup


@unittest.skipUnless(os.name == 'posix', 'Linux reference enrollment')
class UncertainBackup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        repo = root/'repo'; repo.mkdir(); (repo/'config').write_bytes(b'fixture')
        engine = root/'engine'; engine.write_bytes(b'fixture')
        key = root/'key'; key.write_bytes(b'fixture'); key.chmod(0o600)
        self.source = root/'source'; self.source.mkdir(); (self.source/'file').write_bytes(b'old')
        self.e = Enrollment(engine,_hash(engine),repo,_hash(repo/'config'),key)

    def test_pre_dispatch_failure_distinct(self):
        with patch('restic_adapter._run',side_effect=BackupError('list-failed')) as run:
            with self.assertRaises(BackupError) as ctx: backup(self.e,self.source,confirmed=True)
            self.assertNotIsInstance(ctx.exception,BackupOutcomeUnknown)
            self.assertEqual(run.call_count,1)

    def test_dispatch_failure_unknown(self):
        with patch('restic_adapter._run',side_effect=[b'[]',BackupError('timeout')]) as run:
            with self.assertRaisesRegex(BackupOutcomeUnknown,'reconcile-before-retry'): backup(self.e,self.source,confirmed=True)
            self.assertEqual(run.call_count,2)

    def test_post_dispatch_inventory_failure_unknown(self):
        with patch('restic_adapter._run',side_effect=[b'[]',b'',b'[]']) as run:
            with self.assertRaises(BackupOutcomeUnknown): backup(self.e,self.source,confirmed=True)
            self.assertEqual(run.call_count,3)

    def test_source_changed_unknown(self):
        def fake(e,*args):
            if args[0]=='backup':
                (self.source/'file').write_bytes(b'new')
                return b''
            return b'[]' if (self.source/'file').read_bytes()==b'old' else b'[{"id":"'+b'a'*64+b'"}]'
        with patch('restic_adapter._run',side_effect=fake):
            with self.assertRaises(BackupOutcomeUnknown): backup(self.e,self.source,confirmed=True)
        self.assertEqual((self.source/'file').read_bytes(),b'new')
