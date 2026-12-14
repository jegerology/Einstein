from pathlib import Path
import tempfile
import unittest
import zipfile
from source_package import build,verify,FILES,MANIFEST


class SourcePackageTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.src=self.root/'src'
        self.src.mkdir()
        for name in FILES:
            p=self.src/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(name,encoding='utf-8')
        (self.src/'private.sqlite').write_bytes(b'synthetic not for package')
        self.commit='a'*40

    def test_allowlist_and_reproducible_bytes(self):
        a=self.root/'a.zip';b=self.root/'b.zip'
        self.assertEqual(build(self.src,a,self.commit),build(self.src,b,self.commit))
        self.assertEqual(a.read_bytes(),b.read_bytes())
        m=verify(a,self.commit)
        self.assertEqual(set(m['files']),set(FILES))
        self.assertNotIn('private.sqlite',m['files'])

    def test_wrong_commit_and_no_overwrite(self):
        a=self.root/'a.zip'
        build(self.src,a,self.commit)
        before=a.read_bytes()
        with self.assertRaises(ValueError): verify(a,'b'*40)
        with self.assertRaises(FileExistsError): build(self.src,a,self.commit)
        self.assertEqual(a.read_bytes(),before)

    def test_extra_entry_refused(self):
        a=self.root/'a.zip'
        build(self.src,a,self.commit)
        with zipfile.ZipFile(a,'a') as z:
            z.writestr('extra.txt','fixture')
        with self.assertRaises(ValueError): verify(a,self.commit)
