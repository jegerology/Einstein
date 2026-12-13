from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch
from workspace_admin import initialize, DB_NAME
from desktop_view import read_view, load_into, view_rows


class DesktopTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'工作区'
        self.root.mkdir()

    def test_missing_workspace_no_creation(self):
        rows=read_view(self.root)
        self.assertIn(('设置','不可用',''),rows)
        self.assertIn(('组件','未请求',''),rows)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_initialized_state_readonly(self):
        initialize(self.root)
        db=self.root/DB_NAME
        before=db.read_bytes()
        rows=read_view(self.root)
        self.assertIn(('设置','可用',''),rows)
        self.assertIn(('界面偏好','system','system / 100%'),rows)
        self.assertEqual(db.read_bytes(),before)

    def test_invalid_registry_does_not_hide_settings(self):
        initialize(self.root)
        registry=self.root/'review.json'
        registry.write_bytes(b'{"alpha":{},"alpha":{}}')
        rows=read_view(self.root,registry)
        self.assertIn(('设置','可用',''),rows)
        self.assertIn(('组件','清单无效',''),rows)

    def test_missing_registry_explicit_failure(self):
        initialize(self.root)
        rows=read_view(self.root,self.root/'missing.json')
        self.assertIn(('组件','清单无效',''),rows)

    def test_worker_reports_safe_failure(self):
        out=queue.Queue(maxsize=1)
        with patch('desktop_view.read_view',side_effect=OSError('private path')):
            load_into(out,self.root,None)
        self.assertEqual(out.get_nowait(),('error',[]))

    def test_view_does_not_claim_health(self):
        report={'foundation':{'core':'available'},'workspace':{
            'settings':{'status':'unavailable'},'tasks':{'status':'unavailable'}},
            'components':{'state':'available','components':[{'id':'alpha','status':'bytes-verified-not-health'}]}}
        self.assertIn(('组件 / alpha','文件已校验，运行健康未验证',''),view_rows(report))
