# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own updates: engine/gpupdate.py, scripts/publish_release.py and the install script. A test key, a local
server in place of GitHub, and folders in place of the Mac app; nothing reaches the network."""
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import ed25519
import gpupdate as U
import gpversion

ROOT = Path(__file__).resolve().parents[1]
SEED = bytes(range(32))
KEY = ed25519.public_key(SEED)
sys.path.insert(0, str(ROOT / 'scripts'))
import publish_release  # noqa: E402


def app_zip(path, version):
    """A zip like build_macos.sh's: GaragePro.app with an Info.plist of that version."""
    plist = plistlib.dumps({'CFBundleShortVersionString': version, 'CFBundleIdentifier': 'io.github.fmdhost.garagepro'})
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('GaragePro.app/Contents/Info.plist', plist)
        z.writestr('GaragePro.app/Contents/MacOS/GaragePro', b'#!/bin/sh\n')


def fake_ditto(cmd, **kw):
    """ditto -x -k <zip> <dir> on a system without ditto."""
    with zipfile.ZipFile(cmd[3]) as z:
        z.extractall(cmd[4])
    return subprocess.CompletedProcess(cmd, 0, b'', b'')


class Release(unittest.TestCase):
    """publish_release lays out a release the app accepts; served from a local folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        zips = cls.tmp / 'zips'
        zips.mkdir()
        for arch in ('arm64', 'x86_64'):
            app_zip(zips / ('GaragePro-macos-%s.zip' % arch), '1.0.9')
        with zipfile.ZipFile(zips / 'GaragePro-windows-x64.zip', 'w') as z:      # like build_windows.bat's
            z.writestr('GaragePro/GaragePro.exe', b'MZ new')
            z.writestr('GaragePro/_internal/ui/index.html', b'<!doctype html>')
        (zips / 'GaragePro-linux-x64.tar.gz').write_bytes(b'linux build')
        cls.out = cls.tmp / 'release'
        with patch.dict(os.environ, {'GP_SIGNING_KEY': SEED.hex()}), patch.object(U, 'PUBLIC_KEY', KEY), \
                patch('sys.stdout', io.StringIO()):
            publish_release.main(['--version', '1.0.9', '--zips', str(zips), '--out', str(cls.out), '--commit', 'abc'])
        handler = partial(SimpleHTTPRequestHandler, directory=str(cls.out))
        handler.log_message = lambda *a: None
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d/' % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def updater(self, current, flavour='macos-arm64', bundle=None, key=KEY):
        data = Path(tempfile.mkdtemp(dir=self.tmp))
        u = U.Updater(data, current=current, bundle=bundle, base=self.base, key=key)
        u.flavour = flavour
        return u

    def test_layout(self):
        m = json.loads((self.out / 'latest.json').read_text())
        self.assertEqual(m['version'], '1.0.9')
        self.assertEqual(set(m['files']), {'macos-arm64', 'macos-x86_64'})
        for f in ('GaragePro-1.0.9-macos-arm64.zip', 'GaragePro-1.0.9-source.tar.gz', 'latest.json.sig', 'README.md'):
            self.assertTrue((self.out / f).is_file(), f)
        self.assertTrue(m['notes'])
        self.assertIn('Save Garage by NotHGM', (self.out / 'README.md').read_text())
        # Windows and Linux are downloads, not files: the Mac updater only reads "files" and accepts this manifest
        self.assertEqual(set(m['downloads']), {'windows-x64', 'linux-x64'})
        self.assertTrue((self.out / m['downloads']['windows-x64']['name']).is_file())
        # the friendly notes of ui/whatsnew.json, in English and Arabic
        news = json.loads((ROOT / 'ui' / 'whatsnew.json').read_text())
        self.assertEqual(m['notes'][0], news[0]['items'][0]['en'])
        self.assertEqual(m['notesAr'][0], news[0]['items'][0]['ar'])
        # the download page and its art, for GitHub Pages
        for f in ('index.html', 'site.js', 'site.css', 'garagepro-wordmark.svg', '.nojekyll'):
            self.assertTrue((self.out / f).is_file(), f)
        self.assertIn('Based on Save Garage by NotHGM', (self.out / 'index.html').read_text())
        # the GNU GPL: clear directions to the source next to the downloads (a footer line), and the source itself
        self.assertIn('id="source"', (self.out / 'index.html').read_text())
        self.assertTrue((self.out / m['source']['name']).is_file())

    def test_signature(self):
        data = (self.out / 'latest.json').read_bytes()
        sig = bytes.fromhex((self.out / 'latest.json.sig').read_text().strip())
        self.assertEqual(U.parse_manifest(data, sig, KEY)['version'], '1.0.9')
        with self.assertRaises(U.UpdateError) as e:
            U.parse_manifest(data.replace(b'1.0.9', b'1.0.8', 1), sig, KEY)
        self.assertEqual(e.exception.code, 'bad_signature')
        with self.assertRaises(U.UpdateError):
            U.parse_manifest(data, sig, ed25519.public_key(bytes(32)))

    def test_current(self):
        self.assertEqual(self.updater('1.0.9').check()['status'], 'current')
        self.assertEqual(self.updater('1.0.12').check()['status'], 'current')      # never downgrades

    def test_source_checkout_only_says_it_is_out(self):
        r = self.updater('1.0.0-dev').check()
        self.assertEqual((r['status'], r['latest'], r['why']), ('available', '1.0.9', 'source'))

    def test_wrong_key_is_refused(self):
        r = self.updater('1.0.0', key=ed25519.public_key(bytes(32))).check()
        self.assertEqual((r['status'], r['error']), ('failed', 'bad_signature'))

    def test_offline(self):
        u = self.updater('1.0.0')
        u.base = 'http://127.0.0.1:9/'
        self.assertEqual(u.check()['status'], 'offline')

    def app(self):
        apps = Path(tempfile.mkdtemp(dir=self.tmp))
        bundle = apps / 'GaragePro.app'
        (bundle / 'Contents').mkdir(parents=True)
        (bundle / 'Contents' / 'old.txt').write_text('old')
        return bundle

    def test_download_and_install(self):
        bundle = self.app()
        u = self.updater('1.0.0', bundle=bundle)
        with patch.object(U, 'why_not', lambda b: None), patch.object(U.subprocess, 'run', fake_ditto):
            r = u.check()
        self.assertEqual((r['status'], r['latest']), ('ready', '1.0.9'), r)
        self.assertEqual(u.staged_version(), '1.0.9')
        with patch.object(U, 'why_not', lambda b: None):
            self.assertEqual(u.check()['status'], 'ready')                         # not downloaded twice
        # the install script, with a process that has already ended
        dead = subprocess.Popen(['true']); dead.wait()
        script = u.dir / 'install.sh'
        script.write_text(U.INSTALL_SH)
        subprocess.run(['bash', str(script), str(dead.pid), str(bundle), str(u.dir / 'staged' / 'GaragePro.app'), '0'],
                       check=True, capture_output=True, timeout=60)
        plist = plistlib.loads((bundle / 'Contents' / 'Info.plist').read_bytes())
        self.assertEqual(plist['CFBundleShortVersionString'], '1.0.9')
        self.assertFalse((bundle / 'Contents' / 'old.txt').exists())
        self.assertFalse(Path(str(bundle) + '.gp-old').exists())

    def test_manual_mode_waits(self):
        u = self.updater('1.0.0', bundle=self.app())
        u.set_auto(False)
        with patch.object(U, 'why_not', lambda b: None):
            self.assertEqual(u.check()['status'], 'available')
        self.assertFalse(U.Updater(u.dir.parent).auto)                             # the choice is kept

    def test_tampered_zip_is_refused(self):
        u = self.updater('1.0.0', bundle=self.app())
        zp = self.out / 'GaragePro-1.0.9-macos-arm64.zip'
        good = zp.read_bytes()
        try:
            zp.write_bytes(good[:-1] + bytes([good[-1] ^ 1]))
            with patch.object(U, 'why_not', lambda b: None), patch.object(U.subprocess, 'run', fake_ditto):
                r = u.check()
        finally:
            zp.write_bytes(good)
        self.assertEqual((r['status'], r['error']), ('failed', 'bad_hash'))
        self.assertIsNone(u.staged_version())

    def test_no_install_without_a_newer_staged_app(self):
        self.assertFalse(self.updater('1.0.0', bundle=self.app()).install(relaunch=False))


class Versions(unittest.TestCase):
    def test_order(self):
        self.assertTrue(gpversion.newer('1.0.10', '1.0.9'))
        self.assertTrue(gpversion.newer('1.0.0', '1.0.0-dev'))
        self.assertFalse(gpversion.newer('1.0.0-dev', '1.0.0'))
        self.assertFalse(gpversion.newer('x', '1.0.0'))

    def test_build_info(self):
        d = Path(tempfile.mkdtemp())
        (d / 'VERSION').write_text('1.0\n')
        self.assertEqual(gpversion.build_info(d)['version'], '1.0.0-dev')
        (d / 'garagepro-build.json').write_text(json.dumps({'version': '1.0.57', 'arch': 'arm64'}))
        self.assertEqual(gpversion.build_info(d)['version'], '1.0.57')

    def test_flavours(self):
        with patch.object(U.sys, 'platform', 'win32'), patch.object(U.platform, 'machine', lambda: 'AMD64'):
            self.assertEqual(U.flavour(), 'windows-x64')
        with patch.object(U.sys, 'platform', 'linux'), patch.object(U.platform, 'machine', lambda: 'x86_64'):
            self.assertEqual(U.flavour(), 'linux-x64')
        with patch.object(U.sys, 'platform', 'darwin'), patch.object(U.platform, 'machine', lambda: 'arm64'):
            self.assertEqual(U.flavour(), 'macos-arm64')

    def test_published_key_is_set(self):
        self.assertNotEqual(U.PUBLIC_KEY, bytes(32))
        self.assertEqual(len(U.PUBLIC_KEY), 32)


class Wiring(unittest.TestCase):
    def test_routes_and_quit(self):
        from appsource import app_source
        src = app_source()
        self.assertIn("if path == '/api/gp/update':", src)
        self.assertIn('gp_install_on_quit(), os._exit(0)', src)
        self.assertIn("'gp_install_on_quit'", (ROOT / 'engine' / 'nativewindow.py').read_text())

    def test_post(self):
        import app
        self.assertEqual(app.gp_update_post({'action': 'x'})[0], 400)
        self.assertEqual(app.gp_update_post({'action': 'restart'})[1].get('error'), 'not_ready')


if __name__ == '__main__':
    unittest.main()


class Windows(unittest.TestCase):
    """The Windows app updates itself too (Dec 2026): the signed "downloads" entry, unpacked safely, installed by
    install.cmd once Garage Pro has ended. The same release and server as Release, not its Mac tests."""
    setUpClass = classmethod(Release.setUpClass.__func__)
    tearDownClass = classmethod(Release.tearDownClass.__func__)
    updater = Release.updater

    def setUp(self):
        p = patch.object(U, 'SYSTEM', 'windows')
        p.start()
        self.addCleanup(p.stop)

    def folder(self):
        d = Path(tempfile.mkdtemp(dir=self.tmp)) / 'GaragePro'
        (d / '_internal').mkdir(parents=True)
        (d / 'GaragePro.exe').write_bytes(b'MZ old')
        (d / 'old.txt').write_text('old')
        return d

    def test_download_and_stage(self):
        u = self.updater('1.0.0', flavour='windows-x64', bundle=self.folder())
        self.assertIsNone(U.why_not(u.bundle))                                    # a folder it can write to
        r = u.check()
        self.assertEqual((r['status'], r['latest'], r['why']), ('ready', '1.0.9', None), r)
        self.assertEqual(u.staged_version(), '1.0.9')
        self.assertEqual((u.dir / 'staged' / 'GaragePro' / 'GaragePro.exe').read_bytes(), b'MZ new')
        self.assertEqual(u.check()['status'], 'ready')                             # not downloaded twice

    def test_not_installable(self):
        self.assertEqual(U.why_not(None), 'source')
        r = self.updater('1.0.0', flavour='windows-x64').check()
        self.assertEqual((r['status'], r['why']), ('available', 'source'))         # the download page, as before

    def test_install_command(self):
        u = self.updater('1.0.0', flavour='windows-x64', bundle=self.folder())
        u.check()
        calls = []
        with patch.object(U.subprocess, 'Popen', lambda *a, **k: calls.append((a, k))):
            self.assertTrue(u.install(relaunch=True))
        args, kw = calls[0]
        self.assertEqual(args[0][:4], ['cmd.exe', '/d', '/c', str(u.dir / 'install.cmd')])
        self.assertEqual(args[0][5:], [str(u.bundle), str(u.dir / 'staged' / 'GaragePro'), str(u.dir / 'previous'), '1'])
        self.assertTrue(kw['creationflags'] & 0x08000000)                          # no window
        raw = (u.dir / 'install.cmd').read_bytes()
        self.assertIn(b'\r\n', raw)
        self.assertNotIn(b'\r\r', raw)
        for word in (b'robocopy "%NEW%" "%APP%" /MIR', b'robocopy "%OLD%" "%APP%" /MIR', b'GaragePro.exe'):
            self.assertIn(word, raw)
        # nothing staged: nothing to install
        shutil.rmtree(u.dir / 'staged')
        self.assertFalse(u.install(relaunch=False))

    def test_a_zip_that_leaves_its_folder_is_refused(self):
        u = self.updater('1.0.0', flavour='windows-x64', bundle=self.folder())
        work = Path(tempfile.mkdtemp(dir=self.tmp))
        bad = work / 'bad.zip'
        with zipfile.ZipFile(bad, 'w') as z:
            z.writestr('GaragePro/GaragePro.exe', b'MZ')
            z.writestr('../../escape.txt', b'x')
        (work / 'out').mkdir()
        with self.assertRaises(U.UpdateError) as e:
            u._stage_windows('1.0.9', bad, work / 'out')
        self.assertEqual(e.exception.code, 'bad_package')
        self.assertFalse((work.parent / 'escape.txt').exists())
        self.assertIsNone(u.staged_version())

    def test_a_bad_windows_entry_never_stops_the_mac(self):
        m = json.loads((self.out / 'latest.json').read_text())
        m['downloads']['windows-x64']['name'] = 'evil.exe'
        data = json.dumps(m).encode()
        got = U.parse_manifest(data, ed25519.sign(SEED, data), KEY)
        self.assertNotIn('windows-x64', got['downloads'])
        self.assertEqual(set(got['files']), {'macos-arm64', 'macos-x86_64'})

