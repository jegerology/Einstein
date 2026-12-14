import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import reviewed_package as package


class ReviewedPackageTests(unittest.TestCase):
    def test_confirmation_required(self):
        with patch('runtime_bootstrap.obtain') as obtain:
            with self.assertRaises(ValueError): package.drill()
            obtain.assert_not_called()

    def test_corrupt_wheel_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/package.FILENAME
            p.write_bytes(b'invalid')
            with self.assertRaises(ValueError): package.verify(p)
