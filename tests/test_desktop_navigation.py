import unittest
from desktop_view import view_rows,PAGES


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.report={'foundation':{'core':'available'},'workspace':{
            'settings':{'status':'available','values':{'theme':'dark','language':'en','scale':125}},
            'tasks':{'status':'available','recent':[{'job':'backup-check','state':'failed','slot':100}]}},
            'components':{'state':'partial','components':[{'id':'alpha','status':'artifact-missing'}]}}

    def test_tasks_and_components_are_separate(self):
        self.assertEqual(view_rows(self.report,'en','tasks'),[
            ('Task history','Available',''),('Task / backup-check','Failed','Record slot 100')])
        self.assertEqual(view_rows(self.report,'en','components'),[
            ('Components','Partial failure',''),('Component / alpha','Missing artifact','')])

    def test_settings_does_not_include_unrelated_data(self):
        self.assertEqual(view_rows(self.report,'en','settings'),[
            ('Settings','Available',''),('Preferences','dark','en / 125%')])

    def test_held_services_are_not_reported_connected(self):
        self.assertIn(('Local models','Not probed','This view does not invoke inference'),
                      view_rows(self.report,'en','ai'))
        self.assertIn(('App connection','Not connected','This view does not connect apps'),
                      view_rows(self.report,'en','ecosystem'))
        self.assertIn(('NAS','Not probed','Actual NAS acceptance pending'),
                      view_rows(self.report,'en','backup'))

    def test_unknown_page_refused(self):
        with self.assertRaises(ValueError):
            view_rows(self.report,'en','unknown')
        self.assertEqual(len(PAGES),7)
