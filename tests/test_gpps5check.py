# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""engine/gpps5check.py: the PS5 connection check, with fake networks."""
import os
import sys
import json
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'engine'))
import gpps5check as K  # noqa: E402

PS5 = {'host': '192.168.2.77', 'name': 'PS5-672'}


def run(console=PS5, mine='192.168.2.20', answers=True, found=(), fw=None, v6=True, proxy=False, vpn=(), platform='win32'):
    return K.run_checks(console, lambda h: mine, lambda h: {'name': 'PS5-672'} if answers else None,
                        lambda: [dict(c) for c in found], lambda: fw, lambda h: v6, proxy, lambda: list(vpn), platform)


def by(r):
    return {c['id']: c for c in r['checks']}


class Checks(unittest.TestCase):
    def test_all_good(self):
        r = run(fw={'checked': True})
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(by(r)['ps5']['data']['host'], '192.168.2.77')
        self.assertEqual(by(r)['saveonps5']['status'], 'info')

    def test_two_networks(self):                 # the report of 19 Dec 2026
        r = run(mine='172.17.0.5', fw={'checked': True})
        c = by(r)['network']
        self.assertEqual((r['status'], c['status']), ('fail', 'fail'))
        self.assertEqual(c['data'], {'ps5': '192.168.2.77', 'pc': '172.17.0.5'})

    def test_no_ps5(self):
        r = run(console=None, answers=False, fw={'checked': True})
        self.assertEqual(by(r)['ps5']['status'], 'fail')
        self.assertEqual(by(r)['network']['status'], 'skip')

    def test_known_ps5_silent_found_by_discovery(self):
        r = run(answers=False, found=[{'host': '192.168.2.80', 'name': 'PS5-672'}], fw={'checked': True})
        self.assertEqual(by(r)['ps5']['status'], 'ok')
        self.assertEqual(by(r)['network']['data']['ps5'], '192.168.2.80')

    def test_known_ps5_silent(self):
        c = by(run(answers=False, fw={'checked': True}))['ps5']
        self.assertEqual((c['status'], c['data'].get('known')), ('fail', True))

    def test_firewall(self):
        self.assertEqual(by(run(fw={'checked': True, 'needsRules': True}))['firewall']['fix'], 'firewall')
        self.assertEqual(by(run(fw={'checked': True, 'public': True}))['firewall']['status'], 'fail')
        self.assertEqual(by(run(fw={'checked': True, 'thirdParty': ['Norton']}))['firewall']['status'], 'warn')
        self.assertEqual(by(run(platform='darwin'))['firewall']['status'], 'skip')

    def test_vpn_and_ipv6_are_notes(self):
        r = run(fw={'checked': True}, vpn=['NordLynx'], v6=False)
        self.assertEqual(r['status'], 'warn')
        self.assertEqual(by(r)['vpn']['data']['adapters'], ['NordLynx'])
        self.assertEqual(by(r)['ipv6']['status'], 'warn')

    def test_a_check_that_raises_is_skipped(self):
        def boom(*a):
            raise OSError('x')
        r = K.run_checks(PS5, boom, boom, boom, boom, boom, False, boom, 'win32')
        self.assertEqual(by(r)['ps5']['status'], 'fail')
        self.assertEqual(by(r)['firewall']['status'], 'skip')

    def test_vpn_names(self):
        class P:
            def __init__(self, out): self.stdout = out
        win = 'Wi-Fi | Realtek RTL8821CE\nNordLynx | NordLynx Tunnel\nvEthernet (WSL) | Hyper-V Virtual Ethernet\n'
        self.assertEqual(K.vpn_adapters(lambda *a, **k: P(win), 'win32'), ['NordLynx'])
        mac = 'en0: flags\n\tinet 192.168.1.5 netmask\nutun3: flags\n\tinet6 fe80::1\nutun4: flags\n\tinet 10.8.0.2 --> 10.8.0.1\n'
        self.assertEqual(K.vpn_adapters(lambda *a, **k: P(mac), 'darwin'), ['utun4'])


if __name__ == '__main__':
    unittest.main()


class PS5Codes(unittest.TestCase):
    """ui/ps5codes.js: the PS5 error codes Save Garage's own notes explain, found however they are typed, never guessed."""

    def run_node(self, js):
        import shutil, subprocess
        if not shutil.which('node'):
            self.skipTest('node')
        root = Path(__file__).resolve().parents[1]
        r = subprocess.run(['node', '-e', "global.window = {}; require(%r); %s" % (str(root / 'ui' / 'ps5codes.js'), js)],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_codes(self):
        got = self.run_node("const C = window.GP_PS5CODES; console.log(JSON.stringify([C.codes, "
                            "['nw102264-5', 'NW 102265 6', 'ce-120064', '٠٠', 'NW-999999-1', 'hello', 'CE-112069-9']"
                            ".map(q => [C.find(q) && C.find(q).code, C.looksLikeCode(q)]), C.find('NW-102264-5')]))")
        codes, finds, nw = got
        self.assertEqual(set(codes), {'NW-102248-7', 'NW-102264-5', 'NW-102265-6', 'NW-102254-4', 'CE-112025-1', 'CE-112069-9',
                                      'CE-120064-3', 'CE-107174-0', 'CE-100028-1'})
        self.assertEqual(finds, [['NW-102264-5', True], ['NW-102265-6', True], ['CE-120064-3', True], [None, False],
                                 [None, True], [None, False], ['CE-112069-9', True]])
        self.assertEqual(nw['check'], 'network')
        for lang in ('en', 'ar'):
            self.assertTrue(nw[lang]['what'] and len(nw[lang]['steps']) == 5)

    def test_every_code_is_explained_in_both_languages_and_named_by_save_garage(self):
        root = Path(__file__).resolve().parents[1]
        app = (root / 'ui' / 'app.js').read_text('utf-8')
        got = self.run_node("const C = window.GP_PS5CODES; console.log(JSON.stringify(C.codes.map(c => C.find(c))))")
        for c in got:
            self.assertIn(c['code'], app, 'a code Save Garage\'s notes explain')
            for lang in ('en', 'ar'):
                self.assertTrue(c[lang]['what'] and c[lang]['steps'], (c['code'], lang))
