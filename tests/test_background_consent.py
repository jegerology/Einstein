from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import installed_runtime
import runtime_policy as p
import maintenance_worker


class BackgroundConsentTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        installed_runtime.initialize(self.root,confirmed=True)
        policy=p.initialize(self.root,confirmed=True)
        p.configure(self.root,policy['revision'],mode='offline',interval=3600,confirmed=True)

    def edit(self,enabled,confirmed=True):
        return p.configure_background(self.root,p.read(self.root)['revision'],enabled=enabled,confirmed=confirmed)

    def test_explicit_and_separate(self):
        with patch('installed_runtime.ensure') as ensure:
            self.assertEqual(self.edit(True,False)['status'],'confirmation-required')
            self.assertEqual(maintenance_worker.run(self.root,confirmed=True,background=True,now=100)['status'],'background-consent-required')
            ensure.assert_not_called()
        self.assertFalse(p.background_status(self.root)['background_authorized'])

    def test_grant_tick_revoke(self):
        self.assertEqual(self.edit(True)['status'],'recorded')
        self.assertTrue(p.background_status(self.root)['background_authorized'])
        with patch('installed_runtime.ensure',return_value={'status':'offline-unavailable'}) as ensure:
            self.assertEqual(p.background_tick(self.root,now=100)['status'],'completed')
            ensure.assert_called_once_with(self.root,confirmed=True,online=False,revoked=frozenset())
            self.assertEqual(p.background_tick(self.root,now=101)['status'],'not-due')
        self.assertTrue(p.background_status(self.root)['background_authorized'])
        self.assertEqual(self.edit(False)['status'],'recorded')
        self.assertEqual(p.background_tick(self.root,now=3700)['status'],'background-consent-required')

    def test_change_invalidates_and_online_held(self):
        self.edit(True)
        for mode,interval in [('online',3600),('offline',7200),('offline',3600)]:
            p.configure(self.root,p.read(self.root)['revision'],mode=mode,interval=interval,confirmed=True)
            self.assertFalse(p.background_status(self.root)['background_authorized'])
            if mode=='online':
                self.assertEqual(self.edit(True)['status'],'policy-hold')
        self.assertEqual(p.background_tick(self.root,now=100)['status'],'background-consent-required')

    def test_stale_and_revocation_during_claim(self):
        old=p.read(self.root)['revision']
        self.edit(True)
        self.assertEqual(p.configure_background(self.root,old,enabled=False,confirmed=True)['status'],'stale')
        claim=p._claim(self.root,now=100,background=True)
        self.assertEqual(claim['status'],'claimed')
        self.assertEqual(self.edit(False)['status'],'recorded')
        self.assertEqual(p.background_tick(self.root,now=3700)['status'],'reconcile-required')
        p.finish(self.root,claim['attempt'],known=True)
        self.assertEqual(p.background_tick(self.root,now=3700)['status'],'background-consent-required')

    def test_safe_mode_and_foreground_independence(self):
        self.edit(True)
        with patch('installed_runtime.ensure') as ensure:
            self.assertEqual(p.background_tick(self.root,now=100,safe_mode=True)['status'],'disabled')
            ensure.assert_not_called()
        self.edit(False)
        with patch('installed_runtime.ensure',return_value={'status':'offline-unavailable'}):
            self.assertEqual(p.tick(self.root,now=100)['status'],'completed')
