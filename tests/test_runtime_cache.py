import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import runtime_cache as cache


class RuntimeCacheTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()
        self.data=b'generated fixture archive'
        self.sha=hashlib.sha256(self.data).hexdigest()
        self.row={'sha256':self.sha,'filename':'fixture.tar.gz'}
        p=patch('runtime_cache.candidate',return_value=self.row)
        p.start();self.addCleanup(p.stop)
        def obtain(root):
            path=root/self.row['filename']
            path.write_bytes(self.data)
            return path,self.row
        p=patch('runtime_cache.obtain',side_effect=obtain)
        self.obtain=p.start();self.addCleanup(p.stop)

    def test_offline_and_unconfirmed_no_download(self):
        self.assertEqual(cache.ensure(self.root,confirmed=True)['status'],'offline-unavailable')
        self.assertEqual(cache.ensure(self.root,online=True)['status'],'confirmation-required')
        self.obtain.assert_not_called()

    def test_reuse_and_repair(self):
        first=cache.ensure(self.root,online=True,confirmed=True)
        self.assertTrue(first['downloaded'])
        old=first['path']
        self.assertEqual(cache.ensure(self.root)['path'],old)
        self.obtain.assert_called_once()
        old.write_bytes(b'corrupt')
        self.assertEqual(cache.inspect(self.root)['status'],'damaged')
        self.assertEqual(cache.ensure(self.root,confirmed=True)['status'],'offline-unavailable')
        result=cache.ensure(self.root,online=True,confirmed=True)
        self.assertEqual(result['status'],'ready')
        self.assertNotEqual(result['path'],old)
        self.assertEqual(old.read_bytes(),b'corrupt')
        self.assertEqual(result['damaged'],1)
        self.assertEqual(self.obtain.call_count,2)

    def test_unknown_entry_holds(self):
        (self.root/'private.txt').write_bytes(b'keep')
        self.assertEqual(cache.ensure(self.root,online=True,confirmed=True)['status'],'cache-held')
        self.obtain.assert_not_called()

    def test_bound_prevents_unlimited_repair(self):
        for i in range(cache.MAX_ENTRIES):
            (self.root/(self.sha+'-'+f'{i:032x}'+'.tar.gz')).write_bytes(b'bad')
        self.assertEqual(cache.ensure(self.root,online=True,confirmed=True)['status'],'cache-held')
        self.obtain.assert_not_called()
