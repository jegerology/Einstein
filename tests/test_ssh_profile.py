import base64
import unittest
from ssh_profile import plan_profile


class SSHProfile(unittest.TestCase):
    def setUp(self):
        self.profile = dict(schema=1, profile_id="synthetic", ssh_alias="fixture-host",
                            host_key_sha256="SHA256:" + base64.b64encode(bytes(32)).decode().rstrip("="),
                            backend="worker", enabled=True)

    def test_all_backends_are_only_plans(self):
        for backend in ("manual", "worker", "slurm"):
            self.assertEqual(plan_profile(dict(self.profile, backend=backend)),
                             dict(status="approval-required", connection_allowed=False, execute_allowed=False))

    def test_disabled(self):
        self.assertEqual(plan_profile(dict(self.profile, enabled=False))["status"], "disabled")

    def test_reject_options_and_paths(self):
        for alias in ("-oProxyCommand", "user@host", "a b", "a;cmd", "../host", "a/b", "a\n", "a:b", "*"):
            self.assertEqual(plan_profile(dict(self.profile, ssh_alias=alias))["status"], "invalid")

    def test_reject_noncanonical_fingerprint(self):
        for value in ("SHA256:" + "A"*42 + "B", "SHA256:" + "A"*43 + "=", "MD5:example", None):
            self.assertEqual(plan_profile(dict(self.profile, host_key_sha256=value))["status"], "invalid")

    def test_reject_credentials_and_commands(self):
        for key in ("password", "private_key", "command", "port_forward", "config_path"):
            self.assertEqual(plan_profile(dict(self.profile, **{key: "synthetic"}))["status"], "invalid")

    def test_types(self):
        for patch in (dict(schema=True), dict(enabled=1), dict(backend=[]), dict(profile_id="../id")):
            self.assertEqual(plan_profile(dict(self.profile, **patch))["status"], "invalid")
