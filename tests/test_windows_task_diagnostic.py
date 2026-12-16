from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import windows_task_diagnostic as task
import installed_runtime
import runtime_policy


class WindowsTaskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.bundle=base/'bundle';self.bundle.mkdir()
        self.exe=self.bundle/'EinsteinDiagnostic.exe';self.exe.write_bytes(b'fixture only')
        self.dll=self.bundle/'dependency.dll';self.dll.write_bytes(b'fixture')
        self.store=base/'store';self.store.mkdir()
        installed_runtime.initialize(self.store,confirmed=True)
        p=runtime_policy.initialize(self.store,confirmed=True)
        runtime_policy.configure(self.store,p['revision'],mode='offline',interval=3600,confirmed=True)
        self.name='EinsteinDiagnostic-'+'a'*32
        self.sid='S-1-5-21-123-456-789-1001'
        self.sha=task.bundle_digest(self.bundle)
        self.xml=base/'task.xml'

    def grant(self):
        runtime_policy.configure_background(self.store,runtime_policy.read(self.store)['revision'],enabled=True,confirmed=True)

    def definition(self):
        return task.task_xml(self.name,self.exe,self.store,self.sid,self.sha,confirmed=True)

    def test_consent_and_complete_bundle(self):
        with self.assertRaises(ValueError):self.definition()
        self.grant()
        self.assertTrue(task.validate_export(self.definition(),self.definition()))
        self.dll.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.definition()

    def test_strict_action_principal_and_no_trigger(self):
        self.grant()
        expected=self.definition()
        for path,value in [('Actions/Exec/Arguments','other arguments'),('Principals/Principal/RunLevel','HighestAvailable'),
                           ('Settings/StartWhenAvailable','true')]:
            root=ET.fromstring(expected)
            node=root.find('/'.join(task.N+x for x in path.split('/')))
            node.text=value
            self.assertFalse(task.validate_export(ET.tostring(root,encoding='utf-16'),expected))
        root=ET.fromstring(expected)
        ET.SubElement(ET.SubElement(root,task.N+'Triggers'),task.N+'LogonTrigger')
        self.assertFalse(task.validate_export(ET.tostring(root,encoding='utf-16'),expected))

    def test_no_implicit_registration_or_overwrite(self):
        self.grant()
        raw=self.definition();self.xml.write_bytes(raw)
        with patch('windows_task_diagnostic._task') as call,patch('windows_task_diagnostic.query',return_value=raw):
            self.assertEqual(task.register(self.name,self.xml,raw)['status'],'confirmation-required')
            self.assertEqual(task.register(self.name,self.xml,raw,confirmed=True)['status'],'conflict')
            call.assert_not_called()

    def test_conflicting_task_not_run_or_removed(self):
        self.grant()
        raw=self.definition()
        root=ET.fromstring(raw)
        root.find(task.N+'Actions/'+task.N+'Exec/'+task.N+'Command').text='different'
        with patch('windows_task_diagnostic.query',return_value=ET.tostring(root,encoding='utf-16')),patch('windows_task_diagnostic._task') as call:
            self.assertEqual(task.trigger(self.name,raw,confirmed=True)['status'],'conflict')
            self.assertEqual(task.remove(self.name,raw,confirmed=True)['status'],'conflict')
            call.assert_not_called()


    def test_documented_defaults_and_equivalent_duration(self):
        self.grant()
        expected=self.definition()
        root=ET.fromstring(expected)
        settings=root.find(task.N+'Settings')
        for name in ('MultipleInstancesPolicy','StartWhenAvailable','AllowStartOnDemand','Enabled','Hidden'):
            settings.remove(settings.find(task.N+name))
        settings.find(task.N+'ExecutionTimeLimit').text='PT300S'
        settings.find(task.N+'DisallowStartIfOnBatteries').text='0'
        principal=root.find(task.N+'Principals/'+task.N+'Principal')
        principal.set('id','NormalizedOwner')
        root.find(task.N+'Actions').set('Context','NormalizedOwner')
        observed=ET.tostring(root,encoding='utf-16')
        self.assertEqual(task.export_mismatches(observed,expected),[])
        root.find(task.N+'Actions').set('Context','unrelated')
        self.assertIn('Actions/Context',task.export_mismatches(ET.tostring(root,encoding='utf-16'),expected))

    def test_missing_nondefault_setting_and_duplicate_identity_held(self):
        self.grant()
        expected=self.definition()
        root=ET.fromstring(expected)
        settings=root.find(task.N+'Settings')
        settings.remove(settings.find(task.N+'DisallowStartIfOnBatteries'))
        principal=root.find(task.N+'Principals/'+task.N+'Principal')
        ET.SubElement(principal,task.N+'UserId').text=self.sid
        errors=task.export_mismatches(ET.tostring(root,encoding='utf-16'),expected)
        self.assertIn('Settings/DisallowStartIfOnBatteries',errors)
        self.assertIn('Principal/UserId',errors)

    def test_query_failure_is_not_absence(self):
        from types import SimpleNamespace
        import base64
        self.grant()
        raw=self.definition()
        for result in (SimpleNamespace(returncode=1,stdout=b''),SimpleNamespace(returncode=0,stdout=b'garbage')):
            with patch('windows_task_diagnostic._call',return_value=result),self.assertRaises(RuntimeError):
                task.query(self.name)
        with patch('windows_task_diagnostic._call',return_value=SimpleNamespace(returncode=0,stdout=b'ABSENT\n')):
            self.assertIsNone(task.query(self.name))
        for prefix in (b'XML:',b'XML::',b'XML:2:',b'XML:00:'):
            with self.subTest(prefix=prefix),patch('windows_task_diagnostic._call',return_value=SimpleNamespace(
                    returncode=0,stdout=prefix+base64.b64encode(raw))),self.assertRaises(RuntimeError):
                task.query(self.name)
        with patch('windows_task_diagnostic._call',return_value=SimpleNamespace(returncode=0,stdout=b'XML:0:'+base64.b64encode(raw))):
            self.assertEqual(task.query(self.name),task.NativeExport(raw,0))

    def test_omitted_runlevel_requires_native_low_and_explicit_reference(self):
        self.grant()
        expected=self.definition()
        root=ET.fromstring(expected)
        principal=root.find(task.N+'Principals/'+task.N+'Principal')
        principal.remove(principal.find(task.N+'RunLevel'))
        raw=ET.tostring(root,encoding='utf-8')
        self.assertFalse(task.validate_export(raw,expected))
        self.assertTrue(task.validate_export(task.NativeExport(raw,0),expected))
        self.assertFalse(task.validate_export(task.NativeExport(raw,0),raw))
        for level in (1,None,False,'0'):
            self.assertFalse(task.validate_export(task.NativeExport(raw,level),expected))
        for tag in ('UserId','LogonType'):
            node=principal.find(task.N+tag)
            principal.remove(node)
            self.assertFalse(task.validate_export(task.NativeExport(ET.tostring(root),0),expected))
            principal.append(node)

    def test_unsafe_or_ambiguous_runlevel_blocks_run_and_deletion(self):
        self.grant()
        expected=self.definition()
        for values,level in [((),1),(('LeastPrivilege',),1),(('HighestAvailable',),0),
                             (('',),0),(('0',),0),(('LeastPrivilege','LeastPrivilege'),0)]:
            root=ET.fromstring(expected)
            principal=root.find(task.N+'Principals/'+task.N+'Principal')
            principal.remove(principal.find(task.N+'RunLevel'))
            for value in values:
                ET.SubElement(principal,task.N+'RunLevel').text=value
            observed=task.NativeExport(ET.tostring(root),level)
            with self.subTest(values=values,level=level),patch.object(task,'query',return_value=observed),patch.object(task,'_task') as call:
                self.assertEqual(task.trigger(self.name,expected,confirmed=True)['status'],'conflict')
                self.assertEqual(task.remove(self.name,expected,confirmed=True)['mismatches'],['Principal/RunLevel'])
                call.assert_not_called()

    def test_native_omission_registration_trigger_and_cleanup(self):
        import base64
        from types import SimpleNamespace
        self.grant()
        expected=self.definition()
        self.xml.write_bytes(expected)
        root=ET.fromstring(expected)
        principal=root.find(task.N+'Principals/'+task.N+'Principal')
        principal.remove(principal.find(task.N+'RunLevel'))
        absent=SimpleNamespace(returncode=0,stdout=b'ABSENT\r\n')
        found=SimpleNamespace(returncode=0,stdout=b'XML:0:'+base64.b64encode(ET.tostring(root)))
        ok=SimpleNamespace(returncode=0)
        with patch.object(task,'_call',side_effect=[absent,ok,found,found,ok,found,ok,absent]) as call:
            result=task.register(self.name,self.xml,expected,confirmed=True)
            self.assertEqual(result['status'],'registered')
            self.assertEqual(result['run_level_source'],'com-only')
            self.assertEqual(task.trigger(self.name,expected,confirmed=True)['status'],'triggered')
            self.assertEqual(task.remove(self.name,expected,confirmed=True)['status'],'removed')
        self.assertEqual([c.args[1][0] for c in call.call_args_list if c.args[0]=='schtasks.exe'],
                         ['/Create','/Run','/Delete'])
