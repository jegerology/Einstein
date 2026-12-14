"""Actual native copy of a closed generated workspace."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
import workspace_admin as admin
import personal_tasks as tasks
import workspace_copy_dialog


def smoke(confirmed=False):
    if confirmed is not True:raise ValueError('explicit generated smoke required')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        owner=root/'open';owner.mkdir();admin.initialize(owner)
        source=root/'closed';source.mkdir();admin.initialize(source)
        dest=root/'copy';dest.mkdir()
        tasks.initialize(source,confirmed=True)
        a=tasks.create(source,title='generated task',confirmed=True)['task']
        before=(source/admin.DB_NAME).read_bytes()
        desktop,_,_,notice=build_window(owner)
        errors=[];desktop.report_callback_exception=lambda *args:errors.append(True)
        captured=[];original=workspace_copy_dialog.build_dialog
        def capture(*args,**kw):
            r=original(*args,**kw);captured.append(r);return r
        try:
            wait(desktop,lambda:notice.get()=='读取完成（仅状态）',errors)
            desktop._einstein_nav['backup'].invoke()
            with patch('workspace_copy_dialog.build_dialog',side_effect=capture):
                desktop._einstein_workspace_copy.invoke()
            win,ui=captured[0]
            with patch('tkinter.filedialog.askdirectory',return_value=str(owner)):
                ui['source'].invoke()
            with patch('tkinter.filedialog.askdirectory',return_value=str(dest)):
                ui['destination'].invoke()
            if not ui['run'].instate(['disabled']):raise RuntimeError('open workspace accepted')
            with patch('tkinter.filedialog.askdirectory',return_value=str(source)):
                ui['source'].invoke()
            with patch('tkinter.messagebox.askyesno',return_value=False):
                ui['run'].invoke()
            if list(dest.iterdir()):raise RuntimeError('cancel mutated target')
            with patch('tkinter.messagebox.askyesno',return_value=True):
                ui['run'].invoke()
            wait(desktop,lambda:not win._einstein_busy() and bool(ui['digest'].get()),errors)
            if tasks.history(dest,a['task_id'])!=tasks.history(source,a['task_id']):
                raise RuntimeError('history mismatch')
            if (source/admin.DB_NAME).read_bytes()!=before:raise RuntimeError('source modified')
            win.destroy()
        finally:desktop.destroy()
    return {'status':'passed','scope':'generated-native-workspace-copy','cancel_preserved':True,'open_source_rejected':True,'history_preserved':True,'activated':False}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-synthetic-smoke',required=True,action='store_true')
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
