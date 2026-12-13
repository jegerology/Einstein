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
            system=root.tk.call('tk','windowingsystem')
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-tk-window-smoke',
            'windowing_system':system,'initial_read':True,'refresh':True,'closed':True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(confirmed=a.confirm_synthetic_smoke),sort_keys=True))


if __name__=='__main__':
    main()
