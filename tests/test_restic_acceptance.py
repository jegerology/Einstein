from pathlib import Path
import tempfile
import unittest
from restic_acceptance import DrillError, _digest, _restored_files, _write_secret, drill


class ResticDrillGuards(unittest.TestCase):
    def test_missing_binary(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaisesRegex(DrillError, 'invalid-executable'):
                drill(Path(root) / 'missing')

    def test_secret_is_exclusive(self):
        with tempfile.TemporaryDirectory() as root:
            secret = Path(root) / 'secret'
            _write_secret(secret)
            before = secret.read_bytes()
            self.assertRegex(before, rb'^[a-f0-9]{64}\n$')
            with self.assertRaises(FileExistsError):
                _write_secret(secret)
            self.assertEqual(secret.read_bytes(), before)

    def test_inventory_matches_actual_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory / '历史.txt').write_bytes(b'fixture')
            (directory / 'nested').mkdir()
            (directory / 'nested' / 'sample.bin').write_bytes(b'\x00\xff')
            self.assertEqual(_restored_files(directory), {
                '历史.txt': _digest(directory / '历史.txt'),
                'nested/sample.bin': _digest(directory / 'nested' / 'sample.bin')})


if __name__ == '__main__':
    unittest.main()
