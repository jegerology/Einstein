from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from workspace_admin import initialize,overview,DB_NAME
from startup_control import change_startup,inspect_startup,login_entry


class StartupControlTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()

    def test_absent_state_never_created(self):
        self.assertEqual(inspect_startup(self.root)['status'],'unavailable')
        self.assertEqual(login_entry(self.root,confirmed=True)['status'],'skipped')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_default_off_and_no_launch(self):
        initialize(self.root)
        before=(self.root/DB_NAME).read_bytes()
        with patch('desktop_view.launch') as launch:
            self.assertFalse(inspect_startup(self.root)['launch_desktop'])
            self.assertEqual(login_entry(self.root,confirmed=True)['status'],'skipped')
            launch.assert_not_called()
        self.assertEqual((self.root/DB_NAME).read_bytes(),before)

    def test_explicit_preference_and_stale(self):
        initialize(self.root)
        self.assertEqual(change_startup(self.root,0,autostart=True)['status'],'confirmation-required')
        self.assertEqual(change_startup(self.root,0,autostart=True,background=True,confirmed=True)['status'],'recorded')
        self.assertEqual(change_startup(self.root,0,autostart=False,confirmed=True)['status'],'stale')
        plan=inspect_startup(self.root)
        self.assertTrue(plan['launch_desktop'])
        self.assertTrue(plan['background_preference'])
        self.assertFalse(plan['start_background'])
        self.assertFalse(plan['os_registration'])
        self.assertEqual(overview(self.root)['settings']['values']['theme'],'system')

    def test_enabled_and_safe_mode(self):
        initialize(self.root)
        change_startup(self.root,0,autostart=True,confirmed=True)
        with patch('desktop_view.launch') as launch:
            self.assertEqual(login_entry(self.root)['status'],'confirmation-required')
            self.assertEqual(login_entry(self.root,confirmed=True,safe_mode=True)['status'],'skipped')
            launch.assert_not_called()
            self.assertEqual(login_entry(self.root,confirmed=True)['status'],'desktop-closed')
            launch.assert_called_once_with(self.root)

    def test_failure_isolated(self):
        initialize(self.root)
        change_startup(self.root,0,autostart=True,confirmed=True)
        with patch('desktop_view.launch',side_effect=RuntimeError('fixture')):
            self.assertEqual(login_entry(self.root,confirmed=True)['status'],'desktop-unavailable')
        self.assertTrue(inspect_startup(self.root)['autostart_preference'])
        self.assertEqual(overview(self.root)['settings']['status'],'available')

    def test_invalid_rejected(self):
        initialize(self.root)
        for kwargs in ({},{'autostart':1},{'background':'yes'}):
            with self.assertRaises(ValueError):
                change_startup(self.root,0,confirmed=True,**kwargs)
        self.assertEqual(overview(self.root)['settings']['revision'],0)

    def test_disable_persists(self):
        initialize(self.root)
        change_startup(self.root,0,autostart=True,confirmed=True)
        self.assertEqual(change_startup(self.root,1,autostart=False,confirmed=True)['status'],'recorded')
        self.assertFalse(inspect_startup(self.root)['launch_desktop'])
