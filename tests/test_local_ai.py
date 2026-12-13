import http.server
import json
import threading
import unittest
from unittest.mock import patch
from local_ai import infer


class LocalAI(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.digest='a'*64
        self.tag_digest=self.digest
        self.reply={'model':'fixture:latest','done':True,'response':'合成回复'}
        self.post_status=200
        self.req={'app':'wj','workspace':'fixture','model':'fixture:latest','digest':self.digest,'prompt':'synthetic'}
        self.grants=frozenset([('wj','fixture','fixture:latest',self.digest)])
        parent=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self,status,obj):
                body=json.dumps(obj).encode()
                self.send_response(status)
                self.send_header('Content-Length',str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def do_GET(self):
                parent.calls.append((self.path,None))
                self.answer(200,{'models':[{'name':'fixture:latest','digest':parent.tag_digest}]})
            def do_POST(self):
                parent.calls.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.answer(parent.post_status,parent.reply)
            def log_message(self,*args): pass
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        t=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        t.start()
        self.addCleanup(server.server_close)
        self.addCleanup(t.join)
        self.addCleanup(server.shutdown)
        self.port=server.server_port

    def call(self,req=None,**kw):
        return infer(self.req if req is None else req,
                     **(dict(grants=self.grants,enabled=True,confirmed=True,port=self.port)|kw))

    def test_actual_loopback_text(self):
        result=self.call()
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['text'],'合成回复')
        self.assertEqual([p for p,_ in self.calls],['/api/tags','/api/generate'])
        self.assertEqual(self.calls[1][1],{'model':'fixture:latest','prompt':'synthetic','stream':False,'options':{'num_predict':256}})

    def test_disabled_confirmation_and_cross_workspace(self):
        self.assertEqual(self.call(enabled=False)['status'],'disabled')
        self.assertEqual(self.call(confirmed=False)['status'],'confirmation-required')
        self.assertEqual(self.call(self.req|{'workspace':'other'})['status'],'authorization-required')
        self.assertEqual(self.call(self.req|{'app':'zotero'})['status'],'authorization-required')
        self.assertEqual(self.calls,[])

    def test_digest_mismatch_never_posts(self):
        self.tag_digest='b'*64
        self.assertEqual(self.call()['status'],'model-mismatch')
        self.assertEqual(self.calls,[('/api/tags',None)])

    def test_post_failure_unknown_no_retry(self):
        self.post_status=503
        result=self.call()
        self.assertEqual(result['status'],'outcome-unknown')
        self.assertFalse(result['automatic_retry'])
        self.assertFalse(result['cloud_fallback'])
        self.assertEqual(len(self.calls),2)

    def test_invalid_reply_unknown(self):
        self.reply['model']='wrong'
        self.assertEqual(self.call()['status'],'outcome-unknown')
        self.assertEqual(len(self.calls),2)

    def test_strict_request_and_no_tools(self):
        for req in (self.req|{'tools':[]},self.req|{'prompt':'x'*8193},self.req|{'prompt':'\ud800'}):
            self.assertEqual(self.call(req)['status'],'rejected')
        self.assertEqual(self.calls,[])

    def test_worker_timeout_unknown(self):
        import subprocess
        with patch('local_ai.subprocess.run',side_effect=subprocess.TimeoutExpired('fixture',1)):
            self.assertEqual(self.call()['status'],'outcome-unknown')
        self.assertEqual(self.calls,[])

    def test_revocation_by_grant_removal(self):
        self.assertEqual(self.call(grants=frozenset())['status'],'authorization-required')
        self.assertEqual(self.calls,[])
