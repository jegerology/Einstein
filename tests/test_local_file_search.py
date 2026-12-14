from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import local_file_search as search


class LocalSearchTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base=Path(t.name).resolve()
        self.root=self.base/'selected';self.root.mkdir()
        self.outside=self.base/'outside';self.outside.mkdir()
        (self.outside/'实验-secret.txt').write_text('private',encoding='utf-8')
        (self.root/'sub').mkdir()
        (self.root/'sub'/'实验-A.txt').write_text('generated',encoding='utf-8')
        (self.root/'EXPERIMENT.TXT').write_bytes(b'fixture')
        (self.root/'.hidden').mkdir()
        (self.root/'.hidden'/'实验-hidden.txt').write_bytes(b'fixture')

    def test_explicit_scope_and_filename_only(self):
        self.assertEqual(search.search(self.root,'实验')['status'],'confirmation-required')
        r=search.search(self.root,'实验',confirmed=True)
        self.assertEqual([x['relative_path'] for x in r['matches']],['sub/实验-A.txt'])
        self.assertFalse(r['content_read'])
        self.assertFalse(r['index_persisted'])
        self.assertFalse(r['network_used'])
        self.assertEqual(search.search(self.root,'experiment',confirmed=True)['matches'][0]['relative_path'],'EXPERIMENT.TXT')

    def test_no_content_read(self):
        with patch('pathlib.Path.open',side_effect=AssertionError('file content read')):
            self.assertEqual(search.search(self.root,'generated',confirmed=True)['matches'],[])

    def test_result_and_scan_budgets(self):
        r=search.search(self.root,'.txt',confirmed=True,limit=1)
        self.assertEqual(len(r['matches']),1)
        with patch('local_file_search.MAX_ENTRIES',1):
            r=search.search(self.root,'txt',confirmed=True)
            self.assertTrue(r['truncated'])
            self.assertLessEqual(r['entries_examined'],1)

    def test_reject_root_and_invalid_query(self):
        with self.assertRaises(ValueError): search.search(Path(self.root.anchor),'a',confirmed=True)
        with self.assertRaises(ValueError): search.search(self.root,' ',confirmed=True)

    def test_symlink_is_not_followed(self):
        try:
            (self.root/'link').symlink_to(self.outside,target_is_directory=True)
        except OSError:
            self.skipTest('symlink creation unavailable')
        r=search.search(self.root,'secret',confirmed=True)
        self.assertEqual(r['matches'],[])
        self.assertGreater(r['entries_skipped'],0)
