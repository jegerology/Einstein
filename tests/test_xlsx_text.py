"""Generated XLSX extraction and transactional indexing tests."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xlsx_fixture
import xlsx_text
import text_index


class XLSXTextTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.src=base/'source';self.src.mkdir()
        self.dst=base/'index';self.dst.mkdir()
        self.doc=self.src/'实验.xlsx'
        xlsx_fixture.write(self.doc)

    def test_explicit_extraction_coordinates_and_no_formula_execution(self):
        before=self.doc.read_bytes()
        result=xlsx_text.extract(self.doc,confirmed=True)
        self.assertEqual(result['text'],'实验!A1: 催化 mechanism\n实验!B1: 1.25\n实验!D1: selected cell')
        self.assertEqual(result['formula_cells_skipped'],1)
        self.assertEqual(result['hidden_sheets_skipped'],1)
        self.assertEqual(self.doc.read_bytes(),before)
        self.assertFalse(result['network_used'])

    def test_no_implicit_read(self):
        with patch('pathlib.Path.open',side_effect=AssertionError('unexpected read')):
            self.assertEqual(xlsx_text.extract(self.doc)['status'],'confirmation-required')

    def test_invalid_targets_and_shared_string_index(self):
        xlsx_fixture.write(self.doc,target='../../outside.xml')
        with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)
        xlsx_fixture.write(self.doc,shared_index='999')
        with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)

    def test_macros_and_entity_declarations_rejected(self):
        xlsx_fixture.write(self.doc,extra={'xl/vbaProject.bin':b'fixture'})
        with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)
        xlsx_fixture.write(self.doc,extra={'xl/sharedStrings.xml':'<!DOCTYPE s [<!ENTITY a "x">]><s>&a;</s>'})
        with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)

    def test_bounded_cells_and_text(self):
        with patch('xlsx_text.MAX_CELLS',1):
            with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)
        with patch('xlsx_text.MAX_TEXT',1):
            with self.assertRaises(ValueError):xlsx_text.extract(self.doc,confirmed=True)

    def test_mixed_index_preserves_previous_revision(self):
        (self.src/'note.txt').write_text('mechanism note',encoding='utf-8')
        text_index.initialize(self.dst,confirmed=True)
        self.assertEqual(text_index.rebuild(self.dst,self.src,('实验.xlsx','note.txt'),0,confirmed=True)['status'],'indexed')
        self.assertEqual(len(text_index.search(self.dst,'mechanism')['matches']),2)
        self.assertEqual(text_index.search(self.dst,'隐藏')['matches'],[])
        self.assertEqual(text_index.search(self.dst,'hidden fixture')['matches'],[])
        self.assertEqual(text_index.search(self.dst,'sum(1,2)')['matches'],[])
        xlsx_fixture.write(self.doc,shared_index='999')
        with self.assertRaises(ValueError):
            text_index.rebuild(self.dst,self.src,('实验.xlsx',),1,confirmed=True)
        self.assertEqual(text_index.inspect(self.dst)['revision'],1)
        self.assertEqual(len(text_index.search(self.dst,'mechanism')['matches']),2)
