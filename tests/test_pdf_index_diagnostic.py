"""Generated and mocked boundary tests for selected PDF index integration."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pdf_parser_store as store
import pdf_parser_drill as package
import text_index


class PDFIndexTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.parser=base/'parser';self.parser.mkdir()
        self.src=base/'source';self.src.mkdir()
        self.dst=base/'index';self.dst.mkdir()
        self.doc=self.src/'test.pdf';self.doc.write_bytes(package.fixture())
        (self.src/'note.txt').write_text('original',encoding='utf-8')
        text_index.initialize(self.dst,confirmed=True)
        text_index.rebuild(self.dst,self.src,('note.txt',),0,confirmed=True)

    def test_no_implicit_pdf_execution(self):
        with patch('pdf_parser_store.extract_selected') as extract:
            self.assertEqual(text_index.rebuild(self.dst,self.src,('test.pdf',),1,pdf_store=self.parser)['status'],'confirmation-required')
            with self.assertRaises(ValueError):
                text_index.rebuild(self.dst,self.src,('test.pdf',),1,confirmed=True)
            extract.assert_not_called()

    def test_unavailable_parser_keeps_old_index(self):
        with patch('pdf_parser_store._call') as call:
            with self.assertRaises(ValueError):
                text_index.rebuild(self.dst,self.src,('test.pdf',),1,confirmed=True,pdf_store=self.parser)
            call.assert_not_called()
        self.assertEqual(text_index.search(self.dst,'original')['revision'],1)
        self.assertEqual(len(text_index.search(self.dst,'original')['matches']),1)

    def test_explicit_scope_and_separate_store(self):
        with self.assertRaises(ValueError):
            text_index.rebuild(self.dst,self.src,('test.pdf',),1,confirmed=True,pdf_store=self.src)
        with self.assertRaises(ValueError):
            text_index.rebuild(self.dst,self.src,('../test.pdf',),1,confirmed=True,pdf_store=self.parser)
