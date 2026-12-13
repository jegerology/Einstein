import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from activation_state import initialize, switch
from component_store import stage
from component_status import inspect_components


class StatusTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.store = self.root / 'store'
        self.store.mkdir()
        self.db = sqlite3.connect(self.root / 'state.sqlite')
        self.addCleanup(self.db.close)
        initialize(self.db)
        src = self.root / 'source'
        data = b"print('fixture-v1')\n"
        src.write_bytes(data)
        self.digest = hashlib.sha256(data).hexdigest()
        self.trusted = frozenset([self.digest])
        self.policy = (self.trusted, frozenset())
        for name in ('alpha', 'beta'):
            stage(self.store, name, src, self.digest, trusted=self.trusted,
                  revoked=frozenset(), confirmed=True)
            switch(self.db, name, -1, self.digest, trusted=self.trusted,
                   revoked=frozenset(), verified=self.trusted)

    def inspect(self, **registry):
        return inspect_components(self.db, self.store, registry)

    def artifact(self, name):
        return self.store / name / (self.digest + '.artifact')

    def test_no_execution_or_mutation(self):
        before = self.db.total_changes
        with patch('component_store.subprocess.run') as run:
            result = self.inspect(beta=self.policy, alpha=self.policy, gamma=self.policy)
            run.assert_not_called()
        self.assertEqual(result['state'], 'available')
        self.assertEqual([i['id'] for i in result['components']], ['alpha','beta','gamma'])
        self.assertEqual([i['status'] for i in result['components']],
                         ['bytes-verified-not-health','bytes-verified-not-health','inactive'])
        self.assertEqual(self.db.total_changes, before)
        self.assertFalse(self.db.in_transaction)

    def test_tamper_does_not_block_neighbor(self):
        p = self.artifact('alpha')
        p.chmod(0o600)
        p.write_bytes(b'changed')
        result = self.inspect(alpha=self.policy, beta=self.policy)
        self.assertEqual(result['state'], 'partial')
        self.assertEqual([i['status'] for i in result['components']],
                         ['artifact-invalid','bytes-verified-not-health'])
        self.assertEqual(p.read_bytes(), b'changed')

    def test_missing_and_revoked(self):
        p = self.artifact('alpha')
        p.chmod(0o600)
        p.unlink()
        result = self.inspect(alpha=self.policy, beta=(self.trusted,self.trusted))
        self.assertEqual([i['status'] for i in result['components']],
                         ['artifact-missing','policy-hold'])

    def test_corrupt_row_and_invalid_policy(self):
        self.db.execute("UPDATE activation_state SET digest='invalid' WHERE id='alpha'")
        self.db.commit()
        result = self.inspect(alpha=self.policy, beta=([],frozenset()))
        self.assertEqual([i['status'] for i in result['components']],
                         ['state-invalid','policy-invalid'])

    def test_missing_db_schema(self):
        self.db.execute('DROP TABLE activation_state')
        self.db.commit()
        result = self.inspect(alpha=self.policy, beta=self.policy)
        self.assertEqual(result['state'], 'unavailable')
        self.assertEqual([i['status'] for i in result['components']], ['state-unavailable']*2)

    def test_policy_hold_before_file_read(self):
        with patch('component_status._read') as read:
            result = self.inspect(alpha=(frozenset(),frozenset()))
            read.assert_not_called()
        self.assertEqual(result['components'][0]['status'], 'policy-hold')

    def test_boundaries(self):
        self.assertEqual(self.inspect(), {'state':'available','components':[]})
        with self.assertRaises(ValueError):
            inspect_components(self.db,self.store,{'../bad':self.policy})
        with self.assertRaises(ValueError):
            inspect_components(self.db,self.store,{'x'+str(i):self.policy for i in range(129)})

    def test_no_path_or_exception_disclosure(self):
        with patch('component_status._read',side_effect=OSError('private path')):
            result = self.inspect(alpha=self.policy)
        self.assertEqual(result['components'][0]['status'],'artifact-unavailable')
        self.assertNotIn('private path',repr(result))
