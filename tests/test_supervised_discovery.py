import http.server
import subprocess
import threading
import time
import unittest
from unittest.mock import patch
from model_discovery import supervised_discover


class SupervisedDiscovery(unittest.TestCase):
    def setUp(self):
        self.slow = False
        self.requested = threading.Event()
        self.stop = threading.Event()
        parent = self
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                parent.requested.set()
                body = b'{"models":[{"name":"fixture:latest"}]}'
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    if parent.slow:
                        for value in body:
                            if parent.stop.wait(0.15): return
                            self.wfile.write(bytes([value])); self.wfile.flush()
                    else:
                        self.wfile.write(body)
                except OSError:
                    pass
            def log_message(self, *args): pass
        self.server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval':0.01}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.stop.set)
        self.port = self.server.server_port

    def test_real_worker(self):
        result = supervised_discover(enabled=True, port=self.port)
        self.assertEqual(result, {'status':'reported','models':['fixture:latest'],'inference_allowed':False})
        self.assertTrue(self.requested.is_set())

    def test_slow_drip_total_deadline(self):
        self.slow = True
        start = time.monotonic()
        result = supervised_discover(enabled=True, port=self.port, timeout=1)
        self.assertTrue(self.requested.is_set())
        self.assertEqual(result['status'], 'timed-out')
        self.assertLess(time.monotonic()-start, 3)
        self.assertFalse(result['inference_allowed'])

    def test_disabled_never_spawns(self):
        with patch('subprocess.run') as run:
            self.assertEqual(supervised_discover(port=self.port)['status'], 'disabled')
            run.assert_not_called()

    def test_bad_worker_result(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, b'{"status":"reported","models":[],"inference_allowed":true}')):
            self.assertEqual(supervised_discover(enabled=True, port=self.port)['status'], 'invalid-response')
        for timeout in (True, 0, float('nan'), float('inf'), 11):
            with self.assertRaises(ValueError): supervised_discover(timeout=timeout)
