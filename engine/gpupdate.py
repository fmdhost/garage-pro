# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own updates, for the packaged Mac app (GaragePro.app) and, since Dec 2026, the Windows app. Save Garage's updater (updater.py) installs only
NotHGM's signed releases and is off in this fork; this one installs only Garage Pro's.

Where updates come from: the public repository fmdhost/garage-pro-releases, which CI (.github/workflows/tests.yml,
"publish") rewrites on every change to main with one release: latest.json, latest.json.sig, the app zips and the
source. A check is one plain GET of latest.json and its signature: no token, no cookies, nothing about the user, the
PS5 or the saves.

  latest.json   {"version": "1.0.57", "date": "…", "commit": "…", "notes": ["…"],
                 "files": {"macos-arm64": {"name": "GaragePro-1.0.57-macos-arm64.zip", "sha256": "…", "size": n}, …}}
  .sig          the Ed25519 signature of latest.json's exact bytes, by the key whose public half is PUBLIC_KEY (the
                private half is the repository secret GP_SIGNING_KEY, used only by CI)

A newer version for this Mac's CPU is downloaded (within SIZE_LIMIT), its SHA-256 checked against the signed list,
unpacked with ditto (which keeps the app's links, permissions and signature) into <data>/gp-update/staged, and its
Info.plist version checked. It then installs when Garage Pro quits, or straight away with Restart to update: a small
script waits for this process to end, moves the new app into place (the old one is put back if that fails) and, for
a restart, opens it. Nothing is installed from a source checkout, from an app macOS runs from a temporary copy (App
Translocation: move it to Applications first), or from a folder Garage Pro can't write to.

Windows (the GaragePro folder the zip unpacks to, with GaragePro.exe and _internal): the signed latest.json lists the
Windows zip under "downloads" with its SHA-256 and size. A newer one is downloaded and checked the same way, unpacked
(no path may leave the folder) into <data>/gp-update/staged/GaragePro and checked for GaragePro.exe and _internal. When
Garage Pro quits, or with Restart to update, install.cmd waits for this process to end, copies the installed folder to
<data>/gp-update/previous, mirrors the new one over it with robocopy (put back from the copy if that fails) and, for a
restart, starts it. The saves, sign-ins and settings are in %LOCALAPPDATA%/GaragePro, never in the app's folder, so an
update leaves them as they are; the folder keeps its path, so the Windows Firewall rule for GaragePro.exe still fits.
A folder Garage Pro can't write to (Program Files, a protected folder) only shows that an update is out.
"""
import hashlib
import json
import os
import plistlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import ed25519
import gpversion

REPO = 'fmdhost/garage-pro-releases'
BASE = 'https://raw.githubusercontent.com/%s/main/' % REPO
PAGE = 'https://fmdhost.github.io/garage-pro-releases/'     # the download page (GitHub Pages of REPO)
PUBLIC_KEY = bytes.fromhex('907e1c33dcb5a494fba5d9283f7f2a20432003335378deb6b1ec24e3eaf87471')
CHECK_EVERY = 3600                  # seconds between automatic checks (the page also checks when the last is 30 min old)
FIRST_CHECK = 8                     # seconds after start
MANIFEST_LIMIT = 64 << 10
SIZE_LIMIT = 200 << 20
USER_AGENT = 'GaragePro-update-check (+https://github.com/%s)' % REPO
NAME_RE = re.compile(r'GaragePro-(\d{1,6}\.\d{1,6}\.\d{1,9})-macos-(arm64|x86_64)\.zip')
WIN_NAME_RE = re.compile(r'GaragePro-(\d{1,6}\.\d{1,6}\.\d{1,9})-windows-x64\.zip')
SYSTEM = 'windows' if os.name == 'nt' else 'mac' if sys.platform == 'darwin' else 'other'   # tests set it


class UpdateError(Exception):
    def __init__(self, code, detail=''):
        super().__init__(code)
        self.code, self.detail = code, detail


def flavour():
    """'macos-arm64' or 'macos-x86_64' for this Mac; 'windows-x64' or 'linux-x64' (which only say an update is out, with
    the download page); else None."""
    m = platform.machine()
    if sys.platform.startswith('win'):
        return 'windows-x64' if m.lower() in ('amd64', 'x86_64') else None
    if sys.platform.startswith('linux'):
        return 'linux-x64' if m == 'x86_64' else None
    if sys.platform != 'darwin':
        return None
    return 'macos-' + ('arm64' if m in ('arm64', 'aarch64') else 'x86_64' if m in ('x86_64', 'AMD64') else m)


def app_bundle(executable=None):
    """The GaragePro.app this process runs from, or None (a source checkout, another system)."""
    if not getattr(sys, 'frozen', False) and executable is None:
        return None
    exe = Path(executable or sys.executable).resolve()
    for p in exe.parents:
        if p.suffix == '.app':
            return p
    return None


def app_dir(executable=None):
    """Windows: the GaragePro folder this process runs from (GaragePro.exe and _internal), or None."""
    if not getattr(sys, 'frozen', False) and executable is None:
        return None
    exe = Path(executable or sys.executable).resolve()
    return exe.parent if exe.name.lower() == 'garagepro.exe' and (exe.parent / '_internal').is_dir() else None



UNINST_KEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\GaragePro'      # installer/GaragePro.nsi


def sync_installed_version(version=None, executable=None):
    """Windows, installed with the setup: after the app updated itself in place, Apps & features still showed the setup's
    version. When the setup's entry points at the folder this copy runs from, its DisplayVersion becomes this version.
    True when it was changed; never raises."""
    if SYSTEM != 'windows':
        return False
    try:
        import winreg
        here = app_dir(executable)
        if here is None:
            return False
        version = version or gpversion.VERSION
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINST_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            where = winreg.QueryValueEx(k, 'InstallLocation')[0]
            if os.path.normcase(os.path.abspath(where)) != os.path.normcase(str(here)):
                return False
            try:
                if winreg.QueryValueEx(k, 'DisplayVersion')[0] == version:
                    return False
            except OSError:
                pass
            winreg.SetValueEx(k, 'DisplayVersion', 0, winreg.REG_SZ, version)
            return True
    except Exception:
        return False

def _can_write(d):
    """Whether files can be made in folder d. Tried, as Save Garage's updater does: on Windows os.access says yes for
    Program Files and for folders Controlled Folder Access guards."""
    try:
        fd, p = tempfile.mkstemp(prefix='.gp-write-test-', dir=str(d))
        os.close(fd)
        os.unlink(p)
        return True
    except OSError:
        return False


def why_not(bundle):
    """Why this copy can't install updates (None when it can)."""
    if SYSTEM == 'windows':
        if bundle is None:
            return 'source'
        return None if _can_write(bundle) and _can_write(bundle / '_internal') else 'read_only'
    if SYSTEM != 'mac' or bundle is None:
        return 'source'
    if '/AppTranslocation/' in str(bundle):
        return 'translocated'           # opened from Downloads without being moved: macOS runs a read-only copy
    if not (os.access(bundle.parent, os.W_OK) and os.access(bundle, os.W_OK)):
        return 'read_only'
    return None


def parse_manifest(data, sig, key=None):
    """The signed latest.json as a dict; bad_signature or bad_manifest."""
    if len(sig) != 64 or not ed25519.verify(PUBLIC_KEY if key is None else key, data, sig):
        raise UpdateError('bad_signature')
    try:
        m = json.loads(data.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        raise UpdateError('bad_manifest')
    if not isinstance(m, dict) or not gpversion.parse(m.get('version')) or not isinstance(m.get('files'), dict):
        raise UpdateError('bad_manifest')
    for k, f in m['files'].items():
        n = NAME_RE.fullmatch(f.get('name', '')) if isinstance(f, dict) else None
        if not n or n.group(1) != m['version'] or 'macos-' + n.group(2) != k \
                or not re.fullmatch(r'[0-9a-f]{64}', str(f.get('sha256', ''))) \
                or not isinstance(f.get('size'), int) or not 0 < f['size'] <= SIZE_LIMIT:
            raise UpdateError('bad_manifest', k)
    # the Windows zip: kept only when its entry is well formed (a bad one never stops the Mac's own update)
    dl = m.get('downloads') if isinstance(m.get('downloads'), dict) else {}
    w = dl.get('windows-x64')
    n = WIN_NAME_RE.fullmatch(w.get('name', '')) if isinstance(w, dict) and isinstance(w.get('name'), str) else None
    ok = n and n.group(1) == m['version'] and re.fullmatch(r'[0-9a-f]{64}', str(w.get('sha256', ''))) \
        and isinstance(w.get('size'), int) and 0 < w['size'] <= SIZE_LIMIT
    m['downloads'] = dict(dl, **{'windows-x64': w}) if ok else {k: v for k, v in dl.items() if k != 'windows-x64'}
    notes = m.get('notes') if isinstance(m.get('notes'), list) else []
    m['notes'] = [re.sub(r'[\x00-\x1f\x7f‎‏‪-‮⁦-⁩]', '', str(x))[:300] for x in notes[:30]]
    return m


def fetch(url, limit, out=None, progress=None, timeout=30):
    """GET url: its bytes, or written to the file out (returns its SHA-256). Refuses more than limit bytes.

    Through curl first, as Save Garage's own updater does (updater.Fetcher): the Mac app's Python has no CA
    certificates of its own, so urllib failed every HTTPS request there (CERTIFICATE_VERIFY_FAILED), and the page said
    "No connection" on a Mac that was online (18 Dec 2026). curl uses the system's certificates. Without curl (or its
    helper module), urllib as before."""
    try:
        import updater as _sg
        fetcher = _sg.Fetcher(user_agent=USER_AGENT)
    except Exception:
        fetcher = None
    if fetcher is not None:
        h, buf = hashlib.sha256(), []

        def sink(chunk):
            h.update(chunk)
            if out:
                out.write(chunk)
            else:
                buf.append(chunk)
        try:
            fetcher.get(url, limit, timeout, sink=sink, progress=progress)
        except _sg.UpdateError as e:
            if getattr(e, 'code', '') == 'too_large':
                raise UpdateError('too_big')
            raise OSError('curl: %s' % getattr(e, 'code', 'failed'))            # offline, like urllib's errors
        return h.hexdigest() if out else b''.join(buf)
    return _fetch_urllib(url, limit, out, progress, timeout)


def _fetch_urllib(url, limit, out=None, progress=None, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Cache-Control': 'no-cache'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 200:
            raise UpdateError('http_%d' % r.status)
        h, got, buf = hashlib.sha256(), 0, []
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            got += len(chunk)
            if got > limit:
                raise UpdateError('too_big')
            h.update(chunk)
            if out:
                out.write(chunk)
            else:
                buf.append(chunk)
            if progress:
                progress(got)
    return h.hexdigest() if out else b''.join(buf)


class Updater:
    def __init__(self, data_dir, current=None, bundle=None, base=None, key=None):
        self.dir = Path(data_dir) / 'gp-update'
        self.current = current or gpversion.VERSION
        self.bundle = bundle if bundle is not None else (app_dir() if SYSTEM == 'windows' else app_bundle())
        self.base = base or os.environ.get('GARAGE_PRO_UPDATE_BASE') or BASE
        self.key = key
        self.flavour = flavour()
        self.lock = threading.Lock()
        self.thread = None
        self.st = {'status': 'idle', 'latest': None, 'notes': [], 'error': None, 'progress': 0, 'total': 0,
                   'checked': None}
        self.auto = self._settings().get('auto', True)

    # -- settings: {"auto": true} in <data>/gp-update/settings.json
    def _settings(self):
        try:
            v = json.loads((self.dir / 'settings.json').read_text('utf-8'))
            return v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            return {}

    def set_auto(self, on):
        self.auto = bool(on)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / 'settings.json').write_text(json.dumps({'auto': self.auto}), 'utf-8')

    def public(self):
        with self.lock:
            s = dict(self.st)
        return dict(s, current=self.current, auto=self.auto, why=why_not(self.bundle), page=PAGE,
                    flavour=self.flavour)

    def _set(self, **kw):
        with self.lock:
            self.st.update(kw)

    # -- the check
    def check(self, download=None):
        """Look for a newer version; download it when allowed (download=None: when updates are automatic)."""
        self._set(status='checking', error=None)
        try:
            data = fetch(self.base + 'latest.json', MANIFEST_LIMIT)
            sig = fetch(self.base + 'latest.json.sig', 1024)
            m = parse_manifest(data, bytes.fromhex(sig.decode('ascii').strip()), self.key)
        except UpdateError as e:
            self._set(status='failed', error=e.code, checked=time.time())
            return self.public()
        except Exception as e:          # offline, DNS, TLS: try again at the next check
            self._set(status='offline', error=type(e).__name__, checked=time.time())
            return self.public()
        self._set(latest=m['version'], notes=m['notes'], checked=time.time())
        if not gpversion.newer(m['version'], self.current):
            self._set(status='current')
            return self.public()
        if self.staged_version() == m['version']:
            self._set(status='ready')
            return self.public()
        f = (m['downloads'].get('windows-x64') if SYSTEM == 'windows' and self.flavour == 'windows-x64'
             else m['files'].get(self.flavour or ''))
        if why_not(self.bundle) or not f:
            self._set(status='available')
            return self.public()
        if download is False or (download is None and not self.auto):
            self._set(status='available')
            return self.public()
        return self.download(m['version'], f)

    def download(self, version, f):
        self._set(status='downloading', progress=0, total=f['size'], error=None)
        work = self.dir / 'work'
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            z = work / f['name']
            with open(z, 'wb') as out:
                digest = fetch(self.base + f['name'], f['size'], out, lambda n: self._set(progress=n), timeout=60)
            if digest != f['sha256']:
                raise UpdateError('bad_hash')
            unpacked = work / 'unpacked'
            unpacked.mkdir()
            if SYSTEM == 'windows':
                return self._stage_windows(version, z, unpacked)
            r = subprocess.run(['/usr/bin/ditto', '-x', '-k', str(z), str(unpacked)], capture_output=True, timeout=300)
            if r.returncode != 0:
                raise UpdateError('unpack_failed', r.stderr.decode('utf-8', 'replace')[-200:])
            app = unpacked / 'GaragePro.app'
            with open(app / 'Contents' / 'Info.plist', 'rb') as fh:
                plist = plistlib.load(fh)
            if plist.get('CFBundleShortVersionString') != version or plist.get('CFBundleIdentifier') != 'io.github.fmdhost.garagepro':
                raise UpdateError('bad_package')
            staged = self.dir / 'staged'
            shutil.rmtree(staged, ignore_errors=True)
            staged.mkdir(parents=True)
            os.replace(app, staged / 'GaragePro.app')
            (staged / 'version.txt').write_text(version, 'utf-8')
            self._set(status='ready')
        except UpdateError as e:
            self._set(status='failed', error=e.code)
        except Exception as e:
            self._set(status='failed', error=type(e).__name__)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return self.public()

    def _stage_windows(self, version, z, unpacked):
        """Unpack the checked Windows zip and stage its GaragePro folder (called inside download's try)."""
        import zipfile
        root = unpacked.resolve()
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                target = (unpacked / info.filename).resolve()
                if info.filename.startswith(('/', '\\')) or (target != root and root not in target.parents):
                    raise UpdateError('bad_package', info.filename[:80])
            zf.extractall(unpacked)
        app = unpacked / 'GaragePro'
        if not (app / 'GaragePro.exe').is_file() or not (app / '_internal').is_dir():
            raise UpdateError('bad_package')
        staged = self.dir / 'staged'
        shutil.rmtree(staged, ignore_errors=True)
        staged.mkdir(parents=True)
        shutil.move(str(app), str(staged / 'GaragePro'))
        (staged / 'version.txt').write_text(version, 'utf-8')
        self._set(status='ready')
        return self.public()

    def staged_version(self):
        try:
            v = (self.dir / 'staged' / 'version.txt').read_text('utf-8').strip()
        except OSError:
            return None
        if SYSTEM == 'windows':
            return v if (self.dir / 'staged' / 'GaragePro' / 'GaragePro.exe').is_file() else None
        return v if (self.dir / 'staged' / 'GaragePro.app' / 'Contents' / 'Info.plist').is_file() else None

    # -- installing
    def install(self, relaunch):
        """Start the script that swaps the app once this process has ended; False when nothing is ready."""
        v = self.staged_version()
        if not v or not gpversion.newer(v, self.current) or why_not(self.bundle):
            return False
        if SYSTEM == 'windows':
            return self._install_windows(relaunch)
        new, app = self.dir / 'staged' / 'GaragePro.app', self.bundle
        script = self.dir / 'install.sh'
        script.write_text(INSTALL_SH, 'utf-8')
        log = open(self.dir / 'install.log', 'ab')
        subprocess.Popen(['/bin/bash', str(script), str(os.getpid()), str(app), str(new), '1' if relaunch else '0'],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, close_fds=True)
        return True

    def _install_windows(self, relaunch):
        """Start install.cmd, which waits for this process to end and mirrors the staged folder over this one."""
        script = self.dir / 'install.cmd'
        script.write_bytes(INSTALL_CMD.replace('\n', '\r\n').encode('ascii'))     # cmd wants CRLF; bytes: no second CR
        log = open(self.dir / 'install.log', 'ab')
        args = ['cmd.exe', '/d', '/c', str(script), str(os.getpid()), str(self.bundle), str(self.dir / 'staged' / 'GaragePro'),
                str(self.dir / 'previous'), '1' if relaunch else '0']
        flags = 0x08000000 | 0x00000200          # CREATE_NO_WINDOW, CREATE_NEW_PROCESS_GROUP: no window, not Ctrl+C'd with us
        try:
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True,
                             creationflags=flags | 0x01000000)       # CREATE_BREAKAWAY_FROM_JOB: outlives a job we're in
        except OSError:
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, creationflags=flags)
        return True

    # -- the background check
    def start(self):
        if self.thread or self.flavour is None:
            return
        self.thread = threading.Thread(target=self._loop, name='garagepro-updates', daemon=True)
        self.thread.start()

    def _loop(self):
        time.sleep(FIRST_CHECK)
        while True:
            try:
                self.check()
            except Exception:
                pass
            time.sleep(CHECK_EVERY)


