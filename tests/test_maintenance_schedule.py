import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from maintenance_schedule import plan
from installed_runtime import initialize
import runtime_policy


class MaintenanceScheduleTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        base=Path(t.name).resolve()
        self.exe=base/'test binary.exe';self.exe.write_bytes(b'not an executable; plan only')
        self.sha=hashlib.sha256(self.exe.read_bytes()).hexdigest()
        self.store=base/'private store';self.store.mkdir()
        initialize(self.store,confirmed=True)
        self.p=runtime_policy.initialize(self.store,confirmed=True)

    def test_explicit_policy_and_identity(self):
        self.assertEqual(plan(self.exe,self.store)['status'],'confirmation-required')
        self.assertEqual(plan(self.exe,self.store,confirmed=True)['status'],'review-required')
        self.assertEqual(plan(self.exe,self.store,confirmed=True,reviewed_sha256='a'*64)['status'],'artifact-mismatch')
        self.assertEqual(plan(self.exe,self.store,confirmed=True,reviewed_sha256=self.sha)['status'],'policy-hold')
        runtime_policy.configure(self.store,self.p['revision'],mode='offline',interval=3600,confirmed=True)
        r=plan(self.exe,self.store,confirmed=True,reviewed_sha256=self.sha)
        self.assertEqual(r['status'],'planned-not-registered')
        self.assertIn('--internal-maintenance-worker',r['arguments'])
        self.assertIn('"',r['arguments'])
        self.assertFalse(r['registration_allowed'])
        self.assertEqual(r['run_level'],'least-privilege')

    def test_unresolved_operation_holds(self):
        runtime_policy.configure(self.store,self.p['revision'],mode='offline',interval=3600,confirmed=True)
        runtime_policy.claim(self.store,now=100)
        self.assertEqual(plan(self.exe,self.store,confirmed=True,reviewed_sha256=self.sha)['status'],'policy-hold')

    def test_login_cli_routes_guarded_handler(self):
        from einstein_trial import main
        import contextlib,io
        with patch('startup_control.login_entry',return_value={'status':'skipped','os_registration':False}) as login,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--directory',str(self.store),'login','--confirm-manual-entry','--safe-mode']),0)
            login.assert_called_once_with(str(self.store),confirmed=True,safe_mode=True)
