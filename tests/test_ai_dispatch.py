from contextlib import closing
import http.server
import json
import sqlite3
import tempfile
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
import ai_queue
from ai_dispatch import dispatch_one,request_digest


class DispatchTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.db=sqlite3.connect(Path(t.name)/'queue.sqlite')
        self.addCleanup(self.db.close)
        ai_queue.initialize(self.db)
        self.request={'app':'wj','workspace':'fixture','model':'fixture:latest',
                      'digest':'a'*64,'prompt':'generated test'}
        self.scope=tuple(self.request[k] for k in ('app','workspace','model','digest'))
        self.grants=frozenset([self.scope])
        self.calls=[]
        self.status=200
        parent=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self,status,obj):
                b=json.dumps(obj).encode()
                self.send_response(status)
                self.send_header('Content-Length',str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            def do_GET(self):
                parent.calls.append(self.path)
                self.reply(200,{'models':[{'name':'fixture:latest','digest':'a'*64}]})
            def do_POST(self):
                parent.calls.append(self.path)
                self.rfile.read(int(self.headers['Content-Length']))
                self.reply(parent.status,{'model':'fixture:latest','done':True,'response':'fixture reply'})
            def log_message(self,*args): pass
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.port=server.server_port
        self.add('j1')

    def add(self,job):
        self.assertEqual(ai_queue.enqueue(self.db,job,self.scope,request_digest(self.request),
                         grants=self.grants,confirmed=True),'queued')

    def run_job(self,job='j1',claim='c1',req=None,**kw):
        return dispatch_one(self.db,job,claim,self.request if req is None else req,
                            **(dict(grants=self.grants,enabled=True,confirmed=True,port=self.port)|kw))

    def state(self,job='j1'):
        return self.db.execute('SELECT state FROM ai_jobs WHERE id=?',(job,)).fetchone()[0]

    def test_real_loopback_and_durable_result(self):
        self.assertEqual(self.run_job(),{'status':'completed','text':'fixture reply'})
        self.assertEqual(self.state(),'succeeded')
        self.assertEqual(self.calls,['/api/tags','/api/generate'])
        self.assertEqual(self.run_job()['status'],'claim-reused')
        self.assertEqual(len(self.calls),2)

    def test_digest_mismatch_never_claims(self):
        self.assertEqual(self.run_job(req=self.request|{'prompt':'different'})['status'],'request-mismatch')
        self.assertEqual(self.state(),'queued')
        self.assertEqual(self.calls,[])

    def test_fifo_mismatch_does_not_consume_head(self):
        self.add('j2')
        self.assertEqual(self.run_job(job='j2')['status'],'request-mismatch')
        self.assertEqual(self.state(),'queued')
        self.assertEqual(self.state('j2'),'queued')

    def test_post_failure_blocks_queue(self):
        self.add('j2')
        self.status=503
        self.assertEqual(self.run_job()['status'],'outcome-unknown')
        self.assertEqual(self.state(),'unknown')
        self.assertEqual(self.run_job(job='j2',claim='c2')['status'],'busy-or-unresolved')
        self.assertEqual(len(self.calls),2)

    def test_disabled_and_revoked(self):
        self.assertEqual(self.run_job(enabled=False)['status'],'disabled')
        self.assertEqual(self.run_job(confirmed=False)['status'],'confirmation-required')
        self.assertEqual(self.run_job(grants=frozenset())['status'],'authorization-required')
        self.assertEqual(self.state(),'queued')
        self.assertEqual(self.calls,[])

    def test_persistence_failure_does_not_return_reply(self):
        with patch('ai_dispatch.ai_queue.finish',side_effect=sqlite3.OperationalError('fixture')):
            self.assertEqual(self.run_job(),{'status':'outcome-unknown','text':None})
        self.assertEqual(self.state(),'running')
        self.assertEqual(ai_queue.recover_after_exclusive_restart(self.db,confirmed=True),1)
        self.assertEqual(self.state(),'unknown')

    def test_provider_exception_conservative(self):
        with patch('ai_dispatch.local_ai.infer',side_effect=RuntimeError('fixture')):
            self.assertEqual(self.run_job()['status'],'outcome-unknown')
        self.assertEqual(self.state(),'unknown')

    def test_digest_order_independent(self):
        self.assertEqual(request_digest(self.request),request_digest(dict(reversed(list(self.request.items())))))
