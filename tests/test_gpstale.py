# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""stale_copy_closed (engine/app.py): a copy left running in the background with another version, or with its files
gone, is asked to quit so the new one starts; the same version in good shape, or a Save Garage, is left alone."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)


def copy(version, page=200, garage_pro=True):
    """A stand-in for a running copy: answers /api/state, /api/gp/update and /, and stops on POST /api/quit."""
    class H(BaseHTTPRequestHandler):
        quits = []

        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == '/api/state':
                return self._send(200, {'titles': {}})
            if self.path == '/api/gp/update' and garage_pro:
                return self._send(200, {'current': version})
            if self.path == '/':
                return self._send(page, b'<html></html>' if page == 200 else b'{"error": "not_found"}',
                                  'text/html' if page == 200 else 'application/json')
            return self._send(404, {'error': 'not_found'})

        def do_POST(self):
            if self.path == '/api/quit':
                H.quits.append(1)
                self._send(200, {'ok': True})
                threading.Thread(target=srv.shutdown, daemon=True).start()
                return
            self._send(404, {})

    srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, H


class Stale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app

    def run_on(self, srv):
        app = self.app
        with patch.object(app, 'PORT', srv.server_address[1]), patch.object(app.gpversion, 'VERSION', '1.0.29'):
            try:
                return app.stale_copy_closed(wait=5)
            finally:
                srv.server_close()

    def test_other_version_is_closed(self):
        srv, H = copy('1.0.27')
        self.assertTrue(self.run_on(srv))
        self.assertEqual(H.quits, [1])

    def test_files_gone_is_closed(self):
        srv, H = copy('1.0.29', page=404)
        self.assertTrue(self.run_on(srv))
        self.assertEqual(H.quits, [1])

    def test_same_version_is_kept(self):
        srv, H = copy('1.0.29')
        self.assertFalse(self.run_on(srv))
        self.assertEqual(H.quits, [])
        srv.shutdown()

    def test_save_garage_is_kept(self):
        srv, H = copy(None, garage_pro=False)
        self.assertFalse(self.run_on(srv))
        self.assertEqual(H.quits, [])
        srv.shutdown()

    def test_wired_in_main(self):
        from appsource import app_source
        self.assertIn('if already_running() and not stale_copy_closed():', app_source())


if __name__ == '__main__':
    unittest.main()
