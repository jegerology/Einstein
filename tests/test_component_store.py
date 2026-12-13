import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import os
from activation_state import initialize
from component_store import StoreError, stage, activate_fixture, run_active_fixture


class ComponentStore(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.store = self.root / 'store'; self.store.mkdir()
        self.db = sqlite3.connect(self.root / 'state.sqlite'); self.addCleanup(self.db.close)
        initialize(self.db)
        self.files = {}
        for name, data in [('a', b"print('fixture-v1')\n"), ('b', b"print('fixture-v2')\n"), ('bad', b'raise SystemExit(7)\n'), ('other', b'print("unreviewed")\n')]:
            p = self.root / name; p.write_bytes(data)
            self.files[name] = (p, hashlib.sha256(data).hexdigest())
        self.policy = dict(trusted=frozenset(d for _,d in self.files.values()), revoked=frozenset(), confirmed=True)

    def staged(self, name, component='sample', **patch):
        p,d = self.files[name]
        return stage(self.store, component, p,d, **(self.policy | patch))

    def activate(self, name, generation, component='sample', **patch):
        return activate_fixture(self.db,self.store,component,self.files[name][1],generation,**(self.policy | patch))

    def run_fixture(self, component='sample', **patch):
        return run_active_fixture(self.db,self.store,component,**(self.policy | patch))

    def test_install_switch_rollback_actual_process(self):
        self.assertEqual(self.staged('a'),'staged')
        self.assertEqual(self.activate('a',-1),'recorded')
        self.assertEqual(self.run_fixture(),'fixture-v1')
        self.assertEqual(self.staged('b'),'staged')
        self.assertEqual(self.activate('b',0),'recorded')
        self.assertEqual(self.run_fixture(),'fixture-v2')
        self.assertEqual(self.activate('a',1),'recorded')
        self.assertEqual(self.run_fixture(),'fixture-v1')
        self.assertEqual(len(list((self.store/'sample').iterdir())),2)

    def test_failed_candidate_keeps_other_components(self):
        for c in ('sample','second'):
            self.staged('a',c); self.activate('a',-1,c)
        self.staged('bad')
        self.assertEqual(self.activate('bad',0),'health-failed')
        self.assertEqual(self.run_fixture(),'fixture-v1')
        self.assertEqual(self.run_fixture('second'),'fixture-v1')

    def test_no_arbitrary_execution(self):
        self.staged('other')
        with patch('component_store.subprocess.run') as run:
            with self.assertRaisesRegex(StoreError,'fixture-only'): self.activate('other',-1)
            run.assert_not_called()

    def test_revocation_and_stale(self):
        self.staged('a'); self.staged('b'); self.activate('a',-1); self.activate('b',0)
        self.assertEqual(self.activate('a',1,revoked=frozenset((self.files['a'][1],))),'hold')
        self.assertEqual(self.activate('a',0),'stale')
        self.assertIsNone(self.run_fixture(revoked=frozenset((self.files['b'][1],))))
        self.assertEqual(self.run_fixture(),'fixture-v2')

    def test_no_overwrite_and_tamper(self):
        self.staged('a'); self.activate('a',-1)
        self.assertEqual(self.staged('a'),'already-staged')
        dest=self.store/'sample'/(self.files['a'][1]+'.artifact')
        dest.chmod(0o600); dest.write_bytes(b'changed')
        with self.assertRaisesRegex(StoreError,'stored-artifact-mismatch'): self.staged('a')
        with self.assertRaisesRegex(StoreError,'stored-artifact-mismatch'): self.run_fixture()
        self.assertEqual(dest.read_bytes(),b'changed')

    def test_confirmation_and_untrusted_before_write(self):
        with self.assertRaisesRegex(StoreError,'confirmation-required'): self.staged('a',confirmed=False)
        with self.assertRaisesRegex(StoreError,'hold'): self.staged('a',trusted=frozenset())
        self.files['a'][0].write_bytes(b'changed')
        with self.assertRaisesRegex(StoreError,'artifact-mismatch'): self.staged('a')
        self.assertEqual(list(self.store.iterdir()),[])

    def test_publication_failure_preserves_active(self):
        self.staged('a'); self.activate('a',-1)
        with patch('component_store.os.link',side_effect=OSError('fixture')):
            with self.assertRaises(OSError): self.staged('b')
        self.assertEqual(self.run_fixture(),'fixture-v1')
        self.assertEqual(len(list((self.store/'sample').iterdir())),1)

    def test_invalid_identity_and_large_file(self):
        with self.assertRaisesRegex(StoreError,'invalid-identity'): self.staged('a','../escape')
        self.files['a'][0].write_bytes(b'x'*(1024*1024+1))
        with self.assertRaisesRegex(StoreError,'artifact-size'): self.staged('a')
        self.assertEqual(list(self.store.iterdir()),[])
