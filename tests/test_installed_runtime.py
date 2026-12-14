from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import installed_runtime as runtime


class InstalledRuntimeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()

    def test_no_implicit_initialization(self):
        with self.assertRaises(ValueError):
            runtime.initialize(self.root)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_manifest_changes_with_extra_and_damage(self):
        p=self.root/'python';p.mkdir()
        f=p/'fixture';f.write_bytes(b'original')
        a=runtime._manifest(self.root)
        f.write_bytes(b'changed')
        self.assertNotEqual(a,runtime._manifest(self.root))
        f.write_bytes(b'original')
        self.assertEqual(a,runtime._manifest(self.root))
        (p/'extra').mkdir()
        self.assertNotEqual(a,runtime._manifest(self.root))

    def test_missing_and_revoked_no_probe(self):
        runtime.initialize(self.root,confirmed=True)
        with patch('installed_runtime.bootstrap.candidate',return_value={'sha256':'a'*64}),patch('installed_runtime._probe') as probe,patch('installed_runtime.runtime_cache.ensure') as cache:
            self.assertEqual(runtime.inspect(self.root)['status'],'missing')
            self.assertEqual(runtime.ensure(self.root,confirmed=True,revoked=frozenset(('a'*64,)))['status'],'revoked')
            self.assertEqual(runtime.ensure(self.root)['status'],'confirmation-required')
            probe.assert_not_called()
            cache.assert_not_called()

    def test_modified_tree_not_executed(self):
        runtime.initialize(self.root,confirmed=True)
        gen='g-'+'a'*32
        p=self.root/'generations'/gen/'python';p.mkdir(parents=True)
        f=p/'fixture';f.write_bytes(b'original')
        manifest=runtime._manifest(p.parent)
        from contextlib import closing
        with closing(runtime._connect(self.root)) as db:
            db.execute('INSERT INTO active VALUES (1,0,?,?,?)',(gen,'b'*64,manifest))
            db.commit()
        f.write_bytes(b'changed')
        with patch('installed_runtime.bootstrap.candidate',return_value={'sha256':'b'*64}),patch('installed_runtime._probe') as probe:
            self.assertEqual(runtime.inspect(self.root)['status'],'damaged')
            self.assertEqual(runtime.inspect(self.root,revoked=frozenset(('b'*64,)))['status'],'held')
            probe.assert_not_called()
