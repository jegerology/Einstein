import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from runtime_bootstrap import _name,_link,_url_ok,extract,PINS


class RuntimeBootstrapTests(unittest.TestCase):
    def test_pins(self):
        for _,sha in PINS.values():
            self.assertRegex(sha,r'^[a-f0-9]{64}$')

    def test_path_rejection(self):
        for name in ('../evil','python/../evil','/python/x','python/CON.txt','python/x:ads','python/a\\b','python/a.'):
            with self.assertRaises(ValueError): _name(name)
        with self.assertRaises(ValueError): _link('python/bin/a','../../evil',False)
        self.assertEqual(_link('python/bin/a','../lib/b',False),'python/lib/b')

    def test_redirect_gate(self):
        self.assertTrue(_url_ok('https://release-assets.githubusercontent.com/a'))
        for url in ('http://github.com/a','https://github.com.evil.example/a','https://u@github.com/a'):
            self.assertFalse(_url_ok(url))

    def test_extract_and_materialize_internal_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            archive=root/'fixture.tar.gz'
            dest=root/'dest';dest.mkdir()
            with tarfile.open(archive,'w:gz') as t:
                a=tarfile.TarInfo('python/bin/a');a.size=3
                t.addfile(a,io.BytesIO(b'abc'))
                b=tarfile.TarInfo('python/bin/b');b.type=tarfile.SYMTYPE;b.linkname='a'
                t.addfile(b)
            r=extract(archive,dest)
            self.assertEqual(r['materialized_links'],1)
            self.assertEqual((dest/'python/bin/b').read_bytes(),b'abc')
            self.assertFalse((dest/'python/bin/b').is_symlink())

    def test_reject_escaping_tar(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            archive=root/'fixture.tar.gz'
            dest=root/'dest';dest.mkdir()
            with tarfile.open(archive,'w:gz') as t:
                a=tarfile.TarInfo('python/../../escape');a.size=1
                t.addfile(a,io.BytesIO(b'x'))
            with self.assertRaises(ValueError): extract(archive,dest)
            self.assertFalse((root/'escape').exists())
