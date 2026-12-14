import unittest

from component_preflight import inspect_catalog


class Preflight(unittest.TestCase):
    def setUp(self):
        self.good = {"id": "synthetic-tool", "version": "1.2.3", "core_api": 1, "kind": "tool"}

    def status(self, *entries):
        results = inspect_catalog(list(entries))
        self.assertTrue(all(r["execution_allowed"] is False for r in results))
        return [r["status"] for r in results]

    def test_empty(self):
        self.assertEqual(inspect_catalog([]), [])

    def test_valid_never_authorizes(self):
        self.assertEqual(self.status(self.good), ["review-required"])

    def test_incompatible_does_not_block_other(self):
        other = dict(self.good, id="other", core_api=2)
        self.assertEqual(self.status(other, self.good), ["incompatible-api", "review-required"])

    def test_malformed_does_not_block_other(self):
        self.assertEqual(self.status(None, self.good), ["invalid-metadata", "review-required"])

    def test_duplicate_including_invalid(self):
        self.assertEqual(self.status(self.good, {"id": self.good["id"]}), ["duplicate-id", "duplicate-id"])

    def test_untrusted_extra_fields(self):
        for extra in ({"trusted": True}, {"command": "example"}, {"path": "../example"}):
            self.assertEqual(self.status(dict(self.good, **extra)), ["invalid-metadata"])

    def test_malformed_fields(self):
        for patch in ({"id": "../example"}, {"version": "01.0.0"}, {"version": "1.2.3-beta"},
                      {"core_api": True}, {"core_api": 0}, {"kind": []}, {"kind": "unknown"}):
            self.assertEqual(self.status(dict(self.good, **patch)), ["invalid-metadata"])

    def test_bad_envelope(self):
        for payload in ({}, [None] * 1025):
            with self.assertRaises(ValueError):
                inspect_catalog(payload)

    def test_no_mutation(self):
        before = self.good.copy()
        inspect_catalog([self.good])
        self.assertEqual(self.good, before)

    def test_output_does_not_echo_input(self):
        self.assertEqual(inspect_catalog([{"id": "private-example"}]),
                         [{"index": 0, "status": "invalid-metadata", "execution_allowed": False}])
