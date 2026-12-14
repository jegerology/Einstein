"""Generated-data native filename search smoke."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
from workspace_admin import initialize,DB_NAME
import local_search_dialog


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        workspace=base/'workspace';workspace.mkdir()
        folder=base/'files';folder.mkdir()
        (folder/'实验记录.txt').write_text('generated',encoding='utf-8')
        (base/'实验-excluded.txt').write_bytes(b'fixture')
        initialize(workspace)
        before=(workspace/DB_NAME).read_bytes()
        root,_,_,notice=build_window(workspace)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        captured=[]
        original=local_search_dialog.build_dialog
        def capture(*args,**kwargs):
            result=original(*args,**kwargs)
            captured.append(result)
            return result
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            with patch('local_search_dialog.build_dialog',side_effect=capture):
                root._einstein_search.invoke()
            win,ui=captured[0]
            with patch('tkinter.filedialog.askdirectory',return_value=''):
                ui['choose'].invoke()
            if not ui['run'].instate(['disabled']):
                raise RuntimeError('cancel enabled search')
            with patch('tkinter.filedialog.askdirectory',return_value=str(folder)):
                ui['choose'].invoke()
            ui['query'].set('实验')
            ui['run'].invoke()
            wait(root,lambda:not win._einstein_busy(),errors)
            keys=ui['table'].get_children()
            if len(keys)!=1 or ui['table'].item(keys[0],'values')[0]!='实验记录.txt':
                raise RuntimeError('scope or filename search failed')
            if (workspace/DB_NAME).read_bytes()!=before:
                raise RuntimeError('search mutated workspace')
            win.destroy()
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-local-search','scope_preserved':True,'workspace_preserved':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
