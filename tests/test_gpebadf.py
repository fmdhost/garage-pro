"""Garage Pro (gp-ebadf, Dec 2026): on the Windows app, choosing a PS5 answered "internal / POST /api/console: OSError in
write_text: OSError(9, 'Bad file descriptor')". The write that failed only remembers the PS5 used last
(last_console.json), so it must never stop the console being chosen; descriptors 0, 1 and 2 are repaired on Windows too,
so no file the app opens lands on one of them; and the Windows updater starts the new version with no handle of its log."""
import errno
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import gpupdate
import stdfds

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}


class LastConsole(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = mock.patch.object(app, 'DATA', Path(self.tmp.name))
        self.data.start()

    def tearDown(self):
        self.data.stop()
        self.tmp.cleanup()

    def test_written(self):
        self.assertTrue(app.remember_last_console('192.168.1.50'))
        self.assertEqual(json.loads((Path(self.tmp.name) / 'last_console.json').read_text('utf-8')), {'host': '192.168.1.50'})

    def test_tried_again_then_written(self):
        real = app.write_private
        calls = []

        def flaky(path, text):
            calls.append(path)
            if len(calls) == 1:
                raise OSError(errno.EBADF, 'Bad file descriptor')
            return real(path, text)
        with mock.patch.object(app, 'write_private', flaky), mock.patch.object(app.time, 'sleep'):
            self.assertTrue(app.remember_last_console('192.168.1.50'))
        self.assertEqual(len(calls), 2)

    def test_a_write_that_keeps_failing_never_stops_choosing_the_console(self):
        def bad(path, text):
            raise OSError(errno.EBADF, 'Bad file descriptor')
        with mock.patch.object(app, 'write_private', bad), mock.patch.object(app.time, 'sleep'), \
                mock.patch.object(app, 'refresh_paired'), mock.patch.object(app, 'restore_session'), \
                mock.patch.object(app, 'sweep_recoveries'), mock.patch.object(app, 'console_answer', lambda c: c):
            app._select_console(dict(CONSOLE))         # no OSError
        self.assertEqual(app.STATE['console']['host'], CONSOLE['host'])


class StdFds(unittest.TestCase):
    def test_repair_runs_on_windows_too(self):
        with mock.patch.object(stdfds.os, 'name', 'nt'), mock.patch.object(stdfds, 'broken', lambda fd: False):
            self.assertEqual(stdfds.repair(), [])     # nothing broken: nothing done, but it looked (no early return)
        src = Path(stdfds.__file__).read_text('utf-8')
        self.assertNotIn("if os.name == 'nt':\n        return []", src)

    @unittest.skipIf(os.name == 'nt', 'closes a real descriptor')
    def test_a_closed_descriptor_becomes_devnull(self):
        saved = os.dup(0)
        try:
            os.close(0)
            self.assertTrue(stdfds.broken(0))
            self.assertIn(0, stdfds.repair((0,)))
            self.assertFalse(stdfds.broken(0))
        finally:
            os.dup2(saved, 0)
            os.close(saved)


class Relaunch(unittest.TestCase):
    def test_new_version_starts_without_the_log_as_its_output(self):
        line = [l for l in gpupdate.INSTALL_CMD.splitlines() if 'GaragePro.exe' in l and l.lstrip().startswith('if')]
        self.assertEqual(len(line), 1)
        self.assertIn('<nul >nul 2>nul', line[0])


if __name__ == '__main__':
    unittest.main()


class WindowsWindow(unittest.TestCase):
    """Fahad, 25 Dec 2026: the Windows app is a program with its own window (Edge WebView2 through pywebview), not a
    browser tab; a PC without WebView2, or a start that asked for no browser, keeps the browser."""
    def setUp(self):
        import nativewindow
        self.nw = nativewindow
        fake = type(sys)('webview')
        self.patches = [mock.patch.object(nativewindow.sys, 'platform', 'win32'), mock.patch.object(nativewindow.sys, 'frozen', True, create=True),
                        mock.patch.dict(sys.modules, {'webview': fake}), mock.patch.dict(os.environ, {}, clear=False),
                        mock.patch.object(nativewindow.sys, 'argv', ['GaragePro.exe'])]
        for p in self.patches:
            p.start()
        for k in ('SAVEGARAGE_NO_BROWSER', 'GARAGE_PRO_WINDOW'):
            os.environ.pop(k, None)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def test_wanted_with_webview2(self):
        with mock.patch.object(self.nw, 'webview2_installed', return_value=True):
            self.assertTrue(self.nw.wanted())

    def test_browser_without_webview2(self):
        with mock.patch.object(self.nw, 'webview2_installed', return_value=False):
            self.assertFalse(self.nw.wanted())

    def test_browser_when_no_browser_was_asked(self):
        with mock.patch.object(self.nw, 'webview2_installed', return_value=True):
            os.environ['SAVEGARAGE_NO_BROWSER'] = '1'
            self.assertFalse(self.nw.wanted())
            del os.environ['SAVEGARAGE_NO_BROWSER']
            with mock.patch.object(self.nw.sys, 'argv', ['GaragePro.exe', '--no-browser']):
                self.assertFalse(self.nw.wanted())
            os.environ['GARAGE_PRO_WINDOW'] = '0'
            self.assertFalse(self.nw.wanted())

    def test_built_in(self):
        bat = (Path(__file__).resolve().parents[1] / 'scripts' / 'build_windows.bat').read_text('utf-8')
        for part in ('--hidden-import nativewindow', 'webview.platforms.edgechromium', '--collect-all webview', 'garagepro.ico'):
            self.assertIn(part, bat)


class WindowsSetup(unittest.TestCase):
    """Fahad, 25 Dec 2026: an exe that installs Garage Pro, like Save Garage's own setup (installer/GaragePro.nsi)."""
    ROOT = Path(__file__).resolve().parents[1]

    def test_setup_script(self):
        nsi = (self.ROOT / 'installer' / 'GaragePro.nsi').read_text('utf-8-sig')
        for part in ('RequestExecutionLevel user', '$LOCALAPPDATA\\Programs\\${APP}', 'MUI_LANGUAGE "Arabic"', 'WriteUninstaller',
                     '"${UNINST_KEY}" "InstallLocation"', 'CreateShortCut "$SMPROGRAMS', 'MUI_FINISHPAGE_RUN', '/DELETEDATA'):
            self.assertIn(part, nsi)
        self.assertNotIn('RMDir /r "$INSTDIR"\n', nsi)               # never the whole chosen folder, only what setup put there
        for art in ('side.bmp', 'header.bmp'):
            self.assertTrue((self.ROOT / 'installer' / art).is_file(), art)

    def test_arabic_reaches_windows(self):
        # 28 Dec 2026 (photo): the setup's Arabic showed as Ø§Ù„... : makensis on Windows read the UTF-8 script as the
        # system's ANSI code page. The script starts with a UTF-8 BOM and CI says -INPUTCHARSET UTF8 as well.
        self.assertTrue((self.ROOT / 'installer' / 'GaragePro.nsi').read_bytes().startswith(b'\xef\xbb\xbf'))
        self.assertIn('-INPUTCHARSET UTF8', (self.ROOT / '.github' / 'workflows' / 'tests.yml').read_text('utf-8'))

    def test_published_and_offered(self):
        pub = (self.ROOT / 'scripts' / 'publish_release.py').read_text('utf-8')
        self.assertIn("'windows-x64-setup', 'GaragePro-windows-x64-setup.exe', 'exe'", pub)
        site = (self.ROOT / 'scripts' / 'site' / 'site.js').read_text('utf-8')
        self.assertIn("['windows-x64-setup']", site)
        ci = (self.ROOT / '.github' / 'workflows' / 'tests.yml').read_text('utf-8')
        self.assertIn('installer\\GaragePro.nsi', ci)
        self.assertIn("'_?=$dir'".replace("'", '"'), ci)            # the silent uninstall is tried too

    def test_installed_version_follows_updates(self):
        import gpupdate
        with mock.patch.object(gpupdate, 'SYSTEM', 'mac'):
            self.assertFalse(gpupdate.sync_installed_version('1.0.99'))
        with mock.patch.object(gpupdate, 'SYSTEM', 'windows'), mock.patch.object(gpupdate, 'app_dir', return_value=None):
            self.assertFalse(gpupdate.sync_installed_version('1.0.99'))   # not the packaged app: nothing to do, no error