# $1 the pid to wait for, $2 the installed app, $3 the new app, $4 1 to open it afterwards
INSTALL_SH = r'''#!/bin/bash
pid="$1"; app="$2"; new="$3"; relaunch="$4"
for i in $(seq 1 600); do kill -0 "$pid" 2>/dev/null || break; sleep 0.2; done
echo "$(date) installing $new over $app"
old="$app.gp-old"
rm -rf "$old"
if mv "$app" "$old"; then
  if mv "$new" "$app"; then
    rm -rf "$old"
    xattr -dr com.apple.quarantine "$app" 2>/dev/null
    echo "$(date) installed"
  else
    mv "$old" "$app"
    echo "$(date) could not move the new app in; the old one is back"
  fi
else
  echo "$(date) could not move the old app aside"
fi
[ "$relaunch" = 1 ] && open "$app"
exit 0
'''


# %1 the pid to wait for, %2 the installed GaragePro folder, %3 the new one, %4 a folder for a copy of the installed one,
# %5 1 to start it afterwards. robocopy (in every Windows since Vista) mirrors folders on any drive and retries files
# antivirus holds for a moment; exit codes 8 and up are failures. ping is the wait: timeout needs a console's input.
INSTALL_CMD = r"""@echo off
setlocal
set "PID=%~1"
set "APP=%~2"
set "NEW=%~3"
set "OLD=%~4"
set "RELAUNCH=%~5"
set /a N=0
:wait
tasklist /FI "PID eq %PID%" /NH 2>nul | find "%PID%" >nul
if errorlevel 1 goto gone
set /a N+=1
if %N% geq 300 goto gone
ping -n 2 127.0.0.1 >nul
goto wait
:gone
ping -n 2 127.0.0.1 >nul
echo %DATE% %TIME% installing "%NEW%" over "%APP%"
robocopy "%APP%" "%OLD%" /MIR /R:3 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto nobackup
robocopy "%NEW%" "%APP%" /MIR /R:20 /W:1 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto restore
echo %DATE% %TIME% installed
rmdir /s /q "%NEW%" 2>nul
del /q "%NEW%\..\version.txt" 2>nul
rmdir /s /q "%OLD%" 2>nul
goto launch
:restore
echo %DATE% %TIME% could not copy the new version in; putting the installed one back
robocopy "%OLD%" "%APP%" /MIR /R:20 /W:1 /NFL /NDL /NJH /NJS /NP >nul
rmdir /s /q "%OLD%" 2>nul
goto launch
:nobackup
echo %DATE% %TIME% could not copy the installed version aside; nothing changed
:launch
rem gp-ebadf: the new version starts with no handle of this script's log as its output (<nul >nul)
if "%RELAUNCH%"=="1" start "" "%APP%\GaragePro.exe" <nul >nul 2>nul
exit /b 0
"""
