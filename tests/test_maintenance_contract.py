import json
import unittest
from maintenance_contract import parse,review


class MaintenanceContractTests(unittest.TestCase):
    def setUp(self):
        self.owner=dict(app='wj',instance='a'*32,component='python',revision=4,
                        catalog_sha256='b'*64,state='idle',mode='auto',
                        coordinator_enabled=False,safe_mode=False)
        self.intent=dict(schema=1,app='wj',instance='a'*32,component='python',
                         operation='ensure',request_id='c'*32,expected_revision=4,
                         catalog_sha256='b'*64)
        self.grant=('wj','a'*32,'python','ensure','b'*64)

    def call(self,*,source='local',grant=None,owner=None,intent=None):
        raw=json.dumps(self.intent if intent is None else intent).encode()
        result=review(raw,owner=self.owner if owner is None else owner,
                      source=source,verified_grant=grant)
        self.assertFalse(result['execution_allowed'])
        self.assertFalse(result['network_allowed'])
        self.assertFalse(result['owner_mutation'])
        return result['status']

    def test_independent_without_coordinator(self):
        self.assertEqual(self.call(),'owner-plan-required')
        self.assertEqual(self.call(source='coordinator',grant=self.grant),'coordination-disabled')

    def test_coordinator_scope_and_local_policy(self):
        owner=self.owner|{'coordinator_enabled':True,'mode':'offline'}
        self.assertEqual(self.call(source='coordinator',owner=owner),'authorization-required')
        self.assertEqual(self.call(source='coordinator',owner=owner,grant=self.grant),'owner-plan-required')
        self.assertEqual(self.call(source='coordinator',owner=owner,grant=self.grant,
                                   intent=self.intent|{'operation':'update'}),'authorization-required')

    def test_owner_isolation(self):
        for changes in ({'app':'enzymech'},{'instance':'d'*32},{'component':'other'}):
            self.assertEqual(self.call(intent=self.intent|changes),'wrong-owner')

    def test_catalog_and_revision(self):
        self.assertEqual(self.call(intent=self.intent|{'catalog_sha256':'d'*64}),'catalog-mismatch')
        self.assertEqual(self.call(intent=self.intent|{'expected_revision':3}),'stale')

    def test_unknown_never_falls_back_to_duplicate(self):
        for source in ('local','coordinator'):
            self.assertEqual(self.call(source=source,grant=self.grant,
                owner=self.owner|{'coordinator_enabled':True,'state':'unknown'}),'reconcile-required')
        self.assertEqual(self.call(owner=self.owner|{'state':'busy'}),'busy')

    def test_safe_mode(self):
        owner=self.owner|{'safe_mode':True}
        self.assertEqual(self.call(owner=owner),'safe-mode')
        self.assertEqual(self.call(owner=owner,intent=self.intent|{'operation':'inspect'}),'owner-plan-required')

    def test_strict_input(self):
        for changes in ({'schema':True},{'expected_revision':True},{'operation':'exec'},
                        {'command':'pip install arbitrary'},{'path':'/tmp/x'},{'operation':[]}):
            self.assertEqual(self.call(intent=self.intent|changes),'invalid')
        for raw in (b'{"schema":1,"schema":1}',b' '*4097,b'\xff',b'['*2000):
            with self.assertRaises(ValueError): parse(raw)

    def test_reference_imports_without_einstein_tree(self):
        from pathlib import Path
        import shutil
        import subprocess
        import sys
        import tempfile
        module=Path(__file__).resolve().parents[1]/'maintenance_contract.py'
        with tempfile.TemporaryDirectory(prefix='independent-owner-') as tmp:
            root=Path(tmp).resolve()
            shutil.copyfile(module,root/'maintenance_contract.py')
            payload=json.dumps({'owner':self.owner,'intent':self.intent})
            script=(
                "import importlib.util,json,sys;"
                "s=importlib.util.spec_from_file_location('maintenance_contract',sys.argv[1]);"
                "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                "p=json.loads(sys.stdin.read());"
                "print(json.dumps(m.review(json.dumps(p['intent']).encode(),owner=p['owner'])))"
            )
            result=subprocess.run([sys.executable,'-I','-S','-c',script,str(root/'maintenance_contract.py')],
                                  input=payload,text=True,capture_output=True,timeout=10,cwd=root)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'],'owner-plan-required')
            self.assertFalse(json.loads(result.stdout)['execution_allowed'])

    def test_machine_readable_contract_matches_reference(self):
        from pathlib import Path
        import maintenance_contract as reference
        contract=json.loads((Path(__file__).resolve().parents[1]/'contracts/maintenance-v1-draft.json').read_text(encoding='utf-8'))
        self.assertEqual(set(contract['applications']),reference._APPS)
        self.assertEqual(set(contract['operations']),reference._OPS)
        self.assertEqual(set(contract['fields']),reference._FIELDS)
        self.assertEqual(contract['max_request_bytes'],reference._MAX)
        self.assertFalse(contract['authority']['execution_allowed'])
