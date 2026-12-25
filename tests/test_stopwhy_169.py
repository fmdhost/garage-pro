# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.69.0 (stopwhy-169): CE-120064-3, "no data to transfer". The PS5 gives no reason when it stops before any file, and
the page always blamed a GTA VI save left on it. Two other reasons show in what the PS5 sends: a PS5 sold for Japan asks
for a detail of the account the download doesn't have (0x8c0, GitHub #43 and #508), and its power request names the
account Data Transfer runs as, which may not be the one the saves go to. JOB['stopWhy'] says which, and the page has a
card for each; the card for a save left on the PS5 now says what to do when it was deleted already."""
import json
import re
import shutil
import sqlite3
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import nodescript  # noqa: E402
from test_keynote_157 import page_block  # noqa: E402
from test_send_back_hints import JS, translated  # noqa: E402

USERS = {'00000001': ('Anna', 0x1122334455667788), '00000002': ('Ben', 0x0102030405060708), '00000003': ('Guest', 0)}
STRANGER = 0x7777777777777777
CONNECT = "[tcp] connection from ('192.0.2.2', 50000)"
APPROVED = '[pairing] cached console approval for future metadata downloads'
CATALOGUE = ["[data] connection from ('192.0.2.2', 50001)", '[data] cmd=0xb2 sub=1 version=0x130 body=8',
             '[data] body (8 bytes): 0100000001000000']
NO_REGION = '[compat] no registry value cmd=0xb5 sub=7 key=0x8c0 type=1 size=3'
CLOSE = '[cmd] response complete cmd=0x94'
FILE = '[data] GFP5 id=1 type=0 path=save0'


class Engine(unittest.TestCase):

    def run_upload(self, lines, account=None, user='00000001', overwrite=False):
        """job_upload over the transfer tool's lines, with the PS5's users in the download's metadata.db and Data Transfer
        running as account. Returns the (hint, stopWhy) of each stage call that has a stopWhy, and the log."""
        with TemporaryDirectory() as directory, ExitStack() as stack:
            session = Path(directory)
            meta = session / 'lib' / 'Transfer-Metadata'
            meta.mkdir(parents=True)
            db = sqlite3.connect(meta / 'metadata.db')
            db.execute('CREATE TABLE user_info_tbl (user_id, user_name, login_id, online_id, account_id)')
            db.executemany('INSERT INTO user_info_tbl VALUES (?, ?, NULL, NULL, ?)',
                           [(int(u, 16), name, acc) for u, (name, acc) in USERS.items()])
            db.commit()
            db.close()
            (session / 'upload').mkdir()
            (session / 'upload' / 'generated-upload-manifest.json').write_text(
                json.dumps({'1': {'files': [{'path': 'save0', 'size': 8}]}}))
            prefix = session / 'pairing.bin'
            if account is not None:
                prefix.write_bytes(app.account_prefix(account))
            stack.enter_context(patch.dict(app.STATE, {
                'session': directory, 'console': {'hostId': 'id', 'host': 'example', 'firmware': '0'}, 'title': 'game',
                'slots': [], 'user': {'name': USERS[user][0], 'id': user}, 'entryId': 1}))
            stack.enter_context(patch.dict(app.JOB))
            for name in ('run_tool', 'backup_ready', 'relay', 'refused_key_request'):
                stack.enter_context(patch.object(app, name))
            stack.enter_context(patch.object(app, 'prefix_path', return_value=prefix))
            if overwrite:
                stack.enter_context(patch.object(app, 'prepare_overwrite_upload', return_value=(0, 1, 1)))
            logs = []
            stack.enter_context(patch.object(app, 'log', side_effect=logs.append))
            stack.enter_context(patch.object(app.time, 'sleep'))
            stack.enter_context(patch.object(app, 'spawn', return_value=SimpleNamespace(stdout=lines)))
            stages = stack.enter_context(patch.object(app, 'stage', wraps=app.stage))
            with self.assertRaises(app.Fail):
                app.job_upload(overwrite=overwrite)
        return [(c.kwargs['hint'], c.kwargs['stopWhy']) for c in stages.call_args_list if 'stopWhy' in c.kwargs], logs

    def test_the_right_account_leaves_a_save_on_the_ps5(self):
        stops, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, CLOSE], USERS['00000001'][1])
        self.assertEqual(stops, [('upload_save_on_ps5', None)])
        self.assertIn('Data Transfer on the PS5 runs as the account the saves go to.', logs)
        self.assertTrue(any('a GTA VI save is most likely still on the PS5 (CE-120064-3). Delete it on the PS5' in m for m in logs), logs)

    def test_another_user_of_the_ps5(self):
        for overwrite, hint in ((False, 'upload_save_on_ps5'), (True, 'upload_overwrite_rejected')):
            stops, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, CLOSE], USERS['00000002'][1], overwrite=overwrite)
            self.assertEqual(stops, [(hint, {'why': 'account', 'signedIn': 'Ben', 'sendTo': 'Anna'})])
            self.assertTrue(any('another user of this PS5' in m for m in logs), logs)
            self.assertFalse(any('most likely still on the PS5' in m for m in logs), logs)

    def test_an_account_the_download_does_not_know(self):
        stops, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, CLOSE], STRANGER)
        self.assertEqual(stops[0][1], {'why': 'account', 'signedIn': None, 'sendTo': 'Anna'})
        self.assertTrue(any('an account this download does not know' in m for m in logs), logs)

    def test_nothing_is_claimed_without_the_accounts(self):
        # a user without a PSN account has nothing to compare, and no pairing file says nothing either
        for account, user in ((USERS['00000001'][1], '00000003'), (None, '00000001')):
            stops, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, CLOSE], account, user)
            self.assertEqual(stops, [('upload_save_on_ps5', None)])
            self.assertFalse(any('Data Transfer on the PS5 runs as' in m for m in logs), logs)

    def test_the_log_never_names_the_users(self):
        for account in (USERS['00000001'][1], USERS['00000002'][1], STRANGER):
            _, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, NO_REGION, CLOSE], account)
            text = '\n'.join(logs)
            for secret in ('Anna', 'Ben', '00000001', '00000002', str(account), '%x' % account,
                           app.account_prefix(account).hex()):
                self.assertNotIn(secret, text)

    def test_the_account_is_said_once_and_a_switch_of_user_is_seen(self):
        lines = [CONNECT, APPROVED, *CATALOGUE, CLOSE]
        _, logs = self.run_upload(lines * 3, USERS['00000002'][1])
        self.assertEqual(sum('Data Transfer on the PS5 runs as' in m for m in logs), 1)
        answers = [({'id': '00000002', 'name': 'Ben'}, {'00000001', '00000002'}), ({'id': '00000001', 'name': 'Anna'}, {'00000001', '00000002'})]
        with patch.object(app, 'transfer_account', side_effect=answers):
            stops, logs = self.run_upload(lines * 2)
        self.assertEqual([why and why['why'] for _, why in stops], ['account', None])
        self.assertEqual(sum('Data Transfer on the PS5 runs as' in m for m in logs), 2)

    def test_a_ps5_sold_for_japan_without_its_detail(self):
        for account in USERS['00000001'][1], USERS['00000002'][1]:      # it goes before the account
            stops, logs = self.run_upload([CONNECT, APPROVED, *CATALOGUE, NO_REGION, CLOSE], account)
            self.assertEqual(stops, [('upload_no_files_unsupported', {'why': 'region'})])
            self.assertTrue(any('only a PS5 sold for Japan asks for (0x8c0)' in m for m in logs), logs)

    def test_another_registry_value_is_not_the_japan_one(self):
        stops, _ = self.run_upload([CONNECT, *CATALOGUE, NO_REGION.replace('0x8c0', '0x8c01'), CLOSE], USERS['00000001'][1])
        self.assertEqual(stops, [('upload_no_files_unsupported', None)])

    def test_the_japan_detail_counts_for_its_own_try_only(self):
        stops, _ = self.run_upload([CONNECT, *CATALOGUE, NO_REGION, CLOSE, CONNECT, *CATALOGUE, CLOSE], USERS['00000001'][1])
        self.assertEqual([why for _, why in stops], [{'why': 'region'}, None])

    def test_a_new_job_starts_without_it(self):
        source = (ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn('ps5=None, ps5Answer=None, stopWhy=None,', source)


class Page(unittest.TestCase):

    @unittest.skipUnless(shutil.which('node'), 'node not installed')
    def test_the_cards(self):
        a = JS.index('  const DELETED_ALREADY = [')
        script = r'''
const S = {}; const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); const ic = n => `<i data-ic="${n}"></i>`;
const AFTER_DELETE = 'after delete'; const PS5_TRANSFER = 'transfer path';
const helpLink = () => ''; const guideLink = () => '';
''' + JS[a:JS.index(']];\n', a) + 4] + page_block() + r'''
const out = {};
const step = job => { trackRefusal(job); const r = sendRefusal(job); return r ? uploadNoFilesHelp(r.hint, r) : null; };
const up = (id, extra) => ({id, kind: 'upload', status: 'running', stage: 'waiting_console', hint: null, ...extra});
const account = {why: 'account', signedIn: '<Ben>', sendTo: 'Anna'}, region = {why: 'region'};
out.save = step(up(1, {hint: 'upload_save_on_ps5', stopWhy: null}));
out.early = step(up(2, {hint: 'upload_no_files_yet', stopWhy: null}));
out.account = step(up(3, {hint: 'upload_save_on_ps5', stopWhy: account}));
out.accountAgain = step(up(3, {stage: 'console_connected', stopWhy: account}));
out.accountEnded = step({id: 3, kind: 'upload', status: 'error', stage: 'waiting_console', error: {code: 'upload_no_ps5'}});
out.stranger = step(up(4, {hint: 'upload_save_on_ps5', stopWhy: {...account, signedIn: null}}));
out.region = step(up(5, {hint: 'upload_no_files_unsupported', stopWhy: region}));
out.regionAgain = step(up(5, {stage: 'console_connected', stopWhy: region}));
// the next try shows no such reason: the card of a save left on the PS5 takes over
out.regionThenSave = step(up(5, {hint: 'upload_save_on_ps5', stopWhy: null}));
// a file moves: gone
step(up(6, {hint: 'upload_save_on_ps5', stopWhy: account}));
step(up(6, {stage: 'transferring', progress: {files: 0, total: 8}, stopWhy: account}));
out.moved = step(up(6, {stage: 'console_connected', stopWhy: account}));
// a network hint after it isn't its own
out.network = step(up(7, {hint: {code: 'ipv6_data_unreached'}, stopWhy: account}));
console.log(JSON.stringify(out));
'''
        r = nodescript.run(['node', '-e', script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        gone, wrong = 'Deleted it already?', 'Data Transfer seems to run as another PS5 user'
        japan = 'This PS5 wants a detail of your account first'
        self.assertIn(gone, out['save'])
        self.assertIn('No GTA VI save was found on the PS5', out['save'])
        self.assertNotIn(gone, out['early'])
        for k in ('account', 'accountAgain', 'accountEnded', 'stranger'):
            self.assertIn(wrong, out[k], k)
            self.assertNotIn(gone, out[k], k)
        self.assertIn('<strong data-no-i18n>&lt;Ben></strong>', out['account'])
        self.assertIn('<strong data-no-i18n>Anna</strong>', out['account'])
        self.assertNotIn('Data Transfer runs as:', out['stranger'])
        self.assertIn('earlier in this send', out['accountAgain'])
        self.assertNotIn('it waits for the PS5', out['accountEnded'])
        self.assertIn(japan, out['region'])
        self.assertIn(japan, out['regionAgain'])
        self.assertNotIn('Delete the GTA VI save', out['region'])
        self.assertIn('Delete the GTA VI save on the PS5.', out['regionThenSave'])
        self.assertIsNone(out['moved'])
        self.assertIsNone(out['network'])

    def test_the_texts_in_every_language(self):
        a = JS.index('  const DELETED_ALREADY = [')
        part = JS[a:JS.index(']];\n', a)] + JS[JS.index('  function stopWhyHelp('):JS.index("  // ---- a send-back's status after its keys")]
        texts = [t for t in re.findall(r"'((?:[^'\\\n]){12,})'", part) if ' ' in t and '<' not in t]
        self.assertGreater(len(texts), 15)
        for t in texts + ['Deleted it already?', 'Data Transfer runs as:', 'This save goes to:',
                          'Data Transfer also has to be opened by the PS5 user the save goes to. Each user has their own saves.']:
            self.assertIn(t, JS)
            self.assertNotRegex(t, '[–—]')
            self.assertEqual(translated(t), [], t)

    def test_the_help_answers_it_too(self):
        answer = JS[JS.index("['nothing', 'The PS5 says there’s nothing to transfer"):]
        answer = answer[:answer.index("['no-power'")]
        self.assertIn('howList(DELETED_ALREADY', answer)


if __name__ == '__main__':
    unittest.main()
