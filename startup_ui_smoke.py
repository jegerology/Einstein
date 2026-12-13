"""Native startup preferences smoke with generated state only."""
import argparse
import json
from pathlib import Path
import tempfile
from desktop_smoke import wait
from desktop_view import build_window
from startup_dialog import build_dialog
from startup_control import inspect_startup
from workspace_admin import initialize,set_preferences,DB_NAME


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit synthetic confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-startup-ui-') as tmp:
        rootdir=Path(tmp).resolve()
        initialize(rootdir)
        before=(rootdir/DB_NAME).read_bytes()
        root,table,refresh,notice=build_window(rootdir)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            root._einstein_nav['settings'].invoke()
            root.update()
            root._einstein_startup.invoke()
            root.update()
            from tkinter import Toplevel
            dialogs=[w for w in root.winfo_children() if isinstance(w,Toplevel)]
            if len(dialogs)!=1 or dialogs[0].title()!='启动管理':
                raise RuntimeError('startup dialog missing')
            dialogs[0].destroy()
            win,a,b,save,reload,message=build_dialog(root,rootdir)
            wait(root,lambda:not save.instate(['disabled']),errors)
            if a.get() or b.get() or (rootdir/DB_NAME).read_bytes()!=before:
                raise RuntimeError('default/read mutation')
            a.set(True);b.set(True);save.invoke()
            wait(root,lambda:'偏好已保存' in message.get(),errors)
            plan=inspect_startup(rootdir)
            if not plan['autostart_preference'] or not plan['background_preference'] or plan['os_registration'] or plan['start_background']:
                raise RuntimeError('incorrect startup flags')
            reload.invoke()
            wait(root,lambda:not save.instate(['disabled']),errors)
            set_preferences(rootdir,1,theme='dark')
            a.set(False);save.invoke()
            wait(root,lambda:'其他操作' in message.get(),errors)
            if not inspect_startup(rootdir)['autostart_preference']:
                raise RuntimeError('stale overwrite')
            win.destroy()
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-startup-preferences','explicit_save':True,
            'stale_rejected':True,'os_registration':False,'background_started':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
