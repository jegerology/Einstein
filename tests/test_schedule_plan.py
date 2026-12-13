import unittest
from schedule_plan import next_check


class Schedule(unittest.TestCase):
    def setUp(self):
        self.p = dict(kind="backup-check", enabled=True, anchor=100, interval=60)

    def test_coalesces_missed_runs(self):
        self.assertEqual(next_check(self.p, now=299, last_claimed=100), dict(status="review-required", slot=280, execute_allowed=False))

    def test_duplicate_and_future(self):
        self.assertEqual(next_check(self.p, now=299, last_claimed=280)["status"], "not-due")
        self.assertEqual(next_check(self.p, now=99)["status"], "not-due")

    def test_clock_regression(self):
        self.assertEqual(next_check(self.p, now=200, last_claimed=280)["status"], "clock-regressed")

    def test_disable_busy_and_safe_mode(self):
        self.assertEqual(next_check(dict(self.p, enabled=False), now=300)["status"], "disabled")
        self.assertEqual(next_check(self.p, now=300, safe_mode=True)["status"], "disabled")
        self.assertEqual(next_check(self.p, now=300, active=True)["status"], "busy")

    def test_boundary_and_independent_kind(self):
        self.assertEqual(next_check(dict(self.p, kind="update-check"), now=160, last_claimed=100)["slot"], 160)

    def test_invalid(self):
        for patch in (dict(interval=0), dict(anchor=True), dict(kind="shell"), dict(command="example")):
            with self.assertRaises(ValueError):
                next_check(dict(self.p, **patch), now=300)
        for slot in (99, 101, True):
            with self.assertRaises(ValueError):
                next_check(self.p, now=300, last_claimed=slot)
