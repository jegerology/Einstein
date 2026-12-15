"""Native selected knowledge excerpt send against a generated loopback provider."""
import argparse
import http.server
import json
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from desktop_smoke import wait
from desktop_view import build_window
import workspace_admin
import text_index
import knowledge_ai_dialog


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    posts=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self,obj):
            data=json.dumps(obj).encode()
            self.send_response(200)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            self.answer({'models':[{'name':'fixture:latest','digest':'a'*64}]})
        def do_POST(self):
            posts.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.answer({'model':'fixture:latest','done':True,'response':'generated evidence reply'})
        def log_message(self,*args):
            pass
    server=http.server.HTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            workspace=base/'workspace';workspace.mkdir()
            source=base/'source';source.mkdir()
            store=base/'index';store.mkdir()
            workspace_admin.initialize(workspace)
            text_index.initialize(store,confirmed=True)
            (source/'a.txt').write_text('催化 mechanism',encoding='utf-8')
            (source/'b.txt').write_text('催化 unselected private fixture',encoding='utf-8')
            text_index.rebuild(store,source,('a.txt','b.txt'),0,confirmed=True)
            root,_,_,notice=build_window(workspace,model_port=server.server_port)
            errors=[]
            root.report_callback_exception=lambda *args:errors.append(True)
            captured=[]
            original=knowledge_ai_dialog.build_dialog
            def capture(*args,**kw):
                result=original(*args,**kw);captured.append(result);return result
            try:
                wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
                root._einstein_nav['ai'].invoke()
                with patch('knowledge_ai_dialog.build_dialog',side_effect=capture):
                    root._einstein_knowledge_ai.invoke()
                win,ui=captured[0]
                with patch('tkinter.filedialog.askdirectory',return_value=str(store)):
                    ui['choose'].invoke()
                ui['keyword'].set('催化');ui['run'].invoke()
                wait(root,lambda:not win._einstein_busy() and len(ui['table'].get_children())==2,errors)
                ui['table'].selection_set(ui['table'].get_children()[0])
                ui['probe'].invoke()
                wait(root,lambda:not win._einstein_busy() and ui['model'].get()=='fixture:latest',errors)
                ui['question'].insert('1.0','Explain the mechanism')
                ui['prepare'].invoke()
                wait(root,lambda:not win._einstein_busy() and not ui['send'].instate(['disabled']),errors)
                payload=ui['payload'].get('1.0','end-1c')
                if 'unselected private fixture' in payload or json.loads(payload)['excerpts'][0]['relative_path']!='a.txt':
                    raise RuntimeError('selection scope violated')
                with patch('tkinter.messagebox.askyesno',return_value=False):
                    ui['send'].invoke()
                if posts:
                    raise RuntimeError('cancel transmitted')
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and ui['answer'].get('1.0','end-1c')=='generated evidence reply',errors)
                if len(posts)!=1 or posts[0]['prompt']!=payload:
                    raise RuntimeError('unexpected dispatch')
                ui['prepare'].invoke()
                wait(root,lambda:not win._einstein_busy() and not ui['send'].instate(['disabled']),errors)
                text_index.rebuild(store,source,('a.txt','b.txt'),1,confirmed=True)
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and 'context-changed' in ui['message'].get(),errors)
                if len(posts)!=1:
                    raise RuntimeError('stale context transmitted')
                win.destroy()
            finally:
                root.destroy()
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)
    return {'status':'passed','scope':'generated-native-knowledge-ai','actual_loopback':True,
            'explicit_selection':True,'cancel_preserved':True,'exact_payload':True,
            'stale_context_held':True,'real_model_inference':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
