import unittest
from dependency_policy import plan

A='a'*64
B='b'*64
C='c'*64
D='d'*64


class PolicyTests(unittest.TestCase):
    def row(self,version,digest,**kw):
        return dict(component='demo',api='v1',platform='win-x64',runtime='python312',version=version,digest=digest)|kw

    def decide(self,**kw):
        args=dict(api='v1',platform='win-x64',runtime='python312',
                  catalog=(self.row('1.0.0',A),self.row('2.0.0',B),
                           self.row('3.0.0',C,runtime='python313'),
                           self.row('4.0.0',D,api='v2')),revoked=frozenset(),
                  mode='auto',cache=frozenset((A,B)))
        return plan('demo',**(args|kw))

    def test_automatic_install_compatible_not_latest(self):
        r=self.decide()
        self.assertEqual((r['status'],r['target']),('stage-required',B))
        self.assertFalse(r['execution_allowed'])

    def test_healthy_keep_and_optional_update(self):
        self.assertEqual(self.decide(active=A,health='healthy')['status'],'healthy')
        r=self.decide(active=A,health='healthy',update=True)
        self.assertEqual(r['target'],B)
        self.assertTrue(r['active_usable'])

    def test_repair_same_version(self):
        self.assertEqual(self.decide(active=A,health='broken')['target'],A)
        self.assertEqual(self.decide(active=A,health='broken',repair=False)['status'],'repair-disabled')

    def test_revocation_overrides_rollback(self):
        r=self.decide(active=B,health='healthy',revoked=frozenset((B,)))
        self.assertFalse(r['active_usable'])
        self.assertEqual(r['target'],A)

    def test_offline_and_manual(self):
        self.assertEqual(self.decide(mode='offline',cache=frozenset())['status'],'cache-missing')
        self.assertEqual(self.decide(mode='manual')['status'],'review-required')
        self.assertEqual(self.decide(mode='manual',requested=True)['status'],'stage-required')
        self.assertTrue(self.decide(cache=frozenset())['network_allowed'])

    def test_unknown_safe_mode_no_action(self):
        self.assertEqual(self.decide(active=A,health='unknown')['status'],'reconcile-required')
        self.assertEqual(self.decide(safe_mode=True)['status'],'safe-mode')

    def test_ambiguous_and_inconsistent(self):
        with self.assertRaises(ValueError):
            self.decide(catalog=(self.row('1.0.0',A),self.row('1.0.0',B)))
        with self.assertRaises(ValueError): self.decide(health='healthy')

    def test_no_candidate(self):
        self.assertEqual(self.decide(revoked=frozenset((A,B)))['status'],'no-compatible-candidate')
