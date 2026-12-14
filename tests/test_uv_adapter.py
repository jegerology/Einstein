import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import uv_adapter


class UvAdapterTests(unittest.TestCase):
    def test_exact_platform_pins(self):
        self.assertEqual(set(uv_adapter.PINS),{'win32','linux'})
        for name,sha in uv_adapter.PINS.values():
            self.assertIn(uv_adapter.VERSION,name)
            self.assertRegex(sha,r'^[a-f0-9]{64}$')

    def test_confirmation_required(self):
        with patch('runtime_bootstrap.obtain') as obtain:
            with self.assertRaises(ValueError): uv_adapter.drill()
            obtain.assert_not_called()

    def test_runner_is_offline_and_no_config(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with patch('uv_adapter.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=b'',stderr=b'')) as run:
                uv_adapter._run(root/'uv',['--version'],root)
                args=run.call_args.args[0]
                self.assertEqual(args[1:4],['--no-config','--offline','--no-cache'])
                self.assertEqual(run.call_args.kwargs['env']['UV_PYTHON_DOWNLOADS'],'never')

    def test_tampered_fixture_never_invokes_uv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with patch('uv_adapter._run') as run:
                self.assertIsNone(uv_adapter._install(root/'uv',root/'python',root/'bad','2.0.0',tamper=True))
                run.assert_not_called()
