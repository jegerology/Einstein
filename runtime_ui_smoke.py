"""Native generated-data runtime diagnostic UI and busy-close smoke.

Selection/confirmation stubbed; offline maintenance uses real store code.
No download during this smoke (separate installed-runtime drill does that).
"""
import argparse
import json
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch

from desktop_smoke import wait
from desktop_view import build_window
from workspace_admin import initialize,DB_NAME
from installed_runtime import DB
import runtime_dialog


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-runtime-ui-') as tmp:
        base=Path(tmp).resolve()
        workspace=base/'workspace';workspace.mkdir()
        store=base/'runtime';store.mkdir()
        initialize(workspace)
        before=(workspace/DB_NAME).read_bytes()
        root,table,refresh,notice=build_window(workspace)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        captured=[]
        original=runtime_dialog.build_dialog
        def capture(*args,**kw):
            result=original(*args,**kw)
            captured.append(result)
            return result
        entered=threading.Event()
        release=threading.Event()
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            root._einstein_nav['components'].invoke()
            root.update()
            if not root._einstein_runtime.winfo_ismapped():
                raise RuntimeError('runtime entry missing')
            with patch('runtime_dialog.build_dialog',side_effect=capture):
                root._einstein_runtime.invoke()
            root.update()
            if len(captured)!=1:
                raise RuntimeError('runtime dialog missing')
            win,choose,check,offline,online,message=captured[0]
            if win.title()!='运行环境诊断' or not check.instate(['disabled']):
                raise RuntimeError('unexpected runtime controls')
            with patch('tkinter.filedialog.askdirectory',return_value=''):
                choose.invoke()
            if not check.instate(['disabled']) or list(store.iterdir()):
                raise RuntimeError('cancel changed state')
            with patch('tkinter.filedialog.askdirectory',return_value=str(store)):
                choose.invoke()
            with patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected download')):
                with patch('tkinter.messagebox.askyesno',return_value=False):
                    online.invoke()
                    if list(store.iterdir()):
                        raise RuntimeError('cancel initialized runtime store')
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    check.invoke()
                    wait(root,lambda:message.get()=='测试目录尚未初始化',errors)
                    if list(store.iterdir()):
                        raise RuntimeError('inspection created runtime store')
                    offline.invoke()
                    wait(root,lambda:message.get()=='离线缓存不可用',errors)
                    if not (store/DB).is_file():
                        raise RuntimeError('offline initialization not connected')
                    # Hold a real inspection in the worker and exercise close
                    # protection without relying on timing of the disk read.
                    original_operate=runtime_dialog.operate
                    def blocked(*args,**kw):
                        entered.set()
                        if not release.wait(6):
                            raise RuntimeError('test synchronization failed')
                        return original_operate(*args,**kw)
                    with patch('runtime_dialog.operate',side_effect=blocked):
                        check.invoke()
                        wait(root,entered.is_set,errors)
                        if not offline.instate(['disabled']) or root._einstein_request_close() is not False:
                            raise RuntimeError('busy root was not protected')
                        win.tk.call(win.protocol('WM_DELETE_WINDOW'))
                        if not win.winfo_exists():
                            raise RuntimeError('busy dialog was closed')
                        root._einstein_nav['tasks'].invoke()
                        root.update()
                        release.set()
                        wait(root,lambda:message.get()=='尚未部署',errors)
            import runtime_policy
            setup,save,run,mode,hours,session_text=win._einstein_policy
            with patch('tkinter.messagebox.askyesno',return_value=True):
                setup.invoke()
                wait(root,lambda:message.get()=='维护策略已读取',errors)
                if mode.get()!='manual':
                    raise RuntimeError('policy default mismatch')
                mode.set('offline')
                hours.set('1')
                save.invoke()
                wait(root,lambda:message.get()=='维护策略已保存',errors)
            read_background,enable_background,disable_background,background_text=win._einstein_background
            read_background.invoke()
            wait(root,lambda:'后台授权关闭' in background_text.get() and not win._einstein_busy(),errors)
            with patch('tkinter.messagebox.askyesno',return_value=False):
                enable_background.invoke()
            if runtime_policy.background_status(store)['background_authorized']:
                raise RuntimeError('cancel enabled background permission')
            with patch('tkinter.messagebox.askyesno',return_value=True):
                enable_background.invoke()
                wait(root,lambda:'后台离线授权已开启' in background_text.get() and not win._einstein_busy(),errors)
                if not runtime_policy.background_status(store)['background_authorized']:
                    raise RuntimeError('background permission not persisted')
                disable_background.invoke()
                wait(root,lambda:'后台授权关闭' in background_text.get() and not win._einstein_busy(),errors)
            if runtime_policy.background_status(store)['background_authorized']:
                raise RuntimeError('revocation not persisted')
            policy=runtime_policy.read(store)
            if policy['mode']!='offline' or policy['interval']!=3600:
                raise RuntimeError('policy not persisted')
            # Advance the clock rather than wait an hour. Actual offline backend
            # and durable claims run; no confirmation is allowed on session ticks.
            with patch('runtime_dialog.time.time',return_value=policy['last_attempt']+3600),patch('runtime_cache.obtain',side_effect=RuntimeError('unexpected download')),patch('tkinter.messagebox.askyesno',side_effect=RuntimeError('unexpected repeated consent')):
                run.invoke()
                wait(root,lambda:message.get()=='离线缓存不可用',errors)
                if not offline.instate(['disabled']) or not choose.instate(['disabled']):
                    raise RuntimeError('manual controls active during session')
                win._einstein_tick()
                wait(root,lambda:message.get()=='尚未到维护时间',errors)
                run.invoke()
                if session_text.get()!='本窗口自动维护已停止':
                    raise RuntimeError('session stop failed')
                win._einstein_tick()
                if win._einstein_busy():
                    raise RuntimeError('stopped session scheduled a task')
            if (workspace/DB_NAME).read_bytes()!=before:
                raise RuntimeError('workspace changed')
            win.destroy()
            if root._einstein_request_close() is not True:
                raise RuntimeError('idle close failed')
        finally:
            release.set()
            try: root.destroy()
            except Exception: pass
    return {'status':'passed','scope':'generated-native-runtime-diagnostic-ui',
            'offline_backend':True,'cancel_preserved':True,'busy_close_protected':True,
            'navigation_during_maintenance':True,'workspace_preserved':True,
            'network_download_tested_here':False,'persistent_policy':True,
            'session_tick':True,'manual_auto_interlock':True,'session_stop':True,
            'background_consent_ui':True,'background_revocation_ui':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
