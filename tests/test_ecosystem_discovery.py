import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import ecosystem_discovery as d


class EcosystemDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def write(self,app,**changes):
        doc=dict(schema=1,offer=dict(app_id=app,protocols=[1],capabilities=['exchange.preview','github.write']),
                 service_id=app+'-service',instance_id=app+'-instance',identity_fingerprint='a'*64,port=12345)
        (self.root/(app+'.json')).write_text(json.dumps(doc|changes),encoding='utf-8')

    def read(self):
        return {r['app_id']:r for r in d.discover(self.root,confirmed=True)['apps']}

    def test_no_implicit_reads(self):
        with patch('pathlib.Path.lstat',side_effect=AssertionError('read')):
            self.assertEqual(d.discover(self.root)['status'],'confirmation-required')

    def test_valid_declaration_does_not_authorize(self):
        self.write('wj')
        r=self.read()
        self.assertEqual(r['wj']['status'],'declared-review-required')
        self.assertEqual(r['wj']['candidate_capabilities'],['exchange.preview'])
        self.assertFalse(r['wj']['connected'])
        self.assertFalse(r['wj']['identity_verified'])
        self.assertFalse(r['wj']['execute_allowed'])
        self.assertEqual(r['enzymech']['status'],'not-reported')

    def test_wrong_owner_and_incompatible(self):
        self.write('wj',offer=dict(app_id='enzymech',protocols=[1],capabilities=[]))
        self.write('enzymech',offer=dict(app_id='enzymech',protocols=[2],capabilities=[]))
        r=self.read()
        self.assertEqual(r['wj']['status'],'invalid-advertisement')
        self.assertEqual(r['enzymech']['status'],'incompatible')

    def test_conflicting_endpoint(self):
        self.write('wj');self.write('enzymech')
        r=self.read()
        self.assertEqual(r['wj']['status'],'conflicting-declaration')
        self.assertEqual(r['enzymech']['status'],'conflicting-declaration')
        self.assertEqual(r['wj']['candidate_capabilities'],[])

    def test_oversize_and_duplicate_fields(self):
        (self.root/'wj.json').write_bytes(b'x'*(d.MAX_BYTES+1))
        (self.root/'enzymech.json').write_bytes(b'{"schema":1,"schema":1}')
        r=self.read()
        self.assertEqual(r['wj']['status'],'invalid-advertisement')
        self.assertEqual(r['enzymech']['status'],'invalid-advertisement')
