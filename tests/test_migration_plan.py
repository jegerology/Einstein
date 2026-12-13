import unittest
from migration_plan import migration_plan


class Migration(unittest.TestCase):
    def setUp(self):
        self.c = dict(id="sample", version="1.2.3", lock_sha256="a"*64)
        self.s = dict(id="snapshot", host_id="host", inventory_sha256="b"*64, storage="backup")
        self.m = dict(schema=1, components=[self.c], snapshots=[self.s], preferences=dict(theme="system", language="zh-CN"))

    def test_counts_not_verified(self):
        m = dict(self.m, snapshots=[self.s, dict(self.s, id="remote", storage="reference")])
        self.assertEqual(migration_plan(m), dict(status="review-required", components=1, backup_claims=1,
            references_only=1, requires_device_reauthorization=True, autostart=False, restore_allowed=False))

    def test_sensitive_fields_rejected(self):
        for key in ("password", "path", "token", "ssh_key", "autostart"):
            with self.assertRaises(ValueError):
                migration_plan(dict(self.m, preferences=dict(self.m["preferences"], **{key: "synthetic"})))
            with self.assertRaises(ValueError):
                migration_plan(dict(self.m, components=[dict(self.c, **{key: "synthetic"})]))

    def test_duplicate(self):
        for patch in (dict(components=[self.c, self.c]), dict(snapshots=[self.s, self.s])):
            with self.assertRaises(ValueError):
                migration_plan(dict(self.m, **patch))

    def test_invalid(self):
        for patch in (dict(schema=True), dict(schema=2), dict(components=[None]), dict(snapshots=[dict(self.s, storage="unknown")]), dict(components=[dict(self.c, version="latest")]), dict(components=[dict(self.c, id="../sample")])):
            with self.assertRaises(ValueError):
                migration_plan(dict(self.m, **patch))

    def test_limits(self):
        with self.assertRaises(ValueError):
            migration_plan(dict(self.m, snapshots=[None]*1025))

    def test_empty(self):
        self.assertEqual(migration_plan(dict(self.m, components=[], snapshots=[]))["backup_claims"], 0)
