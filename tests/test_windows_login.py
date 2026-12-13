import unittest
from unittest.mock import Mock
from windows_login import reconcile,classify


class LoginRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.value=None
        self.expected='generated reviewed command'
        self.read=Mock(side_effect=lambda:self.value)
        self.write=Mock(side_effect=lambda v:setattr(self,'value',v))
        self.remove=Mock(side_effect=lambda:setattr(self,'value',None))

    def change(self,enabled,confirmed=True):
        return reconcile(self.read,self.write,self.remove,self.expected,enabled=enabled,confirmed=confirmed)

    def test_requires_confirmation(self):
        self.assertEqual(self.change(True,False)['status'],'confirmation-required')
        self.read.assert_not_called()
        self.write.assert_not_called()

    def test_register_idempotent_remove(self):
        self.assertEqual(self.change(True)['status'],'registered')
        self.assertEqual(self.change(True)['status'],'unchanged')
        self.assertEqual(self.change(False)['status'],'removed')
        self.assertEqual(self.change(False)['status'],'unchanged')
        self.write.assert_called_once_with(self.expected)
        self.remove.assert_called_once()

    def test_preserve_foreign_value(self):
        self.value='other program'
        self.assertEqual(self.change(True)['status'],'conflict')
        self.assertEqual(self.change(False)['status'],'conflict')
        self.write.assert_not_called()
        self.remove.assert_not_called()

    def test_uncertain_write_not_retried(self):
        self.write=Mock()
        self.assertEqual(self.change(True)['status'],'outcome-unconfirmed')
        self.write.assert_called_once()
