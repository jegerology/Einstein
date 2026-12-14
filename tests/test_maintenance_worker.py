import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import maintenance_worker as worker
import installed_runtime as runtime
import runtime_policy as policy


class MaintenanceWorkerTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()

    def test_no_implicit_setup(self):
        self.assertEqual(worker.run(self.root)['status'],'confirmation-required')
        self.assertEqual(worker.run(self.root,confirmed=True,safe_mode=True)['status'],'disabled')
        self.assertEqual(worker.run(self.root,confirmed=True)['status'],'store-uninitialized')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_persisted_policy_and_claim(self):
        runtime.initialize(self.root,confirmed=True)
        p=policy.initialize(self.root,confirmed=True)
        self.assertEqual(worker.run(self.root,confirmed=True,now=1)['status'],'disabled')
        policy.configure(self.root,p['revision'],mode='offline',interval=3600,confirmed=True)
        with patch('runtime_cache.obtain') as obtain:
            first=worker.run(self.root,confirmed=True,now=100)
            self.assertEqual(first['status'],'completed')
            self.assertEqual(first['maintenance']['status'],'offline-unavailable')
            self.assertEqual(worker.run(self.root,confirmed=True,now=101)['status'],'not-due')
            obtain.assert_not_called()
        self.assertEqual(policy.claim(self.root,now=3700)['status'],'claimed')
        self.assertEqual(worker.run(self.root,confirmed=True,now=10000)['status'],'reconcile-required')

    def test_worker_lock_conflict(self):
        from instance_guard import workspace_instance
        runtime.initialize(self.root,confirmed=True)
        policy.initialize(self.root,confirmed=True)
        with workspace_instance(self.root):
            self.assertEqual(worker.run(self.root,confirmed=True)['status'],'busy')
