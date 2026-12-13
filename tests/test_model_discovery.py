import http.server
import threading
import unittest
from unittest.mock import patch
from model_discovery import discover


class Discovery(unittest.TestCase):
    def setUp(self):
        self.requests=[]
        self.body=b'{"models":[{"name":"fixture:latest"},{"name":"fixture:latest"}]}'
        self.status=200
        parent=self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parent.requests.append(self.path)
                self.send_response(parent.status)
                if parent.status==302: self.send_header('Location','http://127.0.0.1:1/other')
                self.send_header('Content-Length',str(len(parent.body)))
                self.end_headers(); self.wfile.write(parent.body)
            def log_message(self,*args): pass
        self.server=http.server.HTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close);self.addCleanup(thread.join);self.addCleanup(self.server.shutdown)
        self.port=self.server.server_port

    def test_disabled_no_socket(self):
        with patch('model_discovery.http.client.HTTPConnection') as connect:
            self.assertEqual(discover(port=self.port)['status'],'disabled'); connect.assert_not_called()

    def test_actual_loopback(self):
        self.assertEqual(discover(enabled=True,port=self.port),{'status':'reported','models':['fixture:latest'],'inference_allowed':False})
        self.assertEqual(self.requests,['/api/tags'])

    def test_no_redirect(self):
        self.status=302
        self.assertEqual(discover(enabled=True,port=self.port)['status'],'unavailable')
        self.assertEqual(self.requests,['/api/tags'])

    def test_invalid_responses(self):
        for body in (b'{"models":[],"models":[]}',b'{"models":[{"name":"bad name"}]}',b'\xff',b' '*65537):
            self.body=body
            self.assertEqual(discover(enabled=True,port=self.port)['status'],'invalid-response')

    def test_connection_failure(self):
        with patch('model_discovery.http.client.HTTPConnection.request',side_effect=OSError):
            self.assertEqual(discover(enabled=True,port=self.port)['status'],'unavailable')

    def test_invalid_settings(self):
        for p in (True,0,65536,'11434'):
            with self.assertRaises(ValueError):discover(port=p)
