from pathlib import Path
import tempfile
import unittest
import zipfile
import text_index


class WordIndexTests(unittest.TestCase):
    def test_mixed_rebuild_and_invalid_docx_preserves_old_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            source=root/'source';source.mkdir()
            store=root/'index';store.mkdir()
            doc=source/'实验.docx'
            with zipfile.ZipFile(doc,'w') as z:
                z.writestr('[Content_Types].xml','<Types/>')
                z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>催化 Enzyme</w:t></w:r></w:p></w:body></w:document>')
            (source/'record.txt').write_text('enzyme fixture',encoding='utf-8')
            before=doc.read_bytes()
            text_index.initialize(store,confirmed=True)
            self.assertEqual(text_index.rebuild(store,source,('实验.docx','record.txt'),0,confirmed=True)['status'],'indexed')
            self.assertEqual(len(text_index.search(store,'enzyme')['matches']),2)
            self.assertEqual(text_index.search(store,'催化')['matches'][0]['relative_path'],'实验.docx')
            self.assertEqual(doc.read_bytes(),before)
            (source/'broken.docx').write_bytes(b'invalid')
            with self.assertRaises(ValueError):
                text_index.rebuild(store,source,('broken.docx',),1,confirmed=True)
            self.assertEqual(text_index.search(store,'enzyme')['revision'],1)
            self.assertEqual(len(text_index.search(store,'enzyme')['matches']),2)
