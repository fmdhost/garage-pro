"""Requests the local API turns down before doing anything (pull request #38): saving several saves in one job needs
the GarlicSaves sign-in, as saving one does, and the Save data browser takes no negative offset.

Security scan of 24 December 2026: a JSON request is turned down when its Content-Type is one an HTML form can send.
A form needs no script, so markup that got into the page could post one to the API with the page's own session, and a
text/plain form can spell a JSON body. Everything that really calls the API sends application/json (the page, the
Windows and macOS apps) or no body and no type at all, and those are taken as before; the uploads keep their own check."""
import email.message
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))  # synth.py, when run on its own
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import money
import synth

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}
SLOT = 'sdimg_SAVEDATASARC0001'


def request(method, path, body=None):
    """A request to the app's handler, without a server, from this computer: (HTTP status, answer)."""
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class SignIn(unittest.TestCase):
    OPEN = {'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24, 'localEdit': False,
            'slots': [{'file': SLOT, 'inner': 'SARC0001', 'dir': '/nowhere', 'modified': False}]}

    def test_saving_several_saves_needs_the_sign_in(self):
        self.assertIn('/api/patch-many', app.NEEDS_SIGNIN)
        # OWN pinned to None so the guard is tested as a default build sees it: with an own console worker configured
        # (own_alone()) the save work does not need the GarlicSaves sign-in, which is correct and a separate case.
        with patch.dict(app.STATE, self.OPEN), patch.object(app.G, 'key', None), patch.object(app, 'OWN', None), \
                patch.object(app, 'start_job') as start:
            self.assertEqual(request('POST', '/api/patch-many', {'items': [{'slot': SLOT, 'money': []}]}),
                             (409, {'error': 'not_signed_in', 'detail': ''}))
            self.assertEqual(request('POST', '/api/patch', {'slot': SLOT, 'money': []})[1]['error'], 'not_signed_in')
        start.assert_not_called()

    def test_signed_in_it_starts(self):
        with patch.dict(app.STATE, self.OPEN), patch.object(app.G, 'key', 'k' * 32), \
                patch.object(app, 'start_job', return_value=7) as start:
            self.assertEqual(request('POST', '/api/patch-many', {'items': [{'slot': SLOT, 'money': []}]}), (200, {'job': 7}))
        start.assert_called_once()


class SaveDataOffset(unittest.TestCase):
    def test_a_negative_offset_is_refused(self):
        stats = synth.stats_section([('int32', 'studied', 0, 'story000', n) for n in range(5)])
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'SARC0001').write_bytes(synth.container([(money.SEC_STAT, stats)]))
            slot = {'file': SLOT, 'inner': 'SARC0001', 'dir': folder, 'modified': False}
            url = '/api/savedata?file=%s&section=%08x&path=%s&offset=' % (SLOT, money.SEC_STAT, quote('["$0x7a47cb05"]'))
            with patch.dict(app.STATE, {'console': CONSOLE, 'session': folder, 'slots': [slot], 'localEdit': False}):
                app.CACHE.clear()
                status, answer = request('GET', url + '-1')
                self.assertEqual((status, answer['error']), (400, 'bad_request'))
                status, answer = request('GET', url + '0')
                self.assertEqual((status, answer['offset'], answer['total']), (200, 0, 1))
                self.assertEqual(request('GET', url + '1')[1]['items'], [])        # past the end: nothing, not an error


