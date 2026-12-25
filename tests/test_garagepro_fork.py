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


class OwnNameAndLogo(unittest.TestCase):
    """NOTICE term 4: a distributed modified version uses its own name and logo."""

    def test_page_uses_the_garage_pro_logo(self):
        html = (ROOT / 'ui' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('href="art/garagepro-icon.svg"', html)
        self.assertIn('src="art/garagepro-wordmark.svg" alt="Garage Pro"', html)
        self.assertNotIn('src="art/wordmark.svg"', html)
        for name in ('garagepro-icon.svg', 'garagepro-wordmark.svg'):
            self.assertTrue((ROOT / 'ui' / 'art' / name).is_file(), name)

    def test_app_icons_exist(self):
        for name in ('garagepro.icns', 'garagepro.ico', 'garagepro-icon.svg', 'garagepro-icon-512.png'):
            self.assertGreater((ROOT / 'assets' / name).stat().st_size, 0, name)

    def test_builds_use_the_garage_pro_icon(self):
        mac = (ROOT / 'scripts' / 'build_macos.sh').read_text(encoding='utf-8')
        self.assertIn('--name GaragePro', mac)
        self.assertIn('assets/garagepro.icns', mac)
        self.assertIn('io.github.fmdhost.garagepro', mac)
        self.assertIn('CFBundleDisplayName -string "Garage Pro"', mac)
        self.assertIn('garagepro.ico', (ROOT / 'scripts' / 'build_windows.bat').read_text(encoding='utf-8'))

    def test_own_data_folder(self):
        src = (ROOT / 'engine' / 'app.py').read_text(encoding='utf-8')
        self.assertIn("DATA = APP_SUPPORT / 'GaragePro' if DESKTOP", src)


class GaragePro2(unittest.TestCase):
    """The native window, the theme, the credit to Fahad, the new pages, and the hidden update controls."""

    def read(self, *p):
        return (ROOT.joinpath(*p)).read_text(encoding='utf-8')

    def test_updates_are_hidden_on_the_page(self):
        self.assertIn("'fork': FORK", self.read('engine', 'updater.py'))
        self.assertIn('if (!u || u.fork)', self.read('ui', 'app.js'))

    def test_credit_to_fahad(self):
        self.assertIn('by <span class="gp-by">Fahad</span>', self.read('ui', 'index.html'))
        js = self.read('ui', 'app.js')
        start = js.index('<h1>Credits</h1>')
        self.assertIn('Fahad', js[start:start + 1200])
        self.assertIn('by Fahad', self.read('scripts', 'build_macos.sh'))

    def test_new_pages_keep_the_notices(self):
        for name in ('compare.html', 'health.html', 'whatsnew.html', 'search.html', 'packs.html'):
            html = self.read('ui', name)
            Notices.check(self, html[html.index('<footer'):html.index('</footer>')], name)
            for asset in ('garagepro.css', 'gp-page.css', 'gp-page.js'):
                self.assertIn(asset, html, name)
        index = self.read('ui', 'index.html')
        for link in ('packs.html', 'search.html', 'compare.html', 'health.html', 'whatsnew.html', 'garagepro.css', 'garagepro.js'):
            self.assertIn(link, index)

    def test_theme_has_a_reduced_motion_switch(self):
        self.assertIn('prefers-reduced-motion', self.read('ui', 'garagepro.css'))
        self.assertIn('#ff2d8a', self.read('ui', 'garagepro.css'))

    def test_own_port_when_packaged(self):
        self.assertIn("'7284' if DESKTOP else '7283'", self.read('engine', 'app.py'))

    def test_native_window_on_mac(self):
        main = self.read('engine', 'main.py')
        self.assertIn('nativewindow.wanted()', main)
        mac = self.read('scripts', 'build_macos.sh')
        for piece in ('pywebview', '--hidden-import nativewindow', '--collect-submodules webview'):
            self.assertIn(piece, mac)
        nw = self.read('engine', 'nativewindow.py')
        self.assertIn("GARAGE_PRO_WINDOW", nw)
        self.assertIn("sys.platform not in ('darwin', 'win32')", nw)   # the packaged Mac and Windows apps only

    def test_native_window_is_off_here(self):
        code = 'import sys; sys.path.insert(0, sys.argv[1]); import nativewindow; print(nativewindow.wanted())'
        out = subprocess.run([sys.executable, '-c', code, str(ROOT / 'engine')], capture_output=True, text=True,
                             timeout=60, check=True)
        self.assertEqual(out.stdout.strip(), 'False')      # not a packaged Mac app


class AppName(unittest.TestCase):
    """The app is called Garage Pro wherever people see it (NOTICE term 4), and keeps NotHGM's credit."""

    def read(self, *p):
        return (ROOT.joinpath(*p)).read_text(encoding='utf-8')

    def test_page_renames_as_it_draws(self):
        js = self.read('ui', 'i18n.js')
        self.assertIn("const APP_NAME = 'Garage Pro'", js)
        self.assertIn('document.title = APP_NAME', js)
        self.assertIn('brand(x == null ? en : lead + x + trail, node.parentElement)', js)
        self.assertIn('window.SGI18N?.text', self.read('ui', 'app.js'))          # confirm() and alert() too

    def test_copyright_line_kept(self):
        self.assertIn('<span data-no-i18n data-keep-name>Save Garage © 2026 NotHGM.</span>', self.read('ui', 'index.html'))

    def test_engine_messages(self):
        src = self.read('engine', 'app.py')
        self.assertIn("print('Garage Pro running: ' + url", src)
        self.assertIn('<title>Garage Pro</title>', src)
        self.assertIn('<noscript>Garage Pro needs JavaScript.</noscript>', self.read('ui', 'index.html'))

    def test_builds_bundle_the_new_engine_files(self):
        for script in ('build_macos.sh', 'build_linux.sh', 'build_windows.bat'):
            text = self.read('scripts', script)
            for mod in ('savehealth', 'savesearch', 'gpversion', 'gpupdate', 'gppacks'):
                self.assertIn('--hidden-import ' + mod, text, script)


if __name__ == '__main__':
    unittest.main()
