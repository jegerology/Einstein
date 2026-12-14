from pathlib import Path
import tempfile
import unittest
import text_index as index


class TextIndexTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        base=Path(t.name).resolve()
        self.source=base/'source';self.source.mkdir()
        self.store=base/'index';self.store.mkdir()
        (self.source/'实验.txt').write_text('催化机制 AND Enzyme',encoding='utf-8')
        (self.source/'other.md').write_text('separate unselected text',encoding='utf-8')
        index.initialize(self.store,confirmed=True)

    def test_explicit_files_unicode_and_source_preserved(self):
        self.assertEqual(index.rebuild(self.store,self.source,('实验.txt',),0)['status'],'confirmation-required')
        r=index.rebuild(self.store,self.source,('实验.txt',),0,confirmed=True)
        self.assertEqual(r['revision'],1)
        for q in ('催化','enzyme'):
            self.assertEqual(index.search(self.store,q)['matches'][0]['relative_path'],'实验.txt')
        self.assertEqual(index.search(self.store,'unselected')['matches'],[])
        self.assertEqual((self.source/'实验.txt').read_text(encoding='utf-8'),'催化机制 AND Enzyme')

    def test_failed_rebuild_preserves_previous_snapshot(self):
        index.rebuild(self.store,self.source,('实验.txt',),0,confirmed=True)
        (self.source/'bad.txt').write_bytes(b'\xff\x00')
        with self.assertRaises((ValueError,UnicodeError)):
            index.rebuild(self.store,self.source,('other.md','bad.txt'),1,confirmed=True)
        self.assertEqual(index.search(self.store,'enzyme')['revision'],1)
        self.assertEqual(len(index.search(self.store,'enzyme')['matches']),1)

    def test_stale_and_rebuild(self):
        index.rebuild(self.store,self.source,('实验.txt',),0,confirmed=True)
        self.assertEqual(index.rebuild(self.store,self.source,('other.md',),0,confirmed=True)['status'],'stale')
        index.rebuild(self.store,self.source,('other.md',),1,confirmed=True)
        self.assertEqual(index.search(self.store,'enzyme')['matches'],[])
        self.assertTrue((self.source/'实验.txt').is_file())

    def test_paths_and_types(self):
        for name in ('../outside.txt','/absolute.txt','.hidden.txt','x\\y.txt','a:stream.txt'):
            with self.assertRaises(ValueError): index.rebuild(self.store,self.source,(name,),0,confirmed=True)
        (self.source/'document.pdf').write_bytes(b'fixture')
        with self.assertRaises(ValueError): index.rebuild(self.store,self.source,('document.pdf',),0,confirmed=True)

    def test_snapshot_discloses_staleness(self):
        index.rebuild(self.store,self.source,('实验.txt',),0,confirmed=True)
        (self.source/'实验.txt').write_text('changed',encoding='utf-8')
        r=index.search(self.store,'enzyme')
        self.assertTrue(r['snapshot_only'])
        self.assertFalse(r['source_freshness_checked'])
        self.assertEqual(len(r['matches']),1)
