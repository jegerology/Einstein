from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from instance_guard import workspace_instance,InstanceUnavailable


class InstanceGuardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.script=Path(__file__).resolve().parents[1]

    def child(self,code):
        return subprocess.run([sys.executable,'-c',code,str(self.root)],cwd=self.script,
                              capture_output=True,timeout=10)

    def test_actual_cross_process_exclusion_and_release(self):
        code="from instance_guard import workspace_instance; import sys;\nwith workspace_instance(sys.argv[1]): print('acquired')"
        with workspace_instance(self.root):
            self.assertNotEqual(self.child(code).returncode,0)
        self.assertEqual(self.child(code).stdout.strip(),b'acquired')
        self.assertEqual((self.root/'.einstein-desktop.lock').read_bytes(),b'')

    def test_process_exit_releases_without_cleanup(self):
        code="from instance_guard import workspace_instance; import sys,os;\nwith workspace_instance(sys.argv[1]): os._exit(0)"
        self.assertEqual(self.child(code).returncode,0)
        with workspace_instance(self.root):
            pass

    def test_other_workspace_independent(self):
        other=self.root/'other'
        other.mkdir()
        with workspace_instance(self.root),workspace_instance(other):
            self.assertTrue((other/'.einstein-desktop.lock').exists())

    def test_nonempty_lock_not_overwritten(self):
        p=self.root/'.einstein-desktop.lock'
        p.write_bytes(b'keep')
        with self.assertRaises(InstanceUnavailable):
            with workspace_instance(self.root):
                pass
        self.assertEqual(p.read_bytes(),b'keep')
