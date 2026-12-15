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
