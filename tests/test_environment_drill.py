import unittest
from unittest.mock import patch
from environment_drill import isolation_drill


class EnvironmentDrillTests(unittest.TestCase):
    def test_requires_confirmation(self):
        with patch('environment_drill._create') as create:
            with self.assertRaises(ValueError):
                isolation_drill()
            create.assert_not_called()

    def test_real_two_environment_dependency_isolation(self):
        result = isolation_drill(confirmed=True)
        self.assertEqual(result['observed'],['1.0.0','2.0.0','1.0.0'])
        self.assertFalse(result['persistent_install'])
        self.assertFalse(result['security_sandbox'])

    def test_creation_failure_not_success(self):
        with patch('environment_drill._create',side_effect=ValueError('fixture')):
            with self.assertRaises(ValueError):
                isolation_drill(confirmed=True)
