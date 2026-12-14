"""Actual generated-data task/calendar UI smoke, no user data."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
from workspace_admin import initialize
import personal_task_dialog as dialog
import personal_tasks as tasks


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    with tempfile.TemporaryDirectory() as tmp:
        directory=Path(tmp).resolve()
        initialize(directory)
        root,_,_,notice=build_window(directory)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        captured=[]
        original=dialog.build_dialog
        def capture(*a,**kw):
            result=original(*a,**kw)
            captured.append(result)
            return result
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            root._einstein_nav['tasks'].invoke()
            with patch('personal_task_dialog.build_dialog',side_effect=capture):
                root._einstein_personal_tasks.invoke()
            win,ui=captured[0]
            wait(root,lambda:not win._einstein_busy() and not ui['setup'].instate(['disabled']),errors)
            if tasks.listing(directory)['status']!='not-initialized':
                raise RuntimeError('implicit initialization')
            with patch('tkinter.messagebox.askyesno',return_value=True):
                ui['setup'].invoke()
            wait(root,lambda:not win._einstein_busy() and not ui['save'].instate(['disabled']),errors)
            ui['title'].set('生成实验任务')
            ui['notes'].set('原始备注')
            ui['due'].set('2026-12-15')
            ui['save'].invoke()
            wait(root,lambda:not win._einstein_busy() and len(ui['table'].get_children())==1,errors)
            key=ui['table'].get_children()[0]
            ui['table'].selection_set(key)
            wait(root,lambda:ui['title'].get()=='生成实验任务' and not ui['history_button'].instate(['disabled']),errors)
            ui['state'].set('done');ui['notes'].set('已完成')
            ui['save'].invoke()
            wait(root,lambda:not win._einstein_busy() and tasks.listing(directory,state='done')['tasks'],errors)
            ui['table'].selection_set(key)
            wait(root,lambda:ui['state'].get()=='done' and not ui['history_button'].instate(['disabled']),errors)
            ui['history_button'].invoke()
            wait(root,lambda:not win._einstein_busy() and len(ui['history'].get_children())==2,errors)
            ui['state'].set('archived');ui['save'].invoke()
            wait(root,lambda:not win._einstein_busy() and tasks.listing(directory,state='archived')['tasks'],errors)
            ui['day'].set('2026-12-16');ui['reload'].invoke()
            wait(root,lambda:not win._einstein_busy() and not ui['table'].get_children(),errors)
            ui['day'].set('2026-12-15');ui['reload'].invoke()
            wait(root,lambda:not win._einstein_busy() and len(ui['table'].get_children())==1,errors)
            if tasks.history(directory,key)['revisions'][-1]['notes']!='原始备注':
                raise RuntimeError('history lost')
            win.destroy()
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-personal-task-ui','create_complete_archive':True,'date_filter':True,'history_preserved':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
