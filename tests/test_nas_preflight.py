import unittest
from nas_preflight import assess_destination


class Destination(unittest.TestCase):
    def setUp(self):
        self.p = dict(enabled=True, target_id="nas-test", protocol="smb", repository_id="repo-test")
        self.o = dict(state="observed", target_id="nas-test", repository_id="repo-test", writable=True)

    def check(self, status, p=None, o=None):
        self.assertEqual(assess_destination(self.p if p is None else p, self.o if o is None else o),
                         dict(status=status, write_allowed=False, fallback_allowed=False))

    def test_matching_not_authorized(self):
        for protocol in ("smb", "nfs", "sftp"):
            self.check("review-required", p=dict(self.p, protocol=protocol))

    def test_disabled(self):
        self.check("disabled", p=dict(self.p, enabled=False))

    def test_offline_or_unmounted_even_if_ids_match(self):
        for state in ("offline", "unmounted"):
            self.check("deferred", o=dict(self.o, state=state))

    def test_wrong_identity(self):
        for patch in ({"target_id": "other"}, {"repository_id": "other"}, {"repository_id": None}):
            self.check("identity-mismatch", o=dict(self.o, **patch))

    def test_not_writable(self):
        self.check("read-only", o=dict(self.o, writable=False))

    def test_invalid_metadata(self):
        for patch in ({"enabled": 1}, {"protocol": []}, {"target_id": "../nas"}, {"password": "synthetic"}):
            self.check("invalid", p=dict(self.p, **patch))
        for patch in ({"state": []}, {"writable": 1}, {"repository_id": []}, {"path": "synthetic"}):
            self.check("invalid", o=dict(self.o, **patch))
