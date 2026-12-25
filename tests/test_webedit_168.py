"""1.68.0 (webedit-168, PROTOTYPE): a hosted, browser-based file-in/file-out editor behind SAVEGARAGE_WEBEDIT=1. It
edits an already-decrypted save the user uploads (the existing /api/local-open, open_decrypted, localEdit path) and
hands the edited save back through the new GET /api/webedit/download. In web-edit mode every endpoint that pairs,
transfers, reaches GarlicSaves/Velocity, runs save crypto or touches this machine (webedit_blocked) is refused, so the
console/transfer/crypto surfaces are unreachable. Default (unset) is unchanged: the guard never fires."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app  # noqa: E402
from test_platforms import money_jsav  # noqa: E402  (a valid decrypted story save)


def request(method, path, body=None, raw=None):
    """Drive the app's handler without a server, from this computer: (HTTP status, answer-or-bytes)."""
    if raw is not None:
        data, ctype = raw, 'application/octet-stream'
    else:
        data, ctype = (json.dumps(body or {}).encode() if method == 'POST' else b''), 'application/json'
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = ctype, str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    status = int(head.split()[1])
    return (status, answer) if b'application/octet-stream' in head else (status, json.loads(answer or b'null'))


class Denylist(unittest.TestCase):
    def test_blocks_console_network_crypto_host_allows_editing(self):
        for p in ('/api/pair', '/api/download', '/api/upload', '/api/send-prep', '/api/signin', '/api/network',
                  '/api/decrypt-slot', '/api/xbox-cloud/prepared', '/api/xbox/export', '/api/platform/open',
                  '/api/vodka/open', '/api/local-enc/download', '/api/mymods/hq/ls', '/api/quit'):
            self.assertTrue(app.webedit_blocked(p), p)
        for p in ('/api/local-open', '/api/patch', '/api/patch-many', '/api/preview', '/api/drafts', '/api/state',
                  '/api/slot-note', '/api/webedit/download'):
            self.assertFalse(app.webedit_blocked(p), p)


class Guard(unittest.TestCase):
    def test_web_edit_mode_refuses_the_dangerous_endpoints(self):
        with patch.object(app, 'WEBEDIT', True):
            self.assertEqual(request('POST', '/api/pair', {}), (403, {'error': 'web_edit_disabled'}))
            self.assertEqual(request('POST', '/api/signin', {}), (403, {'error': 'web_edit_disabled'}))
            self.assertEqual(request('GET', '/api/local-enc/download'), (403, {'error': 'web_edit_disabled'}))
            self.assertEqual(request('GET', '/api/state')[0], 200)      # reads are fine

    def test_default_mode_does_not_block(self):
        with patch.object(app, 'WEBEDIT', False):
            status, answer = request('POST', '/api/pair', {})           # reaches normal handling, not the web-edit guard
            self.assertNotEqual((status, answer), (403, {'error': 'web_edit_disabled'}))


class RoundTrip(unittest.TestCase):
    """Upload a decrypted save (open_decrypted, the body of /api/local-open), then GET it back; the edited copy wins."""
    def test_upload_then_download_returns_edited_over_original(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'WEBEDIT', True), \
                patch.object(app, 'DATA', Path(folder)), patch.dict(app.JOB, {'status': 'idle'}), \
                patch.dict(app.LOCAL_PREVIOUS, {}, clear=True), \
                patch.dict(app.STATE, {'session': None, 'slots': [], 'localEdit': False, 'platform': None,
                                       'encrypted': None, 'selectionId': 'x' * 24}):
            original = money_jsav(cash=500, bank=15000)
            app.open_decrypted('SARC0005', original, 'The End of the Road')
            self.assertTrue(app.STATE['localEdit'])
            # before any edit, the download is the uploaded decrypted save as it was
            status, got = request('GET', '/api/webedit/download')
            self.assertEqual(status, 200)
            self.assertEqual(got, original)
            # simulate a saved edit landing where job_patch puts a localEdit result (session/edited/<inner>)
            edited = money_jsav(cash=999999, bank=15000)
            dest = Path(app.STATE['session'])
            (dest / 'edited').mkdir(parents=True, exist_ok=True)
            (dest / 'edited' / app.STATE['slots'][0]['inner']).write_bytes(edited)
            status, got = request('GET', '/api/webedit/download')
            self.assertEqual(status, 200)
            self.assertEqual(got, edited)
            self.assertNotEqual(got, original)

    def test_download_without_a_session_is_404(self):
        with patch.object(app, 'WEBEDIT', True), patch.dict(app.STATE, {'localEdit': False, 'slots': []}):
            self.assertEqual(request('GET', '/api/webedit/download'), (404, {'error': 'no_session'}))


class Allowlist(unittest.TestCase):
    """webedit-168b: the gate is an allowlist of the edit/read endpoints; everything else under /api/ is refused."""

    def test_permits_the_edit_and_read_endpoints(self):
        for p in ('/api/local-open', '/api/local-close', '/api/local-file', '/api/patch', '/api/patch-many',
                  '/api/preview', '/api/drafts', '/api/state', '/api/slot-note', '/api/slot', '/api/savedata',
                  '/api/completion', '/api/trophies', '/api/missions', '/api/garage', '/api/garage/mods', '/api/garments',
                  '/api/charlooks/now', '/api/charlooks/check', '/api/outfit-art/anything', '/api/webedit/download'):
            self.assertTrue(app.webedit_allowed(p), p)
            self.assertFalse(app.webedit_refused(p), p)

    def test_refuses_console_network_crypto_and_the_host_filesystem(self):
        # including the local save-library, history, backups and folder-picker endpoints the denylist alone did not catch
        for p in ('/api/pair', '/api/signin', '/api/download', '/api/send-prep', '/api/xbox/export',
                  '/api/local-enc/download', '/api/mymods/hq/ls', '/api/local-library', '/api/local-history',
                  '/api/offline-backups', '/api/open-history', '/api/local-open-folder', '/api/local-reopen',
                  '/api/local-delete', '/api/open-backup-slot', '/api/recover-slot', '/api/decrypt-slot',
                  '/api/key-check', '/api/garlic/stats', '/api/firewall', '/api/update/install', '/api/restore'):
            self.assertFalse(app.webedit_allowed(p), p)
            self.assertTrue(app.webedit_refused(p), p)

    def test_mymods_char_allowed_but_hq_refused(self):
        self.assertTrue(app.webedit_allowed('/api/mymods/char'))
        self.assertFalse(app.webedit_allowed('/api/mymods/hq'))
        self.assertTrue(app.webedit_refused('/api/mymods/hq'))

    def test_non_api_static_is_never_gated(self):
        for p in ('/', '/app.js', '/styles.css', '/i18n/fr.json'):
            self.assertFalse(app.webedit_refused(p), p)

    def test_guard_refuses_host_filesystem_over_http(self):
        with patch.object(app, 'WEBEDIT', True):
            self.assertEqual(request('GET', '/api/local-library'), (403, {'error': 'web_edit_disabled'}))
            self.assertEqual(request('GET', '/api/offline-backups'), (403, {'error': 'web_edit_disabled'}))
            self.assertEqual(request('POST', '/api/local-open-folder', {}), (403, {'error': 'web_edit_disabled'}))


class StateFlag(unittest.TestCase):
    def test_state_reports_web_edit(self):
        with patch.object(app, 'WEBEDIT', True):
            self.assertIs(request('GET', '/api/state')[1].get('webEdit'), True)
        with patch.object(app, 'WEBEDIT', False):
            self.assertIs(request('GET', '/api/state')[1].get('webEdit'), False)


if __name__ == '__main__':
    unittest.main()
