from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


class TrialEntryTests(unittest.TestCase):
    def test_explicit_init_and_read_without_optional_services(self):
        script=Path(__file__).resolve().parents[1]/'einstein_trial.py'
        with tempfile.TemporaryDirectory() as tmp:
            def call(*args):
                return subprocess.run([sys.executable,str(script),'--directory',tmp,*args],
                                      capture_output=True,timeout=10)
            p=call('status')
            self.assertEqual(p.returncode,0)
            self.assertEqual(json.loads(p.stdout)['workspace']['settings']['status'],'unavailable')
            self.assertEqual(list(Path(tmp).iterdir()),[])
            self.assertNotEqual(call('init').returncode,0)
            self.assertEqual(list(Path(tmp).iterdir()),[])
            self.assertEqual(call('init','--confirm-empty-private-directory').returncode,0)
            self.assertEqual(json.loads(call('status').stdout)['workspace']['settings']['status'],'available')
            self.assertNotEqual(call('init','--confirm-empty-private-directory').returncode,0)
