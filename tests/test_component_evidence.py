import unittest
from component_evidence import review_record, REQUIRED


class Evidence(unittest.TestCase):
    def setUp(self):
        self.record = {"id": "sample", "version": "1.0.0", "platform": "linux-x64",
                       "artifact_sha256": "a"*64, "evidence": {key: "b"*64 for key in REQUIRED}}

    def test_complete_not_approved(self):
        self.assertEqual(review_record(self.record), {"status": "independent-review-required", "missing": [], "execution_allowed": False})

    def test_missing(self):
        del self.record["evidence"]["license"]
        self.assertEqual(review_record(self.record), {"status": "hold", "missing": ["license"], "execution_allowed": False})

    def test_claim_cannot_authorize(self):
        self.assertEqual(review_record(dict(self.record, approved=True))["status"], "invalid")

    def test_invalid_evidence(self):
        for evidence in ({"source": True}, {"source": "example"}, {"unknown": "a"*64}, []):
            self.assertEqual(review_record(dict(self.record, evidence=evidence))["status"], "invalid")

    def test_identity(self):
        for patch in ({"id": "../example"}, {"version": "latest"}, {"platform": "any space"}, {"artifact_sha256": "x"}):
            self.assertEqual(review_record(dict(self.record, **patch))["status"], "invalid")
