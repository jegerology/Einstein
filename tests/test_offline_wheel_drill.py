import io
import unittest
import zipfile
from unittest.mock import patch
from offline_wheel_drill import fixture_wheel,drill


class OfflineWheelTests(unittest.TestCase):
    def test_deterministic_fixed_fixture(self):
        name,data=fixture_wheel('1.0.0')
        self.assertEqual((name,data),fixture_wheel('1.0.0'))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(z.read('einstein_fixture_dependency.py'),b"VERSION = '1.0.0'\n")
            self.assertEqual(len(z.namelist()),4)

    def test_refuse_arbitrary_version(self):
        for v in ('3.0.0','../x',None):
            with self.assertRaises(ValueError): fixture_wheel(v)

    def test_confirmation_required(self):
        with patch('offline_wheel_drill._prepare') as prepare:
            with self.assertRaises(ValueError): drill()
            prepare.assert_not_called()
