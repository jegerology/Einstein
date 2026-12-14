from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import installed_runtime
import runtime_policy as policy


class RuntimePolicyTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        installed_runtime.initialize(self.root,confirmed=True)
        policy.initialize(self.root,confirmed=True)

    def configure(self,mode='offline'):
        return policy.configure(self.root,policy.read(self.root)['revision'],
                                mode=mode,interval=3600,confirmed=True)

    def test_default_manual_no_work(self):
        with patch('installed_runtime.ensure') as ensure:
            self.assertEqual(policy.tick(self.root,now=1)['status'],'disabled')
            ensure.assert_not_called()

    def test_one_consent_periodic_and_offline(self):
        self.configure()
        with patch('installed_runtime.ensure',return_value={'status':'healthy'}) as ensure:
            self.assertEqual(policy.tick(self.root,now=100)['status'],'completed')
            self.assertEqual(policy.tick(self.root,now=101)['status'],'not-due')
            self.assertEqual(policy.tick(self.root,now=99)['status'],'clock-regressed')
            self.assertEqual(policy.tick(self.root,now=3700,safe_mode=True)['status'],'disabled')
            self.assertEqual(policy.tick(self.root,now=3700)['status'],'completed')
            self.assertEqual(ensure.call_count,2)
            self.assertFalse(ensure.call_args.kwargs['online'])

    def test_online_opt_in(self):
        self.configure('online')
        with patch('installed_runtime.ensure',return_value={'status':'healthy'}) as ensure:
            self.assertEqual(policy.tick(self.root,now=100)['status'],'completed')
            self.assertTrue(ensure.call_args.kwargs['online'])

    def test_pin_change_requires_consent(self):
        self.configure()
        with patch('runtime_policy.candidate',return_value={'sha256':'f'*64}),patch('installed_runtime.ensure') as ensure:
            self.assertEqual(policy.tick(self.root,now=100)['status'],'consent-required')
            ensure.assert_not_called()

    def test_unknown_and_interrupted_no_repeat(self):
        self.configure()
        with patch('installed_runtime.ensure',side_effect=RuntimeError('unknown')) as ensure:
            self.assertEqual(policy.tick(self.root,now=100)['status'],'reconcile-required')
            self.assertEqual(policy.tick(self.root,now=10000)['status'],'reconcile-required')
            self.assertEqual(self.configure('manual')['status'],'reconcile-required')
            ensure.assert_called_once()

    def test_claim_survives_restart(self):
        self.configure()
        first=policy.claim(self.root,now=100)
        self.assertEqual(first['status'],'claimed')
        self.assertEqual(policy.read(self.root)['state'],'claimed')
        self.assertEqual(policy.claim(self.root,now=9999)['status'],'reconcile-required')
        self.assertEqual(policy.finish(self.root,'g-'+'a'*32,known=True)['status'],'stale')
        self.assertEqual(policy.finish(self.root,first['attempt'],known=True)['status'],'recorded')

    def test_stale_configuration(self):
        revision=policy.read(self.root)['revision']
        self.configure()
        self.assertEqual(policy.configure(self.root,revision,mode='online',interval=3600,confirmed=True)['status'],'stale')

    def test_manual_claim_shares_unknown_gate(self):
        self.configure()
        with patch('installed_runtime.ensure',side_effect=RuntimeError('unknown')) as ensure:
            self.assertEqual(policy.manual_tick(self.root,now=100,confirmed=True)['status'],'reconcile-required')
            self.assertEqual(policy.tick(self.root,now=10000)['status'],'reconcile-required')
            self.assertEqual(policy.manual_tick(self.root,now=10000,confirmed=True)['status'],'reconcile-required')
            ensure.assert_called_once()

    def test_manual_attempt_consumes_periodic_interval(self):
        self.configure()
        with patch('installed_runtime.ensure',return_value={'status':'healthy'}) as ensure:
            self.assertEqual(policy.manual_tick(self.root,now=100,confirmed=True)['status'],'completed')
            self.assertEqual(policy.tick(self.root,now=101)['status'],'not-due')
            self.assertEqual(policy.manual_tick(self.root,now=101,confirmed=True)['status'],'completed')
            self.assertEqual(ensure.call_count,2)

    def test_manual_cannot_bypass_claim(self):
        self.configure()
        self.assertEqual(policy.claim(self.root,now=100)['status'],'claimed')
        with patch('installed_runtime.ensure') as ensure:
            self.assertEqual(policy.manual_tick(self.root,now=101,confirmed=True)['status'],'reconcile-required')
            ensure.assert_not_called()
