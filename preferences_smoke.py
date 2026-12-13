"""Actual generated-data Tk preference edit and stale revision acceptance."""
import argparse
import json
from pathlib import Path
import tempfile
from desktop_smoke import wait
from preferences_dialog import build_dialog,read_preferences
from workspace_admin import initialize,set_preferences,DB_NAME


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('confirmation required')
    import tkinter as tk
    with tempfile.TemporaryDirectory(prefix='einstein-prefs-smoke-') as tmp:
        directory=Path(tmp).resolve()
        initialize(directory)
        original=(directory/DB_NAME).read_bytes()
        root=tk.Tk()
        errors=[]
        root.report_callback_exception=lambda *args: errors.append(True)
        callbacks=[]
        try:
            dialog,theme,lang,scale,save,reload,message=build_dialog(root,directory,on_saved=lambda:callbacks.append(True))
            wait(root,lambda:not save.instate(['disabled']),errors)
            if (directory/DB_NAME).read_bytes()!=original:
                raise RuntimeError('read mutation')
            theme.set('dark');lang.set('en');scale.set('125')
            save.invoke()
            wait(root,lambda:'保存成功' in message.get(),errors)
            prefs=read_preferences(directory)
            if prefs['revision']!=1 or prefs['values']['theme']!='dark' or prefs['values']['scale']!=125 or prefs['values']['language']!='en' or len(callbacks)!=1:
                raise RuntimeError('save mismatch')
            reload.invoke()
            wait(root,lambda:not save.instate(['disabled']),errors)
            set_preferences(directory,1,theme='light')
            theme.set('dark');scale.set('150');save.invoke()
            wait(root,lambda:'其他操作' in message.get(),errors)
            if read_preferences(directory)['values']['theme']!='light' or len(callbacks)!=1:
                raise RuntimeError('stale overwrote settings')
            dialog.destroy()
            system=root.tk.call('tk','windowingsystem')
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-preferences-edit',
            'windowing_system':system,'explicit_save':True,'stale_rejected':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',required=True,action='store_true')
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
