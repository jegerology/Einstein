from pathlib import Path
import tempfile
import unittest
from workspace_admin import initialize,DB_NAME,set_preferences
from preferences_dialog import read_preferences,save_preferences


class PreferenceEditorTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def test_missing_does_not_initialize(self):
        self.assertEqual(read_preferences(self.root),{'status':'unavailable'})
        self.assertEqual(save_preferences(self.root,0,'dark','en',125,confirmed=True)['status'],'read-before-retry')
        self.assertEqual(list(self.root.iterdir()),[])

    def test_explicit_edit_and_preserve_other_values(self):
        initialize(self.root)
        before=read_preferences(self.root)
        self.assertEqual(save_preferences(self.root,0,'dark','en',125)['status'],'confirmation-required')
        self.assertEqual(read_preferences(self.root),before)
        self.assertEqual(save_preferences(self.root,0,'dark','en',125,confirmed=True)['status'],'recorded')
        after=read_preferences(self.root)
        self.assertEqual(after['revision'],1)
        self.assertEqual(after['values'],before['values']|{'theme':'dark','language':'en','scale':125})

    def test_stale_and_bad_scale_no_overwrite(self):
        initialize(self.root)
        set_preferences(self.root,0,theme='light')
        for scale in (True,74,201,'100'):
            self.assertEqual(save_preferences(self.root,1,'dark','en',scale,confirmed=True)['status'],'rejected')
        self.assertEqual(save_preferences(self.root,0,'dark','en',125,confirmed=True)['status'],'stale')
        self.assertEqual(read_preferences(self.root)['values']['theme'],'light')

    def test_unchanged_does_not_increment_revision(self):
        initialize(self.root)
        self.assertEqual(save_preferences(self.root,0,'system','system',100,confirmed=True)['status'],'unchanged')
        self.assertEqual(read_preferences(self.root)['revision'],0)
