import hashlib
import unittest
from snapshot_manifest import validate_manifest, verify_bytes


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.data = b"synthetic"
        self.item = {"path": "data/a.txt", "size": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest()}
        self.m = {"schema": 1, "snapshot_id": "snapshot-1", "host_id": "example", "files": [self.item], "references": [{"id": "remote-1"}]}

    def test_metadata_not_restore(self):
        self.assertEqual(validate_manifest(self.m), {"status": "metadata-only", "files": 1, "references_not_backed_up": 1, "bytes": 9})

    def test_verify_exact_bytes(self):
        self.assertEqual(verify_bytes(self.m, {"data/a.txt": self.data})["status"], "supplied-bytes-verified")

    def test_missing_extra_corrupt_bytes(self):
        for data in ({}, {"data/a.txt": self.data, "extra": b""}, {"data/a.txt": b"synthetix"}, {"data/a.txt": bytearray(self.data)}):
            with self.assertRaises(ValueError):
                verify_bytes(self.m, data)

    def test_unsafe_paths(self):
        for path in ("../a", "/a", "C:/a", "a\\b", "a//b", "a/./b", "a/NUL.txt", "a/COM1", "a/PRN.foo", "a/b.", "a/b ", "a:b", "a/中文", "a/~1"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_manifest(dict(self.m, files=[dict(self.item, path=path)]))

    def test_case_collision_and_ancestor(self):
        for path in ("DATA/A.TXT", "data", "data/a.txt/b"):
            with self.assertRaises(ValueError):
                validate_manifest(dict(self.m, files=[self.item, dict(self.item, path=path)]))

    def test_bad_metadata(self):
        for patch in ({"size": True}, {"size": -1}, {"size": 2**63}, {"sha256": "x"}, {"secret": "example"}):
            with self.assertRaises(ValueError):
                validate_manifest(dict(self.m, files=[dict(self.item, **patch)]))

    def test_schema_and_reference(self):
        for patch in ({"schema": True}, {"schema": 2}, {"references": [{"id": "r", "url": "example"}]}, {"references": [{"id": "r"}, {"id": "r"}]}):
            with self.assertRaises(ValueError):
                validate_manifest(dict(self.m, **patch))

    def test_bounds(self):
        with self.assertRaises(ValueError):
            validate_manifest(dict(self.m, references=[None] * 4097))
        with self.assertRaises(ValueError):
            validate_manifest(dict(self.m, files=[dict(self.item, size=2**63-1), dict(self.item, path="b")]))
