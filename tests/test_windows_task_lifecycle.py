"""Fault injection at the OS boundary. The policy database and worker are real."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import maintenance_worker
import runtime_policy as policy
import windows_task_diagnostic as task
import windows_task_diagnostic_drill as lifecycle


class TaskLifecycleTests(unittest.TestCase):
    def setUp(self):
        scratch=tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.exe=Path(scratch.name).resolve()/'EinsteinDiagnostic.exe'
        self.exe.write_bytes(b'fixture')
        self.events=[]
        self.registered=None
        self.fault=None
        self.store=None
        self.configure=policy.configure_background

    def consent(self,store,revision,*,enabled,confirmed):
        self.store=store
        result=self.configure(store,revision,enabled=enabled,confirmed=confirmed)
        self.events.append('grant' if policy.background_status(store)['background_authorized'] else 'revoke')
        return result

    def query(self,name):
        if self.fault=='lookup':
            raise RuntimeError('lookup failed')
        if self.fault=='exists':
            return task.NativeExport(b'pre-existing',0)
        if self.registered and self.fault=='verification':
            self.fault=None
            raise RuntimeError('verification failed')
        if self.registered and self.fault=='elevated':
            return task.NativeExport(self.registered.xml,1)
        return self.registered

    def scheduler(self,name,args):
        action=args[0]
        self.events.append(action)
        if action=='/Create':
            if self.fault=='create':
                return SimpleNamespace(returncode=1)
            self.registered=task.NativeExport(Path(args[2]).read_bytes(),0)
        elif action=='/Run':
            if self.fault=='trigger':
                return SimpleNamespace(returncode=1)
            result=maintenance_worker.run(self.store,confirmed=True,background=True)
            self.assertEqual(result['status'],'completed')
            self.assertEqual(result['maintenance']['status'],'offline-unavailable')
        elif action=='/Delete':
            self.assertFalse(policy.background_status(self.store)['background_authorized'])
            self.registered=None
        else:
            self.fail('unexpected native operation')
        return SimpleNamespace(returncode=0)

    def exercise(self):
        with (patch.object(task,'current_sid',return_value='S-1-5-21-123-456-789-1001'),
              patch.object(task,'query',self.query),
              patch.object(task,'_task',self.scheduler),
              patch.object(policy,'configure_background',self.consent),
              redirect_stdout(StringIO())):
            return lifecycle.drill(self.exe,confirmed=True)

    def test_definition_error_revokes_without_native_changes(self):
        with patch.object(task,'task_xml',side_effect=ValueError('definition failed')):
            with self.assertRaisesRegex(ValueError,'definition failed'):
                self.exercise()
        self.assertEqual(self.events,['grant','revoke'])

    def test_no_cleanup_without_successful_create(self):
        for fault in ('lookup','exists','create'):
            self.fault=fault
            self.events.clear()
            with self.subTest(fault=fault),patch.object(task,'remove') as remove:
                with self.assertRaises(RuntimeError):
                    self.exercise()
                remove.assert_not_called()
                expected=['grant','/Create','revoke'] if fault=='create' else ['grant','revoke']
                self.assertEqual(self.events,expected)

    def test_lost_verification_revokes_then_rechecks_before_cleanup(self):
        self.fault='verification'
        with self.assertRaisesRegex(RuntimeError,'registration not confirmed'):
            self.exercise()
        self.assertEqual(self.events,['grant','/Create','revoke','/Delete'])

    def test_changed_run_level_prevents_both_actions(self):
        self.fault='elevated'
        with self.assertRaisesRegex(RuntimeError,'cleanup unconfirmed'):
            self.exercise()
        self.assertEqual(self.events,['grant','/Create','revoke'])
        self.assertIsNotNone(self.registered)

    def test_trigger_failure_still_revokes_before_cleanup(self):
        self.fault='trigger'
        with self.assertRaisesRegex(RuntimeError,'trigger failed'):
            self.exercise()
        self.assertEqual(self.events,['grant','/Create','/Run','revoke','/Delete'])

    def test_success_has_one_worker_and_one_revocation(self):
        result=self.exercise()
        self.assertTrue(result['cleanup_confirmed'])
        self.assertEqual(self.events,['grant','/Create','/Run','revoke','/Delete'])
        self.assertIsNone(self.registered)
