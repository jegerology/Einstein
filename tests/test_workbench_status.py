from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from activation_state import switch
from component_store import stage
from workspace_admin import DB_NAME, initialize
from workbench_status import overview, parse_registry


class WorkbenchStatus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / '工作区'
        self.root.mkdir()

    def fixture(self):
        initialize(self.root)
        store = self.root / 'components'
        store.mkdir()
        source = self.root / 'fixture'
        data = b"print('fixture-v1')\n"
        source.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        policy = dict(trusted=frozenset([digest]), revoked=frozenset())
        stage(store, 'alpha', source, digest, confirmed=True, **policy)
        with closing(sqlite3.connect(self.root / DB_NAME)) as db:
            switch(db, 'alpha', -1, digest, verified=policy['trusted'], **policy)
        raw = json.dumps({'alpha': {'trusted':[digest], 'revoked':[]}}).encode()
        return store / 'alpha' / (digest + '.artifact'), raw

    def test_no_implicit_initialization(self):
        report = overview(self.root)
        self.assertEqual(report['foundation']['core'], 'available')
        self.assertEqual(report['components']['state'], 'not-requested')
        self.assertEqual(report['workspace']['settings']['status'], 'unavailable')
        self.assertEqual(list(self.root.iterdir()), [])

    def test_composed_read_only(self):
        artifact, raw = self.fixture()
        db = self.root / DB_NAME
        original = db.read_bytes()
        with patch('component_store.subprocess.run') as run:
            result = overview(self.root, registry_raw=raw)
            run.assert_not_called()
        self.assertEqual(result['workspace']['settings']['status'], 'available')
        self.assertEqual(result['components']['components'][0]['status'], 'bytes-verified-not-health')
        self.assertFalse(result['foundation']['automatic_actions'])
        self.assertEqual(db.read_bytes(), original)

    def test_tampered_component_independent(self):
        artifact, raw = self.fixture()
        artifact.chmod(0o600)
        artifact.write_bytes(b'bad')
        result = overview(self.root, registry_raw=raw)
        self.assertEqual(result['components']['state'], 'partial')
        self.assertEqual(result['workspace']['tasks']['status'], 'available')
        self.assertEqual(artifact.read_bytes(), b'bad')

    def test_registry_rejected_without_losing_workspace(self):
        initialize(self.root)
        for raw in (b'{"alpha":{},"alpha":{}}', b'{"../bad":{}}', b'x'*131073):
            result = overview(self.root, registry_raw=raw)
            self.assertEqual(result['components']['state'], 'registry-invalid')
            self.assertEqual(result['workspace']['settings']['status'], 'available')

    def test_per_component_policy_validation(self):
        artifact, raw = self.fixture()
        data = json.loads(raw)
        data['beta'] = {'trusted':['not-a-digest'],'revoked':[]}
        result = overview(self.root, registry_raw=json.dumps(data).encode())
        self.assertEqual([i['status'] for i in result['components']['components']],
                         ['bytes-verified-not-health','policy-invalid'])

    def test_existing_candidate_without_component_table(self):
        initialize(self.root)
        with closing(sqlite3.connect(self.root / DB_NAME)) as db:
            db.execute('DROP TABLE activation_state')
            db.commit()
        result = overview(self.root, registry_raw=b'{"alpha":{"trusted":[],"revoked":[]}}')
        self.assertEqual(result['components']['state'], 'unavailable')
        self.assertEqual(result['workspace']['settings']['status'], 'available')
        with closing(sqlite3.connect(self.root / DB_NAME)) as db:
            self.assertIsNone(db.execute("SELECT name FROM sqlite_master WHERE name='activation_state'").fetchone())

    def test_cli_actual_process(self):
        artifact, raw = self.fixture()
        script = Path(__file__).resolve().parents[1] / 'workbench_status.py'
        p = subprocess.run([sys.executable, str(script), '--directory', str(self.root),
                            '--components'], input=raw, capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout)['components']['state'], 'available')

    def test_corrupt_settings_does_not_hide_components(self):
        artifact, raw = self.fixture()
        with closing(sqlite3.connect(self.root / DB_NAME)) as db:
            db.execute("UPDATE user_settings SET payload='invalid'")
            db.commit()
        result = overview(self.root, registry_raw=raw)
        self.assertEqual(result['workspace']['settings']['status'], 'unavailable')
        self.assertEqual(result['components']['state'], 'available')
