from pathlib import Path
import tempfile
import unittest
from workspace_launcher import prepare
from workspace_admin import DB_NAME,initialize


class WorkspaceLauncherTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name).resolve()

    def test_empty_needs_explicit_confirmation(self):
        self.assertEqual(prepare(self.root),'confirmation-required')
        self.assertEqual(list(self.root.iterdir()),[])
        self.assertEqual(prepare(self.root,initialize_confirmed=True),'ready')
        self.assertTrue((self.root/DB_NAME).is_file())

    def test_open_existing_without_mutation(self):
        initialize(self.root)
        before=(self.root/DB_NAME).read_bytes()
        self.assertEqual(prepare(self.root),'ready')
        self.assertEqual(prepare(self.root,initialize_confirmed=True),'ready')
        self.assertEqual((self.root/DB_NAME).read_bytes(),before)

    def test_foreign_files_preserved(self):
        p=self.root/'other.txt'
        p.write_bytes(b'fixture')
        self.assertEqual(prepare(self.root,initialize_confirmed=True),'rejected')
        self.assertEqual(list(self.root.iterdir()),[p])
        self.assertEqual(p.read_bytes(),b'fixture')

    def test_invalid_directory_rejected(self):
        self.assertEqual(prepare(self.root/'absent'),'rejected')
        self.assertEqual(prepare(Path('.')),'rejected')
        with self.assertRaises(ValueError):
            prepare(self.root,initialize_confirmed=1)
