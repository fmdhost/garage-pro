# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own guarantees: the official updater stays off, and the required notices are in place."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASED_ON = 'Based on Save Garage by NotHGM'
UPSTREAM = 'https://github.com/NotHGM/save-garage'

PROBE = r'''
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import updater
root = Path(tempfile.mkdtemp())
(root / 'build.json').write_text(json.dumps({'flavour': updater.PLATFORM, 'version': '1.62.0'}))
layout = updater.detect(root, '1.62.0', desktop=True)
print(json.dumps({'fork': updater.FORK, 'why': layout.why, 'mode': layout.mode}))
'''


def probe(official):
    env = {k: v for k, v in os.environ.items() if k != 'GARAGE_PRO_OFFICIAL_UPDATES'}
    if official:
        env['GARAGE_PRO_OFFICIAL_UPDATES'] = '1'
    out = subprocess.run([sys.executable, '-c', PROBE, str(ROOT / 'engine')], env=env, capture_output=True, text=True,
                         timeout=60, check=True)
    import json
    return json.loads(out.stdout.strip().splitlines()[-1])


class OfficialUpdatesOff(unittest.TestCase):
    def test_fork_never_installs_an_official_release(self):
        got = probe(official=False)
        self.assertTrue(got['fork'])
        self.assertEqual(got['why'], 'checkout')        # read as a source checkout: never downloaded, staged or installed
        self.assertNotEqual(got['mode'], 'install')

    def test_switch_restores_the_upstream_behaviour(self):
        self.assertFalse(probe(official=True)['fork'])

    def test_check_thread_does_not_start(self):
        code = ('import sys; sys.path.insert(0, sys.argv[1]); import updater\n'
                'u = updater.Updater.__new__(updater.Updater); u.thread = None; u.start(); print(u.thread is None)')
        env = {k: v for k, v in os.environ.items() if k != 'GARAGE_PRO_OFFICIAL_UPDATES'}
        out = subprocess.run([sys.executable, '-c', code, str(ROOT / 'engine')], env=env, capture_output=True,
                             text=True, timeout=60, check=True)
        self.assertEqual(out.stdout.strip(), 'True')


class Notices(unittest.TestCase):
    """NOTICE terms 1 and 2: the attribution line, unchanged, and a statement that this is a modified version."""

    def check(self, text, where):
        self.assertIn(BASED_ON, text, where)
        self.assertIn(UPSTREAM, text, where)
        self.assertIn('modified version', text, where)

    def test_readme(self):
        self.check((ROOT / 'README.md').read_text(encoding='utf-8'), 'README.md')

    def test_page_footer(self):
        html = (ROOT / 'ui' / 'index.html').read_text(encoding='utf-8')
        foot = html[html.index('<footer'):html.index('</footer>')]
        self.check(foot, 'ui/index.html footer')

    def test_credits_view(self):
        js = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
        start = js.index('<h1>Credits</h1>')
        self.check(js[start:start + 1200], 'ui/app.js Credits view')

    def test_notice_file_kept(self):
        self.assertTrue((ROOT / 'NOTICE').is_file())


if __name__ == '__main__':
    unittest.main()
