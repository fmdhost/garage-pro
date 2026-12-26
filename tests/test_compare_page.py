# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Compare saves page (ui/compare.html) in a real browser, against a stand-in engine that serves ui/ and answers
/api/state and /api/compare with engine/savecompare.py's result for two synthetic saves. Skipped without Playwright."""
import json
import time
import threading
import unittest
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import synth  # noqa: F401
import savedit
import savecompare
import savehealth
import savesearch
from test_platforms import money_jsav
from test_savecompare import cash_edit

UI = Path(__file__).resolve().parents[1] / 'ui'
TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.json': 'application/json'}


def saves():
    a = money_jsav(cash=500, bank=15000)
    b, _ = savedit.apply(a, {'money': [cash_edit(a, 12345)]})
    return {'memory1.dat': ('Before', a), 'memory2.dat': ('After', b)}


PF_PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="tokens.css">
<link rel="stylesheet" href="garagepro.css"><script src="garagepro.js"></script></head><body>
<header class="mast"><select id="lang"><option value="en">English</option><option value="ar">العربية</option></select><nav class="route" id="route"><ol class="steps">
<li><button class="step" data-view="connect">Connect</button></li><li><button class="step" data-view="edit">Edit</button></li>
<li><button class="step" data-view="send" id="send">Send back</button></li></ol></nav></header><main id="main"></main>
<footer><p class="gp-credit"><span></span><a href="whatsnew.html" id="gp-whatsnew">x</a></p></footer></body></html>'''


class Stub(BaseHTTPRequestHandler):
    SAVES = {}
    BROKEN = False

    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    UPDATE = {'current': '1.0.27', 'status': 'idle', 'checked': None, 'latest': None, 'page': 'https://example.invalid/'}
    CHECKS = []

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}')
        if urlsplit(self.path).path == '/api/gp/update' and body.get('action') == 'check':
            Stub.CHECKS.append(1)
            Stub.UPDATE = dict(Stub.UPDATE, status='available', latest='1.0.28', checked=time.time(), why='source')
            return self.send(200, Stub.UPDATE)
        return self.send(404, {'error': 'nope'})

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
        if url.path == '/api/gp/update':
            return self.send(200, Stub.UPDATE)
        if url.path == '/api/search':
            q = parse_qs(url.query)
            t, b = self.SAVES[q['file'][0]]
            try:
                return self.send(200, dict(savesearch.search(b, q.get('q', [''])[0]), file=q['file'][0], title=t))
            except savesearch.SearchError as e:
                return self.send(400, {'error': e.code})
        if url.path == '/pf.html':                     # the main page's route and #main, with garagepro.js alone
            return self.send(200, PF_PAGE.encode(), 'text/html')
        if url.path == '/api/health' and self.BROKEN:
            return self.send(200, {'status': 'fail', 'ok': False, 'checks': [{'id': 'structure', 'status': 'fail', 'detail': 'cut short'}]})
        if url.path == '/api/health':
            f = parse_qs(url.query)['file'][0]
            if f not in self.SAVES:
                return self.send(404, {'error': 'no_slot'})
            t, b = self.SAVES[f]
            return self.send(200, dict(savehealth.check(b), file=f, title=t))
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


    def test_arabic(self):
        self.page.evaluate("localStorage.setItem('save-garage-language', 'ar')")
        self.page.reload()
        self.page.wait_for_function("document.getElementById('a').options.length > 0")
        self.assertEqual(self.page.get_attribute('html', 'dir'), 'rtl')
        self.assertEqual(self.page.inner_text('h1'), 'مقارنة حفظين')
        self.page.click('#go')
        self.page.wait_for_selector('#out:not([hidden])')
        self.assertIn('الكاش', self.page.inner_text('#money'))
        self.page.evaluate("localStorage.removeItem('save-garage-language')")


@unittest.skipUnless(_playwright(), 'Playwright for Python is not installed')
class OtherPages(unittest.TestCase):
    """Save health check and What's new, on the same stand-in engine."""
    setUpClass = classmethod(ComparePage.setUpClass.__func__)
    tearDownClass = classmethod(ComparePage.tearDownClass.__func__)

    def open(self, name):
        page = self.browser.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(self.url.replace('compare.html', name))
        self.addCleanup(lambda: (page.close(), self.assertEqual(errors, [])))
        return page

    def test_health_check(self):
        page = self.open('health.html')
        page.wait_for_function("document.getElementById('save').options.length > 0")
        self.assertEqual(page.eval_on_selector_all('#save option', 'o => o.map(x => x.value)'),
                         ['memory1.dat', 'memory2.dat'])
        page.click('#go')
        page.wait_for_selector('#out:not([hidden])')
        self.assertIn('healthy', page.inner_text('#verdict'))
        self.assertEqual(page.locator('.check').count(), 6)
        self.assertIn('Save structure', page.inner_text('#checks'))

    def test_whats_new_marks_itself_seen_and_credits_fahad(self):
        page = self.open('whatsnew.html')
        page.wait_for_selector('.news-item')
        self.assertGreaterEqual(page.locator('.news-item').count(), 3)
        self.assertIn('Fahad', page.inner_text('.hero-by'))
        self.assertIn('Save Garage by NotHGM', page.inner_text('footer'))
        seen = page.evaluate("localStorage.getItem('garagepro-whatsnew-seen')")
        self.assertRegex(seen or '', r'^\d{4}-\d{2}-\d{2}(\.\d+)?$')
        self.assertIn(f"'{seen}'", (UI / 'garagepro.js').read_text(encoding='utf-8'))   # the main page's badge goes away

    def test_search(self):
        page = self.open('search.html')
        page.wait_for_function("document.getElementById('save').options.length > 0")
        page.fill('#q', '15000')
        page.click('#go')
        page.wait_for_selector('#out:not([hidden])')
        self.assertIn('15,000', page.inner_text('#hits'))
        self.assertIn('found', page.inner_text('#note'))
        page.fill('#q', 'x')
        page.click('#go')
        page.wait_for_function("document.getElementById('status').classList.contains('bad')")

    def test_search_from_the_address(self):
        page = self.open('search.html?q=500')
        page.wait_for_selector('#out:not([hidden])')
        self.assertIn('500', page.inner_text('#hits'))

    def test_health_report_downloads(self):
        page = self.open('health.html')
        page.wait_for_function("document.getElementById('save').options.length > 0")
        page.click('#go')
        page.wait_for_selector('#out:not([hidden])')
        with page.expect_download() as d:
            page.click('#report')
        text = open(d.value.path(), encoding='utf-8').read()
        self.assertIn('Garage Pro save health report', text)
        self.assertIn('[OK] structure', text)

    def preflight(self, broken):
        Stub.BROKEN = broken
        self.addCleanup(setattr, Stub, 'BROKEN', False)
        page = self.open('pf.html')
        page.wait_for_selector('#gp-tools a[href="search.html"]')
        page.evaluate("document.getElementById('send').classList.add('current')")
        page.wait_for_selector('#gp-preflight .gp-pf-head')
        return page

    def test_check_before_send_back(self):
        page = self.preflight(False)
        self.assertIn('all healthy', page.inner_text('#gp-preflight'))
        self.assertIn('ok', page.get_attribute('#gp-preflight', 'class'))
        page.evaluate("document.getElementById('send').classList.remove('current')")
        page.wait_for_selector('#gp-preflight', state='hidden')

    def test_check_before_send_back_finds_a_problem(self):
        page = self.preflight(True)
        self.assertIn('problem', page.inner_text('#gp-preflight'))
        self.assertIn('health.html?file=memory1.dat', page.inner_html('#gp-preflight'))

    def test_tools_bar_in_the_saved_language(self):
        # the page's language menu reads 'en' until i18n.js fills it in: the bar must follow the saved choice
        page = self.browser.new_page()
        page.add_init_script("localStorage.setItem('save-garage-language', 'ar')")
        page.goto(self.url.replace('compare.html', 'pf.html'))
        page.wait_for_selector('#gp-tools')
        self.assertIn('الباكات والأطقم', page.inner_text('#gp-tools'))
        page.close()

    def test_check_for_updates(self):
        # an old check (or none): the page checks on opening, and the button is there to check again
        Stub.UPDATE = dict(Stub.UPDATE, status='idle', checked=None, latest=None)
        Stub.CHECKS.clear()
        page = self.open('pf.html')
        page.wait_for_selector('#gp-update .gp-upd-link')
        self.assertEqual(len(Stub.CHECKS), 1)
        self.assertIn('1.0.28', page.inner_text('#gp-update'))
        self.assertIn('v1.0.27', page.inner_text('#gp-update'))
        page.click('#gp-update .gp-upd-check')
        page.wait_for_function('document.querySelector("#gp-update .gp-upd-check") && !document.querySelector("#gp-update .gp-upd-check").disabled')
        self.assertEqual(len(Stub.CHECKS), 2)

    def test_shortcuts(self):
        page = self.open('pf.html')
        page.wait_for_selector('#gp-tools')
        page.evaluate("for (const b of document.querySelectorAll('.step')) b.addEventListener('click', () => window.clicked = b.dataset.view)")
        page.keyboard.press('Alt+3')
        self.assertEqual(page.evaluate('window.clicked'), 'send')
        page.keyboard.press('Alt+k')
        self.assertEqual(page.evaluate("document.activeElement.getAttribute('href')"), '#gp-next')   # the first tool: What's next (gpnext.js)

    def test_back_link_on_every_page(self):
        for name in ('compare.html', 'health.html', 'whatsnew.html', 'search.html'):
            page = self.open(name)
            self.assertEqual(page.get_attribute('.gp-back', 'href'), './')


class Name(unittest.TestCase):
    """ui/i18n.js renames the app as it draws the page, in every language, and keeps what NOTICE and NotHGM's own
    services need."""

    def brand(self, texts):
        js = (UI / 'i18n.js').read_text(encoding='utf-8')
        start = js.index('  const APP_NAME'); end = js.index('  const norm = ')
        prog = js[start:end] + 'console.log(JSON.stringify(' + json.dumps(texts) + '.map(t => brand(t, null))));'
        import subprocess, shutil
        node = shutil.which('node')
        if not node:
            self.skipTest('no node')
        return json.loads(subprocess.run([node, '-e', prog], capture_output=True, text=True, check=True).stdout)

    def test_renamed(self):
        got = self.brand(['Save Garage talks to your PS5.', 'Quit Save Garage', 'لا يحتاج Save Garage إلى', 'Update Save Garage.'])
        self.assertEqual(got, ['Garage Pro talks to your PS5.', 'Quit Garage Pro', 'لا يحتاج Garage Pro إلى', 'Update Garage Pro.'])

    def test_support_banner_names_save_garage(self):
        t = 'Save Garage is made and run by HGM, with the contributors who open pull requests.'
        self.assertEqual(self.brand([t, '<strong>Support Save Garage</strong>']), [t, '<strong>Support Save Garage</strong>'])

    def test_kept(self):
        kept = ['Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)', 'Save Garage © 2026 NotHGM.',
                'a modified version of Save Garage, not the official release', 'Get VIP on the Save Garage Discord',
                'It’s a way to support Save Garage: it doesn’t speed up decryption', 'Model from Save Garage 3D assets']
        self.assertEqual(self.brand(kept), kept)


if __name__ == '__main__':
    unittest.main()
