"""Explicit generated-data native Tk interaction smoke; no production data."""
import argparse
import json
from pathlib import Path
import tempfile
import time
from desktop_view import build_window
from workspace_admin import initialize, set_preferences, DB_NAME


def wait(root, condition, errors):
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        root.update()
        if errors:
            raise RuntimeError('Tk callback failed')
        if condition():
            return
        time.sleep(0.02)
    raise RuntimeError('Tk refresh timeout')


def smoke(*, confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit synthetic confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-tk-smoke-') as tmp:
        directory=Path(tmp).resolve()
        initialize(directory)
        db=directory/DB_NAME
        before=db.read_bytes()
        root,table,refresh,notice=build_window(directory)
        from tkinter import ttk,font
        initial_theme=ttk.Style(root).theme_use()
        initial_font=font.nametofont('TkDefaultFont',root=root).cget('size')
        errors=[]
        root.report_callback_exception=lambda *args: errors.append(True)
        def rows():
            return [tuple(str(v) for v in table.item(i,'values')) for i in table.get_children()]
        def ready():
            return notice.get()=='读取完成（仅状态）' and not refresh.instate(['disabled'])
        try:
            wait(root,ready,errors)
            if ('界面偏好','system','system / 100%') not in rows() or not root.winfo_ismapped():
                raise RuntimeError('initial view mismatch')
            if db.read_bytes()!=before:
                raise RuntimeError('unexpected initial mutation')
            nav=root._einstein_nav
            for page,expected in (
                ('tasks','任务历史'),('components','组件'),('ai','本地模型'),
                ('ecosystem','统一协议 V0.1'),('backup','备份与恢复'),('settings','界面偏好')):
                nav[page].invoke()
                root.update()
                if expected not in [r[0] for r in rows()] or not nav[page].instate(['disabled']):
                    raise RuntimeError('navigation mismatch')
            nav['overview'].invoke()
            if ('界面偏好','system','system / 100%') not in rows() or db.read_bytes()!=before:
                raise RuntimeError('navigation mutation or return mismatch')
            if set_preferences(directory,0,theme='dark',scale=125)['status']!='recorded':
                raise RuntimeError('fixture change failed')
            before=db.read_bytes()
            refresh.invoke()
            if not refresh.instate(['disabled']):
                raise RuntimeError('refresh not guarded')
            wait(root,ready,errors)
            if ('界面偏好','dark','system / 125%') not in rows():
                raise RuntimeError('refresh did not display actual state')
            if db.read_bytes()!=before:
                raise RuntimeError('unexpected refresh mutation')
            if ttk.Style(root).theme_use()!='einstein-dark':
                raise RuntimeError('theme not applied')
            size=font.nametofont('TkDefaultFont',root=root).cget('size')
            expected=max(1,round(abs(initial_font)*1.25))*(1 if initial_font>0 else -1)
            if size!=expected:
                raise RuntimeError('font scale not applied')
            if set_preferences(directory,1,theme='system',scale=100)['status']!='recorded':
                raise RuntimeError('fixture reset failed')
            refresh.invoke()
            wait(root,ready,errors)
            if ttk.Style(root).theme_use()!=initial_theme or font.nametofont('TkDefaultFont',root=root).cget('size')!=initial_font:
                raise RuntimeError('appearance not reversible')
            if set_preferences(directory,2,language='en')['status']!='recorded':
                raise RuntimeError('language edit failed')
            refresh.invoke()
            wait(root,lambda:notice.get()=='Loaded (status only)' and not refresh.instate(['disabled']),errors)
            if ('Preferences','system','en / 100%') not in rows() or table.heading('item','text')!='Item' or refresh.cget('text')!='Refresh':
                raise RuntimeError('English view not applied')
            nav['ai'].invoke()
            if ('Local models','Not probed','This view does not invoke inference') not in rows() or nav['overview'].cget('text')!='Overview':
                raise RuntimeError('localized navigation mismatch')
            nav['overview'].invoke()
            from preferences_dialog import build_dialog
            dialog,_,_,_,save,_,_=build_dialog(root,directory,ui_language='en')
            wait(root,lambda:not save.instate(['disabled']),errors)
            if save.cget('text')!='Save' or dialog.title()!='Einstein | Preferences':
                raise RuntimeError('English dialog not applied')
            dialog.destroy()
            if set_preferences(directory,3,language='zh-CN')['status']!='recorded':
                raise RuntimeError('language reset failed')
            refresh.invoke()
            wait(root,ready,errors)
            if table.heading('item','text')!='项目':
                raise RuntimeError('Chinese view not restored')
            system=root.tk.call('tk','windowingsystem')
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-tk-window-smoke',
            'windowing_system':system,'initial_read':True,'refresh':True,'closed':True,'appearance_applied':True,'appearance_reversible':True,'language_switch':True,'module_navigation':True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(confirmed=a.confirm_synthetic_smoke),sort_keys=True))


if __name__=='__main__':
    main()
