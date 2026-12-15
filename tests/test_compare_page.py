# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Compare saves page (ui/compare.html) in a real browser, against a stand-in engine that serves ui/ and answers
/api/state and /api/compare with engine/savecompare.py's result for two synthetic saves. Skipped without Playwright."""
import json
import threading
import unittest
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import synth  # noqa: F401
import savedit
import savecompare
from test_platforms import money_jsav
from test_savecompare import cash_edit

UI = Path(__file__).resolve().parents[1] / 'ui'
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css'}


def saves():
    a = money_jsav(cash=500, bank=15000)
    b, _ = savedit.apply(a, {'money': [cash_edit(a, 12345)]})
    return {'memory1.dat': ('Before', a), 'memory2.dat': ('After', b)}


class Stub(BaseHTTPRequestHandler):
    SAVES = {}

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == '/api/state':
            return self.send(200, {'slots': [{'file': f, 'title': t} for f, (t, _) in self.SAVES.items()]
                                   + [{'file': 'memory3.dat', 'title': 'Not yet', 'decrypt': True}]})
        if url.path == '/api/compare':
            q = parse_qs(url.query)
            a, b = self.SAVES[q['a'][0]], self.SAVES[q['b'][0]]
            out = savecompare.compare(a[1], b[1])
            return self.send(200, dict(out, a={'file': q['a'][0], 'title': a[0]}, b={'file': q['b'][0], 'title': b[0]}))
        f = (UI / url.path.lstrip('/')).resolve()
        if UI.resolve() not in f.parents or not f.is_file():
            return self.send(404, {'error': 'not_found'})
        return self.send(200, f.read_bytes(), TYPES.get(f.suffix, 'application/octet-stream'))


def _playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(_playwright(), 'Playwright for Python is not installed')
class ComparePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        Stub.SAVES = saves()
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = 'http://127.0.0.1:%d/compare.html' % cls.srv.server_address[1]
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()

    def setUp(self):
        self.page = self.browser.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.goto(self.url)
        self.page.wait_for_function("document.getElementById('a').options.length > 0")

    def tearDown(self):
        self.page.close()
        self.assertEqual(self.errors, [])

    def test_lists_only_decrypted_saves(self):
        opts = self.page.eval_on_selector_all('#a option', 'o => o.map(x => x.value)')
        self.assertEqual(opts, ['memory1.dat', 'memory2.dat'])
        self.assertEqual(self.page.input_value('#b'), 'memory2.dat')

    def test_compare_shows_money_and_values(self):
        self.page.click('#go')
        self.page.wait_for_selector('#out:not([hidden])')
        money = self.page.inner_text('#money')
        self.assertIn('Cash', money)
        self.assertIn('12,345', money)
        self.assertIn('+11,845', money)
        self.assertIn('differ', self.page.inner_text('#secnote'))
        self.assertIn('500', self.page.inner_text('#changes'))

    def test_filter_and_swap(self):
        self.page.click('#swap')
        self.assertEqual(self.page.input_value('#a'), 'memory2.dat')
        self.page.click('#go')
        self.page.wait_for_selector('#out:not([hidden])')
        self.assertIn('-11,845', self.page.inner_text('#money'))
        self.page.fill('#filter', 'zzz-no-such-key')
        self.assertIn('Nothing matches', self.page.inner_text('#changes'))

    def test_same_save_is_refused_on_the_page(self):
        self.page.select_option('#b', 'memory1.dat')
        self.page.click('#go')
        self.assertIn('two different', self.page.inner_text('#status'))


if __name__ == '__main__':
    unittest.main()
