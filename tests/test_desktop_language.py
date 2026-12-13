import unittest
from desktop_language import tr,effective_language
from desktop_view import view_rows


class DesktopLanguageTests(unittest.TestCase):
    def test_default_and_explicit(self):
        self.assertEqual(effective_language('system'),'zh-CN')
        self.assertEqual(tr('刷新','en'),'Refresh')
        self.assertEqual(tr('刷新','zh-CN'),'刷新')

    def test_unknown_text_preserved(self):
        self.assertEqual(tr('fixture-id','en'),'fixture-id')

    def test_status_rows_in_both_languages(self):
        report={'foundation':{'core':'available'},'workspace':{
          'settings':{'status':'available','values':{'theme':'dark','language':'en','scale':125}},
          'tasks':{'status':'available','recent':[{'job':'backup-check','state':'failed','slot':100}]}},
          'components':{'state':'partial','components':[{'id':'alpha','status':'artifact-missing'}]}}
        rows=view_rows(report,'en')
        self.assertIn(('Preferences','dark','en / 125%'),rows)
        self.assertIn(('Task / backup-check','Failed','Record slot 100'),rows)
        self.assertIn(('Component / alpha','Missing artifact',''),rows)
        self.assertIn(('组件 / alpha','文件缺失',''),view_rows(report))
