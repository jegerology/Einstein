"""Generated native text-index UI smoke, explicit selected text only."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile
from unittest.mock import patch

from desktop_smoke import wait
from desktop_view import build_window
from workspace_admin import initialize,DB_NAME
import text_index_dialog
import text_index
import xlsx_fixture


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp).resolve()
        workspace=base/'workspace';workspace.mkdir()
        source=base/'source';source.mkdir()
        store=base/'index';store.mkdir()
        initialize(workspace)
        before=(workspace/DB_NAME).read_bytes()
        doc=source/'实验.docx'
        with zipfile.ZipFile(doc,'w') as z:
            z.writestr('[Content_Types].xml','<Types/>')
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>催化 mechanism</w:t></w:r></w:p></w:body></w:document>')
        original_bytes=doc.read_bytes()
        sheet=source/'实验.xlsx';xlsx_fixture.write(sheet)
        sheet_bytes=sheet.read_bytes()
        (source/'unselected.txt').write_text('催化 unrelated',encoding='utf-8')
        root,_,_,notice=build_window(workspace)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(True)
        captured=[]
        original=text_index_dialog.build_dialog
        def capture(*args,**kwargs):
            r=original(*args,**kwargs)
            captured.append(r)
            return r
        try:
            wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            with patch('text_index_dialog.build_dialog',side_effect=capture):
                root._einstein_text_index.invoke()
            win,ui=captured[0]
            with patch('tkinter.filedialog.askdirectory',return_value=str(store)):
                ui['choose_index'].invoke()
            wait(root,lambda:not win._einstein_busy() and not ui['setup'].instate(['disabled']),errors)
            if list(store.iterdir()):
                raise RuntimeError('implicit initialization')
            with patch('tkinter.messagebox.askyesno',return_value=True):
                ui['setup'].invoke()
            wait(root,lambda:not win._einstein_busy() and not ui['run'].instate(['disabled']),errors)
            with patch('tkinter.filedialog.askdirectory',return_value=str(source)):
                ui['choose_source'].invoke()
            with patch('tkinter.filedialog.askopenfilenames',return_value=(str(doc),str(sheet))):
                ui['choose_files'].invoke()
            with patch('tkinter.messagebox.askyesno',return_value=False):
                ui['rebuild'].invoke()
            if text_index.inspect(store)['revision']!=0:
                raise RuntimeError('cancel mutated index')
            with patch('tkinter.messagebox.askyesno',return_value=True):
                ui['rebuild'].invoke()
            wait(root,lambda:not win._einstein_busy() and text_index.inspect(store)['revision']==1,errors)
            ui['query'].set('催化')
            ui['run'].invoke()
            wait(root,lambda:not win._einstein_busy(),errors)
            keys=ui['table'].get_children()
            if {ui['table'].item(key,'values')[0] for key in keys}!={'实验.docx','实验.xlsx'}:
                raise RuntimeError('selected text result mismatch')
            if doc.read_bytes()!=original_bytes or sheet.read_bytes()!=sheet_bytes or (workspace/DB_NAME).read_bytes()!=before:
                raise RuntimeError('source or workspace mutated')
            win.destroy()
        finally:
            root.destroy()
    return {'status':'passed','scope':'generated-native-text-index-ui','explicit_files':True,
            'cancel_preserved':True,'source_preserved':True,'workspace_preserved':True,
            'unicode_search':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
