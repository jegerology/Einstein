"""Generated native ecosystem declaration viewer; no peer communication."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
from workspace_admin import initialize,DB_NAME
import ecosystem_discovery_dialog as dialog


def smoke(confirmed=False):
    if confirmed is not True:raise ValueError('explicit generated smoke required')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        workspace=base/'workspace';workspace.mkdir();initialize(workspace)
        registry=base/'registry';registry.mkdir()
        doc=registry/'wj.json'
        doc.write_text(json.dumps(dict(schema=1,offer=dict(app_id='wj',protocols=[1],
            capabilities=['workspace.report','github.write']),service_id='wj-test',instance_id='test-instance',
            identity_fingerprint='a'*64,port=12345)),encoding='utf-8')
        before=(workspace/DB_NAME).read_bytes()
        root,_,_,notice=build_window(workspace)
        errors=[];root.report_callback_exception=lambda *args:errors.append(True)
        captured=[];original=dialog.build_dialog
        def capture(*args,**kwargs):
            r=original(*args,**kwargs);captured.append(r);return r
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            root._einstein_nav['ecosystem'].invoke()
            with patch('ecosystem_discovery_dialog.build_dialog',side_effect=capture):
                root._einstein_ecosystem_discovery.invoke()
            win,ui=captured[0]
            with patch('tkinter.filedialog.askdirectory',return_value=''):
                ui['choose'].invoke()
            if not ui['run'].instate(['disabled']):raise RuntimeError('cancel enabled discovery')
            with patch('tkinter.filedialog.askdirectory',return_value=str(registry)):
                ui['choose'].invoke()
            ui['run'].invoke()
            wait(root,lambda:not win._einstein_busy() and len(ui['table'].get_children())==3,errors)
            if ui['table'].item('wj','values')[2]!='workspace.report' or ui['table'].item('enzymech','values')[2]!='':
                raise RuntimeError('capability projection failed')
            if (workspace/DB_NAME).read_bytes()!=before:raise RuntimeError('workspace modified')
            win.destroy()
        finally:root.destroy()
    return {'status':'passed','scope':'generated-native-ecosystem-discovery','declared_only':True,
            'missing_visible':True,'workspace_preserved':True,'connected':False}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--confirm-synthetic-smoke',required=True,action='store_true')
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
