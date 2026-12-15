"""Actual Tk model inventory acceptance with generated loopback provider only."""
import argparse
import http.server
import json
from pathlib import Path
import tempfile
import threading
from desktop_view import build_window
from desktop_smoke import wait
from workspace_admin import initialize,DB_NAME


def smoke(confirmed=False):
    if confirmed is not True:
        raise ValueError('synthetic confirmation required')
    calls=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append(self.path)
            data=json.dumps({'models':[{'name':'fixture:latest','digest':'a'*64}]}).encode()
            self.send_response(200)
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def log_message(self,*args): pass
    server=http.server.HTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory(prefix='einstein-model-ui-') as tmp:
            directory=Path(tmp).resolve()
            initialize(directory)
            db=directory/DB_NAME
            before=db.read_bytes()
            root,table,refresh,notice=build_window(directory,model_port=server.server_port)
            errors=[]
            root.report_callback_exception=lambda *args: errors.append(True)
            try:
                wait(root,lambda:notice.get()=='读取完成（仅状态）',errors)
                nav=root._einstein_nav
                nav['ai'].invoke()
                if calls:
                    raise RuntimeError('implicit model detection')
                probe=root._einstein_probe
                probe.invoke()
                if not probe.instate(['disabled']):
                    raise RuntimeError('overlapping probes not guarded')
                nav['tasks'].invoke()
                wait(root,lambda:not probe.instate(['disabled']),errors)
                nav['ai'].invoke()
                rows=[tuple(str(v) for v in table.item(i,'values')) for i in table.get_children()]
                if ('fixture:latest','摘要已报告','a'*64) not in rows or calls!=['/api/tags']:
                    raise RuntimeError('model inventory mismatch')
                if db.read_bytes()!=before:
                    raise RuntimeError('unexpected persistence')
            finally:
                root.destroy()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    return {'status':'passed','scope':'generated-native-model-inventory',
            'explicit_only':True,'navigation_during_probe':True,'digest_displayed':True}


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--confirm-synthetic-smoke',action='store_true',required=True)
    a=p.parse_args()
    print(json.dumps(smoke(a.confirm_synthetic_smoke),sort_keys=True))
