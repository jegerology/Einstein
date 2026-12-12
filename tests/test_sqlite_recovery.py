import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from sqlite_recovery import create_snapshot, restore_snapshot


class Recovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "合成目录"
        self.root.mkdir()
        self.source = sqlite3.connect(self.root / "source.sqlite")
        self.addCleanup(self.source.close)
        self.source.execute("PRAGMA journal_mode=WAL")
        self.source.execute("CREATE TABLE sample (value TEXT)")
        self.source.execute("INSERT INTO sample VALUES ('合成')")
        self.source.commit()
        self.snapshot = self.root / "snapshot.sqlite"
        self.restored = self.root / "restored.sqlite"

    def test_wal_snapshot_and_restore(self):
        digest = create_snapshot(self.source, self.snapshot)
        self.assertEqual(digest, hashlib.sha256(self.snapshot.read_bytes()).hexdigest())
        self.source.execute("INSERT INTO sample VALUES ('later')")
        self.source.commit()
        restore_snapshot(self.snapshot, self.restored, digest)
        db = sqlite3.connect(self.restored)
        try:
            self.assertEqual(db.execute("SELECT value FROM sample").fetchall(), [("合成",)])
        finally:
            db.close()
        self.assertEqual(self.source.execute("SELECT count(*) FROM sample").fetchone()[0], 2)

    def test_no_overwrite(self):
        self.snapshot.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            create_snapshot(self.source, self.snapshot)
        self.assertEqual(self.snapshot.read_bytes(), b"original")
        digest = create_snapshot(self.source, self.root / "valid.sqlite")
        self.restored.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            restore_snapshot(self.root / "valid.sqlite", self.restored, digest)
        self.assertEqual(self.restored.read_bytes(), b"existing")

    def test_corrupt_or_wrong_digest(self):
        digest = create_snapshot(self.source, self.snapshot)
        self.snapshot.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            restore_snapshot(self.snapshot, self.restored, digest)
        with self.assertRaises(sqlite3.DatabaseError):
            restore_snapshot(self.snapshot, self.restored, hashlib.sha256(b"corrupt").hexdigest())
        self.assertFalse(self.restored.exists())

    def test_uncommitted_transaction(self):
        self.source.execute("INSERT INTO sample VALUES ('uncommitted')")
        with self.assertRaises(ValueError):
            create_snapshot(self.source, self.snapshot)
        self.assertTrue(self.source.in_transaction)
        self.assertFalse(self.snapshot.exists())

    def test_publication_failure(self):
        with patch("sqlite_recovery.os.link", side_effect=OSError("synthetic failure")):
            with self.assertRaises(OSError):
                create_snapshot(self.source, self.snapshot)
        self.assertFalse(self.snapshot.exists())
        self.assertEqual(list(self.root.glob(".einstein-stage-*")), [])

    def test_size_limit(self):
        with patch("sqlite_recovery._MAX_BYTES", 1):
            with self.assertRaises(ValueError):
                create_snapshot(self.source, self.snapshot)
        self.assertFalse(self.snapshot.exists())
