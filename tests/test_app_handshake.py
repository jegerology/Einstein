import unittest
from app_handshake import negotiate


class Handshake(unittest.TestCase):
    def setUp(self):
        self.offer = dict(app_id="sample", protocols=[1, 2], capabilities=["task.plan", "exchange.preview"])

    def test_highest_common(self):
        self.assertEqual(negotiate(self.offer, frozenset((1, 2, 3))), dict(status="review-required", protocol=2,
            declared_capabilities=["exchange.preview", "task.plan"], execute_allowed=False))

    def test_old_app_and_no_overlap(self):
        self.assertEqual(negotiate(self.offer, frozenset((1,)))["protocol"], 1)
        self.assertEqual(negotiate(self.offer, frozenset((3,)))["status"], "incompatible")

    def test_malformed_never_grants(self):
        for patch in (dict(app_id="../sample"), dict(protocols=[True]), dict(protocols=[1, 1]),
                      dict(capabilities=["task.plan", "task.plan"]), dict(capabilities=[[]]), dict(capabilities=["shell"]),
                      dict(command="example"), dict(protocols=list(range(1, 34)))):
            result = negotiate(dict(self.offer, **patch), frozenset((1,)))
            self.assertEqual(result["status"], "invalid")
            self.assertFalse(result["execute_allowed"])

    def test_local_policy(self):
        for policy in ({1}, frozenset(), frozenset((True,))):
            with self.assertRaises(ValueError):
                negotiate(self.offer, policy)

    def test_no_mutation(self):
        import copy
        before = copy.deepcopy(self.offer)
        negotiate(self.offer, frozenset((1,)))
        self.assertEqual(self.offer, before)
