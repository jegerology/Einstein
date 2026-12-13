from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from sqlite_recovery import create_snapshot
from recovery_cli import recover


class RecoveryCLI(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.source = self.root / 'snapshot.sqlite'
        self.dest = self.root / 'restore'; self.dest.mkdir()
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE sample (v TEXT)')
            db.execute("INSERT INTO sample VALUES ('fixture')"); db.commit()
            self.digest = create_snapshot(db, self.source)
        self.original = self.source.read_bytes()

    def test_independent_cli(self):
        standalone = self.root / 'tool'; standalone.mkdir()
        for name in ('recovery_cli.py', 'sqlite_recovery.py'):
            shutil.copyfile(Path(__file__).resolve().parents[1] / name, standalone / name)
        p = subprocess.run([sys.executable, str(standalone / 'recovery_cli.py'), str(self.source), str(self.dest), self.digest, '--confirm-private-directory'], capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), dict(status='restored', activation_allowed=False))
        with closing(sqlite3.connect(self.dest / 'recovered.sqlite')) as db:
            self.assertEqual(db.execute('SELECT v FROM sample').fetchall(), [('fixture',)])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_wrong_hash(self):
        with self.assertRaises(ValueError): recover(self.source, self.dest, 'a'*64)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_nonempty_destination(self):
        (self.dest / 'old').write_bytes(b'old')
        with self.assertRaises(ValueError): recover(self.source, self.dest, self.digest)
        self.assertEqual((self.dest / 'old').read_bytes(), b'old')

    def test_source_sidecar(self):
        Path(str(self.source) + '-wal').write_bytes(b'fixture')
        with self.assertRaises(ValueError): recover(self.source, self.dest, self.digest)
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_missing_confirmation(self):
        p = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'recovery_cli.py'), str(self.source), str(self.dest), self.digest], capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(list(self.dest.iterdir()), [])
