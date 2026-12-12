from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from activation_state import initialize, switch
from bounded_json import parse_request
from component_evidence import review_record, REQUIRED
from component_preflight import inspect_catalog
from fault_probe import probe
from migration_plan import migration_plan
from nas_preflight import assess_destination
from snapshot_manifest import validate_manifest, verify_bytes
from sqlite_recovery import create_snapshot, restore_snapshot
from startup_policy import login_plan


class FoundationIntegration(unittest.TestCase):
    def test_snapshot_manifest_restore_and_migration(self):
        with tempfile.TemporaryDirectory() as temp, closing(sqlite3.connect(":memory:")) as db:
            root = Path(temp)
            db.execute("CREATE TABLE data (value TEXT)")
            db.execute("INSERT INTO data VALUES ('synthetic')")
            db.commit()
            digest = create_snapshot(db, root / "backup.sqlite")
            data = (root / "backup.sqlite").read_bytes()
            manifest = dict(schema=1, snapshot_id="s1", host_id="host", files=[dict(
                path="backup.sqlite", size=len(data), sha256=digest)], references=[dict(id="remote")])
            self.assertEqual(validate_manifest(manifest)["references_not_backed_up"], 1)
            self.assertEqual(verify_bytes(manifest, {"backup.sqlite": data})["status"], "supplied-bytes-verified")
            plan = migration_plan(dict(schema=1, components=[], snapshots=[dict(id="s1", host_id="host",
                inventory_sha256="a"*64, storage="backup"), dict(id="remote", host_id="host",
                inventory_sha256="b"*64, storage="reference")], preferences=dict(theme="system", language="zh-CN")))
            self.assertEqual(plan["references_only"], 1)
            self.assertFalse(plan["restore_allowed"])
            restore_snapshot(root / "backup.sqlite", root / "recovered.sqlite", digest)
            with closing(sqlite3.connect(root / "recovered.sqlite")) as recovered:
                self.assertEqual(recovered.execute("SELECT value FROM data").fetchall(), [("synthetic",)])

    def test_untrusted_catalog_never_activates(self):
        catalog = parse_request(b'[{"id":"sample","version":"1.0.0","core_api":1,"kind":"tool"}]')
        self.assertFalse(inspect_catalog(catalog)[0]["execution_allowed"])
        digest = hashlib.sha256(b"synthetic").hexdigest()
        result = review_record(dict(id="sample", version="1.0.0", platform="linux-x64",
            artifact_sha256=digest, evidence={key: "b"*64 for key in REQUIRED}))
        self.assertFalse(result["execution_allowed"])
        with closing(sqlite3.connect(":memory:")) as db:
            initialize(db)
            self.assertEqual(switch(db, "sample", -1, digest, trusted=frozenset(),
                revoked=frozenset(), verified=frozenset()), "hold")
            self.assertEqual(db.execute("SELECT count(*) FROM activation_state").fetchone()[0], 0)

    def test_offline_nas_and_failed_worker_leave_startup_available(self):
        settings = dict(autostart=True, tray=True, background=True, backup_checks=True, update_checks=False)
        self.assertTrue(login_plan(settings)["core"])
        profile = dict(enabled=True, target_id="nas", protocol="smb", repository_id="repo")
        result = assess_destination(profile, dict(state="unmounted", target_id=None, repository_id=None, writable=False))
        self.assertEqual(result["status"], "deferred")
        self.assertFalse(result["fallback_allowed"])
        self.assertEqual(probe("crash"), "failed")
        self.assertEqual(probe("ok"), "ok")
        self.assertTrue(login_plan(settings, safe_mode=True)["core"])
        self.assertFalse(login_plan(settings, safe_mode=True)["background"])
