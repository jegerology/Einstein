"""Actual two-turn loopback fixture with explicit native conversation preview."""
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
import conversation_dialog
import conversation_history


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('explicit generated smoke required')
    posts=[]
    digest='a'*64
    class Handler(http.server.BaseHTTPRequestHandler):
        def answer(self,obj):
            data=json.dumps(obj).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            self.answer({'models':[{'name':'fixture:latest','digest':digest}]})
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            posts.append(body)
            self.answer({'model':'fixture:latest','done':True,'response':'generated reply '+str(len(posts))})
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
            original=conversation_dialog.build_dialog
            def capture(*args,**kwargs):
                result=original(*args,**kwargs)
                captured.append(result)
                return result
            try:
                wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
                root._einstein_nav['ai'].invoke()
                with patch('conversation_dialog.build_dialog',side_effect=capture):
                    root._einstein_conversation.invoke()
                win,ui=captured[0]
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['setup'].invoke()
                wait(root,lambda:not win._einstein_busy() and not ui['create'].instate(['disabled']),errors)
                ui['title'].set('generated conversation')
                ui['create'].invoke()
                wait(root,lambda:not win._einstein_busy() and len(ui['session_box']['values'])==1,errors)
                ui['session_box'].current(0)
                ui['session_box'].event_generate('<<ComboboxSelected>>')
                wait(root,lambda:not win._einstein_busy() and not ui['archive'].instate(['disabled']),errors)
                ui['probe'].invoke()
                wait(root,lambda:not win._einstein_busy() and ui['model'].get()=='fixture:latest',errors)
                ui['question'].insert('1.0','first question')
                ui['prepare'].invoke()
                wait(root,lambda:not win._einstein_busy() and not ui['send'].instate(['disabled']),errors)
                if ui['payload'].get('1.0','end-1c')!='first question':
                    raise RuntimeError('first preview mismatch')
                with patch('tkinter.messagebox.askyesno',return_value=False):
                    ui['send'].invoke()
                if posts:
                    raise RuntimeError('cancel transmitted')
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and ui['message'].get()=='回复完成，已保存本地历史',errors)
                    ui['question'].delete('1.0','end')
                    ui['question'].insert('1.0','second question')
                    ui['include'].set(True)
                    ui['prepare'].invoke()
                    wait(root,lambda:not win._einstein_busy() and not ui['send'].instate(['disabled']),errors)
                    reviewed=ui['payload'].get('1.0','end-1c')
                    content=json.loads(reviewed)
                    if content!={'prior_turns':[{'user':'first question','assistant':'generated reply 1'}],'current_question':'second question'}:
                        raise RuntimeError('history preview mismatch')
                    ui['send'].invoke()
                    wait(root,lambda:not win._einstein_busy() and ui['message'].get()=='回复完成，已保存本地历史',errors)
                if len(posts)!=2 or posts[1]['prompt']!=reviewed:
                    raise RuntimeError('reviewed payload not transmitted exactly')
                session=conversation_history.listing(directory)['sessions'][0]
                turns=conversation_history.history(directory,session['id'])['turns']
                if [r['question'] for r in turns]!=['second question','first question']:
                    raise RuntimeError('stored conversation mismatch')
                with patch('tkinter.messagebox.askyesno',return_value=True):
                    ui['archive'].invoke()
                    wait(root,lambda:not win._einstein_busy() and ui['archive']['text']=='恢复',errors)
                if len(conversation_history.history(directory,session['id'])['turns'])!=2:
                    raise RuntimeError('archive lost history')
                win.destroy()
            finally:
                root.destroy()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    return {'status':'passed','scope':'generated-native-saved-conversation',
            'actual_loopback':True,'two_turns':True,'exact_preview':True,'retention':True,
            'archive_preserved':True,'real_model_inference':False}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    print(json.dumps(smoke(p.parse_args().confirm_synthetic_smoke),sort_keys=True))
