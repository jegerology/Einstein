import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from foundation_cli import status, doctor


class FoundationCLI(unittest.TestCase):
    def test_status_without_optional_files(self):
        with tempfile.TemporaryDirectory() as temp:
            script = Path(temp) / "foundation_cli.py"
            shutil.copyfile(Path(__file__).resolve().parents[1] / script.name, script)
            out = subprocess.run([sys.executable, "-I", "-S", str(script), "status"],
                                 capture_output=True, text=True, timeout=10)
            self.assertEqual(out.returncode, 0)
            self.assertEqual(json.loads(out.stdout), status())
            self.assertFalse(json.loads(out.stdout)["automatic_actions"])

    def test_real_smoke(self):
        self.assertEqual(doctor()["probes"], {"python": "passed", "sqlite": "passed"})

    def test_failure_does_not_stop_second_probe(self):
        with patch("subprocess.run", side_effect=[OSError(), subprocess.CompletedProcess([], 0)]):
            self.assertEqual(doctor()["probes"], {"python": "unavailable", "sqlite": "passed"})
        self.assertEqual(status()["core"], "available")

    def test_timeout_and_nonzero(self):
        with patch("subprocess.run", side_effect=[subprocess.TimeoutExpired([], 5), subprocess.CompletedProcess([], 2)]):
            self.assertEqual(doctor()["probes"], {"python": "timed-out", "sqlite": "failed"})

    def test_no_action_or_private_input(self):
        script = Path(__file__).resolve().parents[1] / "foundation_cli.py"
        out = subprocess.run([sys.executable, str(script), "install"], capture_output=True, timeout=10)
        self.assertEqual(out.returncode, 2)
        self.assertEqual(out.stdout, b"")