def post(path, data=b'', ctype=None, headers=None):
    """A POST to the app's handler with this body and Content-Type (None: no such header), from this computer."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = 'POST %s HTTP/1.1' % path
    h.headers = email.message.Message()
    h.headers['Host'], h.headers['Content-Length'] = 'localhost', str(len(data))
    if ctype is not None:
        h.headers['Content-Type'] = ctype
    for k, v in (headers or {}).items():
        h.headers[k] = v
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


class FormPosts(unittest.TestCase):
    """What a form in the page can send, and what the real callers send."""
    # a text/plain form with one field named {"auto":false,"x":" and valued "} sends this, which reads as JSON
    FORGED = b'{"auto":false,"x":"="}\r\n'
    FORM_TYPES = ('text/plain', 'text/plain;charset=UTF-8', 'TEXT/PLAIN', 'application/x-www-form-urlencoded',
                  'multipart/form-data; boundary=----x')
    REPO = Path(__file__).resolve().parents[1]

    def refusal(self, ctype):
        return (409, {'error': 'bad_request', 'detail': 'Content-Type %s: a JSON request is sent as application/json'
                      % ctype.split(';')[0].lower()})

    def test_a_form_cant_change_a_setting(self):
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'save_config') as save, patch.object(app.UPDATER, 'set_auto') as auto:
            for ctype in self.FORM_TYPES:
                self.assertEqual(post('/api/update/settings', self.FORGED, ctype), self.refusal(ctype), ctype)
            self.assertEqual(post('/api/update/settings', b'', 'text/plain'), self.refusal('text/plain'), 'a form with no fields')
        save.assert_not_called()
        auto.assert_not_called()

    def test_nor_quit_the_app(self):
        with patch.object(app, 'TOKEN', ''), patch.object(app.threading, 'Thread') as thread:
            for ctype in self.FORM_TYPES:
                self.assertEqual(post('/api/quit', b'', ctype), self.refusal(ctype), ctype)
                self.assertEqual(post('/api/quit', b'{"x":"="}\r\n', ctype), self.refusal(ctype), ctype)
        thread.assert_not_called()

    def test_nor_the_routes_with_a_json_body_of_their_own(self):
        keys = Path(tempfile.mkdtemp()) / 'keys.json'
        keys.write_text('{}')
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'vodka_choose') as vodka, patch.object(app, 'xbox_dir', return_value=keys.parent), \
                patch.object(app, 'xbox_status', return_value={}), patch.object(app, 'xbox_cloud') as cloud:
            self.assertEqual(post('/api/vodka/folder', b'{"path":"C:\\\\","x":"="}\r\n', 'text/plain'), self.refusal('text/plain'))
            self.assertEqual(post('/api/xbox/keys', b'{"forget":true,"x":"="}\r\n', 'text/plain'), self.refusal('text/plain'))
            self.assertTrue(keys.exists(), 'the key file is still there')
            self.assertEqual(post('/api/xbox-cloud/leave', b'{"x":"="}\r\n', 'text/plain'), self.refusal('text/plain'))
            vodka.assert_not_called()
            cloud.return_value.dispatch.assert_not_called()
            self.assertEqual(post('/api/xbox/keys', b'{"forget":true}', 'application/json'), (200, {}))    # the page's own
            self.assertFalse(keys.exists())

    def test_the_page_is_taken_as_before(self):
        """ui/app.js api(): fetch with Content-Type application/json; a browser adds nothing to it."""
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'save_config') as save, patch.object(app.UPDATER, 'set_auto') as auto, \
                patch.object(app, 'update_state', return_value={'auto': False}):
            self.assertEqual(post('/api/update/settings', b'{"auto": false}', 'application/json'), (200, {'auto': False}))
        save.assert_called_once_with(autoUpdate=False)
        auto.assert_called_once_with(False)

    def test_the_desktop_apps_are_taken_as_before(self):
        """The Windows app posts {} as StringContent(..., UTF8, "application/json"), which .NET sends as
        "application/json; charset=utf-8"; the macOS app sends "application/json". Both carry the session token in the
        X-SaveGarage-Token header. The Windows app also asks a zip version on port 7283 to quit, with no token."""
        token = 'k' * 40
        for ctype in ('application/json; charset=utf-8', 'application/json'):
            with patch.object(app, 'TOKEN', token), patch.object(app.threading, 'Thread') as thread:
                self.assertEqual(post('/api/quit', b'{}', ctype, {'X-SaveGarage-Token': token}), (200, {'ok': True}), ctype)
                thread.assert_called_once()
            with patch.object(app, 'TOKEN', ''), patch.object(app.threading, 'Thread') as thread:
                self.assertEqual(post('/api/quit', b'{}', ctype), (200, {'ok': True}), ctype)
                thread.assert_called_once()

    def test_no_body_and_no_type_is_taken_as_before(self):
        with patch.object(app, 'TOKEN', ''), patch.object(app.threading, 'Thread') as thread:
            self.assertEqual(post('/api/quit'), (200, {'ok': True}))
            thread.assert_called_once()

    def test_with_a_session_token(self):
        """A desktop app's window: the page has the token as its cookie, and so has a form in that page. The app's own
        calls have it as a header, which no form can set, so those are taken whatever type an app of any age sends."""
        token = 'k' * 40
        cookie = {'Cookie': '%s=%s' % (app.COOKIE, token)}
        with patch.object(app, 'TOKEN', token), patch.object(app.threading, 'Thread') as thread:
            self.assertEqual(post('/api/quit', b'{"x":"="}\r\n', 'text/plain', cookie), self.refusal('text/plain'))
            self.assertEqual(post('/api/quit', b'', 'application/x-www-form-urlencoded', cookie), self.refusal('application/x-www-form-urlencoded'))
            thread.assert_not_called()
            self.assertEqual(post('/api/quit', b'{}', 'text/plain', {'X-SaveGarage-Token': 'wrong' * 8}), (403, {'error': 'forbidden'}))
            self.assertEqual(post('/api/quit', b'{}', 'text/plain'), (403, {'error': 'forbidden'}))
            thread.assert_not_called()
            self.assertEqual(post('/api/quit', b'{}', 'application/json', cookie), (200, {'ok': True}))             # the page
            self.assertEqual(post('/api/quit', b'{}', 'text/plain; charset=utf-8', {'X-SaveGarage-Token': token}), (200, {'ok': True}))
            self.assertEqual(thread.call_count, 2)

    def test_the_uploads_keep_their_own_check(self):
        """A raw upload was never taken as anything but application/octet-stream, and says so in its own words."""
        with patch.object(app, 'TOKEN', ''), patch.object(app, 'open_decrypted') as opened:
            for ctype in ('text/plain', 'multipart/form-data; boundary=x'):
                self.assertEqual(post('/api/local-open?name=SARC0001', b'x' * 64, ctype)[1]['error'], 'invalid_recovery_file')
                self.assertEqual(post('/api/xbox/inspect', b'x' * 64, ctype)[1]['error'], 'xbox_bad_upload')
                self.assertEqual(post('/api/outfit-art?key=l-9c0b9d3b', b'x' * 64, ctype)[1], {'error': 'bad_request', 'detail': ''})
        opened.assert_not_called()

    def test_what_the_callers_send(self):
        """The rule above stands on this: nothing that calls the API sends a form's type. The page has two places that
        post (api() and the unsaved edits kept as the page goes away), the Windows app two (both to /api/quit)."""
        posts = []
        for f in sorted((self.REPO / 'ui').rglob('*.js')):
            if 'vendor' not in f.parts:
                posts += [(f.name, line.strip()) for line in f.read_text('utf-8').splitlines() if re.search(r"method: *['\"]POST", line)]
        # Garage Pro: its own pages post too (updates, the firewall rule, the tool pages), always as application/json
        gp = [(f, line) for f, line in posts if f in ('garagepro.js', 'gp-page.js')]
        self.assertTrue(gp and all("'Content-Type': 'application/json'" in line for _, line in gp), gp)
        posts = [(f, line) for f, line in posts if f not in ('garagepro.js', 'gp-page.js')]
        self.assertEqual([f for f, _ in posts], ['app.js', 'app.js'])
        self.assertIn("headers: {'Content-Type': binary ? 'application/octet-stream' : 'application/json'}", posts[0][1])
        self.assertIn("fetch('/api/drafts', {method: 'POST', headers: {'Content-Type': 'application/json'}", posts[1][1])
        shell = (self.REPO / 'desktop' / 'windows' / 'src' / 'SaveGarage.Desktop' / 'Engine.cs').read_text('utf-8')
        self.assertEqual(shell.count('HttpMethod.Post') + shell.count('.PostAsync('), 2)
        self.assertEqual(shell.count('new StringContent("{}", Encoding.UTF8, "application/json")'), 2)


if __name__ == '__main__':
    unittest.main()
