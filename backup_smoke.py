"""Native generated-data snapshot export smoke; file picker is stubbed."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
from backup_dialog import build_dialog
from workspace_admin import initialize,DB_NAME


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit synthetic confirmation required')
    with tempfile.TemporaryDirectory(prefix='einstein-backup-ui-') as tmp:
        base=Path(tmp).resolve()
        source=base/'workspace'
        target=base/'snapshots'
        source.mkdir()
        target.mkdir()
        initialize(source)
        db=source/DB_NAME
        before=db.read_bytes()
        dest=target/'snapshot.sqlite'
        root,table,refresh,notice=build_window(source)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            root._einstein_nav['backup'].invoke()
            root.update()
            if not root._einstein_backup.winfo_ismapped():
                raise RuntimeError('backup entry unavailable')
            root._einstein_backup.invoke()
            root.update()
            from tkinter import Toplevel
            dialogs=[w for w in root.winfo_children() if isinstance(w,Toplevel)]
            if len(dialogs)!=1 or dialogs[0].title()!='导出本地快照':
                raise RuntimeError('backup dialog not opened')
            dialogs[0].destroy()
            win,start,message,digest=build_dialog(root,source)
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(dest)),patch('tkinter.messagebox.askyesno',return_value=False):
                start.invoke()
                if dest.exists():
                    raise RuntimeError('cancel was not respected')
            with patch('tkinter.filedialog.asksaveasfilename',return_value=str(dest)),patch('tkinter.messagebox.askyesno',return_value=True):
                start.invoke()
                wait(root,lambda:bool(digest.get()),errors)
            if digest.get()!=hashlib.sha256(dest.read_bytes()).hexdigest() or db.read_bytes()!=before:
                raise RuntimeError('snapshot verification failed')
            win.destroy()
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-snapshot-export',
            'cancel_preserved':True,'verified_sha256':True,'source_preserved':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
