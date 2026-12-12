import unittest
from startup_policy import login_plan


class Startup(unittest.TestCase):
    def setUp(self):
        self.s = dict(autostart=True, tray=True, background=True, backup_checks=True, update_checks=True)

    def test_opt_in_plan(self):
        self.assertEqual(login_plan(self.s), dict(core=True, tray=True, background=True,
            checks=["backup_checks", "update_checks"], execute_allowed=False))

    def test_disabled_and_duplicate(self):
        for result in (login_plan(dict(self.s, autostart=False)), login_plan(self.s, already_running=True)):
            self.assertEqual(result, dict(core=False, tray=False, background=False, checks=[], execute_allowed=False))

    def test_safe_mode(self):
        result = login_plan(self.s, safe_mode=True)
        self.assertTrue(result["core"])
        self.assertFalse(result["background"])
        self.assertEqual(result["checks"], [])

    def test_background_disabled(self):
        self.assertEqual(login_plan(dict(self.s, background=False))["checks"], [])

    def test_separate_checks(self):
        self.assertEqual(login_plan(dict(self.s, backup_checks=False))["checks"], ["update_checks"])

    def test_invalid_and_implicit_actions(self):
        for patch in ({"autostart": 1}, {"ssh": True}, {"ai": True}, {"command": "synthetic"}):
            with self.assertRaises(ValueError):
                login_plan(dict(self.s, **patch))
        with self.assertRaises(ValueError):
            login_plan(self.s, safe_mode=1)
