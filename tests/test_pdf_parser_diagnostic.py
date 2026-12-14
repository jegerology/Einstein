from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pdf_text_worker as worker
import pdf_parser_drill as drill


class PdfDiagnosticTests(unittest.TestCase):
    def test_no_implicit_read_or_download(self):
        with patch('pathlib.Path.open',side_effect=AssertionError('read')),patch('runtime_bootstrap.obtain') as obtain:
            self.assertEqual(worker.extract('not-a-file')['status'],'confirmation-required')
            with self.assertRaises(ValueError): drill.drill()
            obtain.assert_not_called()

    def test_generated_fixture_cross_reference(self):
        data=drill.fixture()
        xref=int(data.split(b'startxref\n')[1].splitlines()[0])
        self.assertEqual(data[xref:xref+4],b'xref')

    def test_invalid_file_rejected_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve()/'bad.pdf';p.write_bytes(b'not PDF')
            with self.assertRaises(ValueError): worker.extract(p,confirmed=True)
