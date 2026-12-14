"""Real loopback HTTP fixture and native diagnostic AI dialog."""
import argparse
import http.server
import json
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from contextlib import closing
from desktop_smoke import wait
from desktop_view import build_window
import workspace_admin
import ai_dialog


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    calls=[]
    digest='a'*64
    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self,status,obj):
            data=json.dumps(obj).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            calls.append(('GET',self.path))
            self.answer(200,{'models':[{'name':'fixture:latest','digest':digest}]})
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append(('POST',self.path,body))
            if body['prompt']=='synthetic failure':
                self.answer(503,{})
            else:
                self.answer(200,{'model':'fixture:latest','done':True,'response':'合成回复'})
        def log_message(self,*args):
            pass
    server=http.server.HTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp).resolve()
            workspace_admin.initialize(directory)
            root,_,_,notice=build_window(directory,model_port=server.server_port)
            errors=[]
            root.report_callback_exception=lambda *args:errors.append(True)
            captured=[]
            original=ai_dialog.build_dialog
            def capture(*a,**kw):
                result=original(*a,**kw)
                captured.append(result)
                return result
            try:
                wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
                root._einstein_nav['ai'].invoke()
                with patch('ai_dialog.build_dialog',side_effect=capture):
                    root._einstein_ai_dialog.invoke()
                win,ui=captured[0]
                if not ui['send'].instate(['disabled']) or calls:
                    raise RuntimeError('implicit inference')
                ui['probe'].invoke()
                wait(root,lambda:not win._einstein_busy() and ui['choice'].get()=='fixture:latest',errors)
                ui['prompt'].insert('1.0','synthetic question')
                with patch('tkinter.messagebox.askyesno',return_value=False):
                    ui['send'].invoke()
                if len(calls)!=1:
                    raise RuntimeError('cancel sent request')
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and ui['message'].get()=='回复完成',errors)
                    if ui['answer'].get('1.0','end-1c')!='合成回复':
                        raise RuntimeError('response missing')
                    ui['prompt'].delete('1.0','end')
                    ui['prompt'].insert('1.0','synthetic failure')
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and 'outcome-unknown' in ui['message'].get(),errors)
                if not ui['send'].instate(['disabled']):
                    raise RuntimeError('uncertain request did not hold')
                with closing(workspace_admin._connect(directory)) as db:
                    if db.execute('SELECT state FROM ai_jobs ORDER BY seq').fetchall()!=[('succeeded',),('unknown',)]:
                        raise RuntimeError('durable queue state mismatch')
                if len([r for r in calls if r[0]=='POST'])!=2:
                    raise RuntimeError('unexpected retry')
                win.destroy()
            finally:
                root.destroy()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    return {'status':'passed','scope':'generated-native-local-ai-dialog','explicit_send':True,
            'actual_loopback':True,'uncertain_held':True,'durable_metadata':True,
            'real_model_inference':False,'cloud_fallback':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
