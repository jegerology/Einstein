import unittest
from unittest.mock import patch
from fault_probe import probe


class FaultProbe(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(probe("ok"), "ok")

    def test_failed_then_normal(self):
        self.assertEqual(probe("crash"), "failed")
        self.assertEqual(probe("ok"), "ok")

    def test_timeout_then_normal(self):
        self.assertEqual(probe("hang", 0.15), "timed-out")
        self.assertEqual(probe("ok"), "ok")

    def test_noisy(self):
        self.assertEqual(probe("noisy"), "ok")

    def test_unavailable(self):
        with patch("fault_probe.subprocess.run", side_effect=OSError):
            self.assertEqual(probe("ok"), "unavailable")

    def test_no_arbitrary_commands(self):
        for case in (None, [], "import os", "unknown"):
            with self.assertRaises(ValueError):
                probe(case)
        for timeout in (True, 0, -1, float("nan"), float("inf"), 11):
            with self.assertRaises(ValueError):
                probe("ok", timeout)
