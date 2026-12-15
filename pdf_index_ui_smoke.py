"""Native PDF UI diagnostic: mocked boundaries for source trial, real for frozen CI."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from desktop_view import build_window
import text_index
import text_index_dialog
import workspace_admin
import pdf_parser_store as store
import pdf_parser_drill as package


def until(root,condition,errors,seconds=8):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        root.update()
        if errors:raise RuntimeError('Tk callback failed')
        if condition():return
        time.sleep(.025)
    raise RuntimeError('PDF UI operation timed out')


def smoke(confirmed=False,*,real=False):
    if confirmed is not True or type(real) is not bool:
        raise ValueError('explicit generated diagnostic required')
    with tempfile.TemporaryDirectory(prefix='einstein-pdf-ui-') as tmp:
        base=Path(tmp).resolve()
        workspace=base/'workspace';workspace.mkdir()
        source=base/'source';source.mkdir()
        index=base/'index';index.mkdir()
        parser=base/'parser';parser.mkdir()
        workspace_admin.initialize(workspace)
        before=(workspace/workspace_admin.DB_NAME).read_bytes()
        doc=source/'generated.pdf'
        data=package.fixture().replace(b'Einstein generated PDF text',b'Einstein selectedx PDF text')
        doc.write_bytes(data)
        note=source/'note.txt';note.write_text('selectedx notes',encoding='utf-8')
        bad=source/'broken.pdf';bad.write_bytes(b'bad')
        original_ensure,original_extract=store.ensure,store.extract_selected
        activated=False
        def ensure(directory,*,online=False,confirmed=False):
            nonlocal activated
            if directory!=parser or confirmed is not True:
                raise RuntimeError('unexpected parser scope')
            if real:
                return original_ensure(directory,online=online,confirmed=confirmed)
            if activated:
                return {'status':'healthy','downloaded':False}
            if online:
                activated=True
                return {'status':'activated','downloaded':True}
            return {'status':'offline-unavailable','downloaded':False}
        def extract(directory,path,*,confirmed=False):
            if directory!=parser or confirmed is not True or path not in (doc,bad):
                raise RuntimeError('unexpected source scope')
            if real:
                return original_extract(directory,path,confirmed=confirmed)
            if path==bad:raise ValueError('fixture rejected')
            return {'status':'extracted','size_bytes':len(data),'source_sha256':hashlib.sha256(data).hexdigest(),
                    'pages':[{'page':1,'text':'Einstein selectedx PDF text'}]}
        root,_,_,notice=build_window(workspace)
        errors=[];root.report_callback_exception=lambda *args:errors.append(True)
        captured=[];original=text_index_dialog.build_dialog
        def capture(*args,**kwargs):
            r=original(*args,**kwargs);captured.append(r);return r
        try:
            until(root,lambda:notice.get()=='读取完成（仅状态）',errors)
            with patch('text_index_dialog.build_dialog',side_effect=capture):
                root._einstein_text_index.invoke()
            win,ui=captured[0]
            with patch('pdf_parser_store.ensure',side_effect=ensure) as ensured,patch('pdf_parser_store.extract_selected',side_effect=extract) as extracted:
                def choose(key,path):
                    with patch('tkinter.filedialog.askdirectory',return_value=str(path)):
                        ui[key].invoke()
                def idle(seconds=8):
                    until(root,lambda:not win._einstein_busy(),errors,seconds)
                choose('choose_index',index);idle()
                with patch('tkinter.messagebox.askyesno',return_value=True):ui['setup'].invoke()
                idle()
                choose('choose_source',source)
                choose('choose_parser',parser)
                ensured.assert_not_called()
                with patch('tkinter.filedialog.askopenfilenames',return_value=(str(doc),)):
                    ui['choose_files'].invoke()
                if not ui['rebuild'].instate(['disabled']):
                    raise RuntimeError('PDF selection enabled before environment check')
                ui['check_parser'].invoke();idle(30)
                if '未部署' not in ui['parser_status'].get():
                    raise RuntimeError('offline missing state not shown')
                with patch('tkinter.messagebox.askyesno',return_value=False):ui['deploy_parser'].invoke()
                if ensured.call_count!=1:
                    raise RuntimeError('cancel invoked deployment')
                with patch('tkinter.messagebox.askyesno',return_value=True):ui['deploy_parser'].invoke()
                idle(360 if real else 8)
                if '已部署' not in ui['parser_status'].get():
                    raise RuntimeError('deployment state not shown')
                ui['check_parser'].invoke();idle(60)
                if '可离线使用' not in ui['parser_status'].get():
                    raise RuntimeError('offline reuse state not shown')
                with patch('tkinter.filedialog.askopenfilenames',return_value=(str(doc),str(note))):
                    ui['choose_files'].invoke()
                if ui['rebuild'].instate(['disabled']):
                    raise RuntimeError('verified PDF selection unavailable')
                with patch('tkinter.messagebox.askyesno',return_value=False):ui['rebuild'].invoke()
                extracted.assert_not_called()
                with patch('tkinter.messagebox.askyesno',return_value=True):ui['rebuild'].invoke()
                idle(150 if real else 8)
                if text_index.inspect(index)['revision']!=1:
                    raise RuntimeError('PDF index not committed')
                ui['query'].set('selectedx');ui['run'].invoke();idle()
                paths={ui['table'].item(key,'values')[0] for key in ui['table'].get_children()}
                if paths!={'generated.pdf','note.txt'}:
                    raise RuntimeError('mixed search mismatch')
                if doc.read_bytes()!=data or (workspace/workspace_admin.DB_NAME).read_bytes()!=before:
                    raise RuntimeError('source or workspace modified')
                with patch('tkinter.filedialog.askopenfilenames',return_value=(str(bad),)):
                    ui['choose_files'].invoke()
                with patch('tkinter.messagebox.askyesno',return_value=True):ui['rebuild'].invoke()
                idle(150 if real else 8)
                if text_index.inspect(index)['revision']!=1 or len(text_index.search(index,'selectedx')['matches'])!=2:
                    raise RuntimeError('bad PDF lost prior index')
                if ensured.call_count!=3 or extracted.call_count!=2:
                    raise RuntimeError('unexpected setup or extraction')
                win.destroy()
        finally:root.destroy()
    return {'status':'passed','scope':'generated-native-pdf-index-ui',
            'actual_parser':real,'mocked_parser_boundary':not real,'explicit_setup':True,
            'offline_check':True,'mixed_index':True,'cancel_preserved':True,
            'source_preserved':True,'invalid_preserved':True}


def real_smoke(confirmed=False):
    return smoke(confirmed,real=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',required=True,action='store_true')
    p.add_argument('--actual-parser',action='store_true')
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke,real=a.actual_parser),sort_keys=True))
