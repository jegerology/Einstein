import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import pdf_parser_store as store
import pdf_parser_drill as package


class ParserStoreTests(unittest.TestCase):
    def test_explicit_and_offline_no_deployment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with patch('runtime_bootstrap.obtain') as obtain:
                self.assertEqual(store.ensure(root)['status'],'confirmation-required')
                self.assertEqual(list(root.iterdir()),[])
                self.assertEqual(store.ensure(root,confirmed=True)['status'],'offline-unavailable')
                obtain.assert_not_called()

    def test_interrupted_stage_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            (root/'g-fixture').mkdir()
            with patch('runtime_bootstrap.obtain') as obtain:
                self.assertEqual(store.ensure(root,online=True,confirmed=True)['status'],'interrupted-held')
                obtain.assert_not_called()

    def test_missing_store_does_not_execute(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            root=base/'parser';root.mkdir()
            p=base/'generated.pdf';p.write_bytes(package.fixture())
            with patch('pdf_parser_store._call') as call:
                self.assertEqual(store.extract_generated(root,p,confirmed=True)['status'],'parser-held')
                call.assert_not_called()
