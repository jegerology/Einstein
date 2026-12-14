from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
import docx_text


class DocxTextTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.path=self.root/'fixture.docx'

    def fixture(self,body,extra=None):
        xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'</w:body></w:document>'
        with zipfile.ZipFile(self.path,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml','<Types/>')
            z.writestr('word/document.xml',xml)
            if extra:
                z.writestr(*extra)

    def test_main_body_and_tables(self):
        self.fixture('<w:p><w:r><w:t>催化</w:t><w:tab/><w:t>enzyme</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')
        before=self.path.read_bytes()
        r=docx_text.extract(self.path,confirmed=True)
        self.assertEqual(r['text'],'催化\tenzyme\ncell')
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(r['index_written'])
        self.assertFalse(r['network_used'])

    def test_no_implicit_read(self):
        with patch('pathlib.Path.open',side_effect=AssertionError('unexpected read')):
            self.assertEqual(docx_text.extract(self.path)['status'],'confirmation-required')

    def test_unsafe_members_rejected(self):
        for name in ('../escape','word/vbaProject.bin','word/../../outside'):
            self.fixture('<w:p/>',(name,b'fixture'))
            with self.assertRaises(ValueError): docx_text.extract(self.path,confirmed=True)

    def test_entity_declaration_rejected(self):
        with zipfile.ZipFile(self.path,'w') as z:
            z.writestr('[Content_Types].xml','<Types/>')
            z.writestr('word/document.xml','<!DOCTYPE x [<!ENTITY e "expanded">]><x>&e;</x>')
        with self.assertRaises(ValueError): docx_text.extract(self.path,confirmed=True)

    def test_bounded_text_and_deleted_omission(self):
        self.fixture('<w:p><w:r><w:t>visible</w:t></w:r><w:del><w:r><w:t>deleted</w:t></w:r></w:del></w:p>')
        self.assertEqual(docx_text.extract(self.path,confirmed=True)['text'],'visible')
        with patch('docx_text.MAX_TEXT',2):
            with self.assertRaises(ValueError): docx_text.extract(self.path,confirmed=True)
