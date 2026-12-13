import http.server
import json
import threading
import unittest
from unittest.mock import patch
from model_inventory import inventory,_parse


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.payload={'models':[{'name':'fixture:latest','digest':'sha256:'+'a'*64}]}
        parent=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parent.calls.append(self.path)
                data=json.dumps(parent.payload).encode()
                self.send_response(200)
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def log_message(self,*args): pass
        server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.port=server.server_port

    def test_no_implicit_probe(self):
        self.assertEqual(inventory(port=self.port)['status'],'not-requested')
        self.assertEqual(self.calls,[])

    def test_actual_loopback_digest_report(self):
        result=inventory(port=self.port,confirmed=True)
        self.assertEqual(result,{'status':'reported','models':[{'name':'fixture:latest','digest':'a'*64}],'inference_allowed':False})
        self.assertEqual(self.calls,['/api/tags'])

    def test_duplicate_and_bad_digest(self):
        self.payload['models']*=2
        self.assertEqual(inventory(port=self.port,confirmed=True)['status'],'invalid-response')
        self.payload={'models':[{'name':'fixture','digest':'wrong'}]}
        self.assertEqual(inventory(port=self.port,confirmed=True)['status'],'invalid-response')

    def test_frozen_refuses_recursion(self):
        with patch('model_inventory.sys.frozen',True,create=True),patch('model_inventory.subprocess.run') as run:
            self.assertEqual(inventory(confirmed=True)['status'],'worker-unavailable')
            run.assert_not_called()

    def test_report_sorted_and_empty(self):
        self.assertEqual(_parse({'models':[]}),[])
        rows=_parse({'models':[{'name':'b','digest':'b'*64},{'name':'a','digest':'a'*64}]})
        self.assertEqual([r['name'] for r in rows],['a','b'])
