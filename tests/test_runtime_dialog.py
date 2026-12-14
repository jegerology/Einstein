from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from runtime_dialog import operate
from installed_runtime import DB


class RuntimeDialogTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.workspace=base/'workspace';self.workspace.mkdir()
        self.store=base/'runtime';self.store.mkdir()

    def test_explicit_scope(self):
        self.assertEqual(operate(self.workspace,self.store,'ensure')['status'],'confirmation-required')
        self.assertEqual(list(self.store.iterdir()),[])
        self.assertEqual(operate(self.workspace,self.workspace,'ensure',confirmed=True)['status'],'directory-rejected')
        self.assertEqual(list(self.workspace.iterdir()),[])

    def test_no_implicit_initialization(self):
        self.assertEqual(operate(self.workspace,self.store,'inspect',confirmed=True)['status'],'store-uninitialized')
        self.assertEqual(list(self.store.iterdir()),[])

    def test_offline_maintenance_initializes_only_selected_store(self):
        with patch('runtime_cache.obtain') as download:
            result=operate(self.workspace,self.store,'ensure',confirmed=True)
            self.assertEqual(result['status'],'offline-unavailable')
            download.assert_not_called()
        self.assertTrue((self.store/DB).is_file())
        self.assertEqual(list(self.workspace.iterdir()),[])
        self.assertEqual(operate(self.workspace,self.store,'inspect',confirmed=True)['status'],'missing')

    def test_foreign_directory_not_modified(self):
        marker=self.store/'private.txt'
        marker.write_bytes(b'keep')
        self.assertEqual(operate(self.workspace,self.store,'ensure',confirmed=True,online=True)['status'],'directory-rejected')
        self.assertEqual(list(self.store.iterdir()),[marker])
