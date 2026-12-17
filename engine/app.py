# Save Garage - Copyright (C) 2026 CoreyLyu76 (gta6-save-editor) and NotHGM - GNU GPL v3; NotHGM's parts also carry
# the additional terms in NOTICE. See LICENSE.
"""Save Garage local service. The web UI only talks to the /api endpoints here; see docs/API.md."""
import atexit, errno, json, os, sys, subprocess, threading, time, shutil, struct, zipfile, sqlite3, mimetypes, re, traceback, ipaddress, math, secrets, hashlib, queue, filecmp, tempfile
from contextlib import closing
from functools import lru_cache
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote, unquote
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import money, garlic, garlicstats, savedit, updater, slotreuse, savetimes, gtatitles, drafts, slotnotes
import removedsaves
import poolrouting
import winpath
import saveline
import winfirewall
import stdfds
import sendtool
import privports
import models3d
import pagecheck
import assetgrant
import keepawake


def _include(name):
    """Garage Pro: run engine/<name>.py here, in this module's own namespace, as if its lines stood where the call is.
    Sections of this file moved there word for word (scripts/split_app_block.py); every name they define is still
    app.<name>, and they see this module's globals as before. The code is taken through the import system's loader, so
    a packaged build (each build script names the module with --hidden-import) runs its compiled copy."""
    import importlib.util
    spec = importlib.util.find_spec(name)
    code = spec.loader.get_code(name) if spec is not None and spec.loader is not None else None
    if code is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
        with open(path, encoding='utf-8') as f:
            code = compile(f.read(), path, 'exec')
    exec(code, globals())


MAX_RECOVERY = 32 * 1024 * 1024
# secapp-160: the largest request body taken at all (the biggest upload is encsave.MAX_UPLOAD, 192 MiB), and the largest
# JSON one, so a request can't have the engine hold any number of bytes or wait for a body that has no length
MAX_BODY = 256 * 1024 * 1024
MAX_JSON_BODY = 64 * 1024 * 1024

FROZEN = getattr(sys, 'frozen', False)
# Desktop mode (packaged builds, or the portable launchers set SAVEGARAGE_DESKTOP=1): per-user data folder,
# a Quit button in the UI and an automatic exit when the page has been closed for a while.
DESKTOP = FROZEN or os.environ.get('SAVEGARAGE_DESKTOP') == '1'
ROOT = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)
VENDOR, UI = ROOT / 'vendor', ROOT / 'ui'
MAC = sys.platform == 'darwin'
# A packaged build runs from a read-only folder, so runtime data goes to the user's folder.
if MAC:
    APP_SUPPORT = Path.home() / 'Library' / 'Application Support'
elif os.name == 'nt':
    APP_SUPPORT = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
else:
    APP_SUPPORT = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
# Garage Pro: its own data folder, so it never shares sign-ins, downloads or settings with an installed Save Garage
DATA = APP_SUPPORT / 'GaragePro' if DESKTOP else ROOT / 'data'
# A host that keeps its data elsewhere names the folder itself (Save Garage for Android and for iPhone: the app's own
# storage). The mobile settings below all do nothing unless they are set; a computer sets none of them.
if os.environ.get('SAVEGARAGE_DATA'):
    DATA = Path(os.environ['SAVEGARAGE_DATA'])
# GarlicTransfer (Electron) user-data folder, used to reuse a pairing it already made.
if MAC:
    GT_DIR = Path.home() / 'Library' / 'Application Support' / 'garlic-transfer'
elif os.name == 'nt':
    GT_DIR = Path(os.environ.get('APPDATA', '')) / 'garlic-transfer'
else:
    GT_DIR = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'garlic-transfer'
VERSION = '1.62.0'
# the 3D models' grant (engine/assetgrant.py, 1.57.0): asked of savegarage.dev's relay when the page first wants them
ASSET_GRANTS = assetgrant.Grants(version=VERSION)
# The ports the PS5's Data Transfer is offered when it pairs and when a save is sent back: TCP 1004 (control), TCP 1005
# (data) and UDP 1006 (its search), unless SAVEGARAGE_DT_PORT, SAVEGARAGE_DT_DATA_PORT and SAVEGARAGE_DT_DISCOVERY_PORT
# say otherwise. Save Garage for Android can't listen below 1024 and names ports above it (the iPhone app can, and keeps
# the defaults). The PS5 is told the control port in the discovery answer (host-request-port); the data port and the
# PS5's own search port aren't in any answer, so whether a PS5 follows other ports is what the Android prototype has to
# find out (dev_scratch/research/nopc).
DT_PORTS = {k: int(os.environ.get(v, d)) for k, v, d in (('command', 'SAVEGARAGE_DT_PORT', '1004'),
                                                          ('data', 'SAVEGARAGE_DT_DATA_PORT', '1005'),
                                                          ('discovery', 'SAVEGARAGE_DT_DISCOVERY_PORT', '1006'))}
# The PS5 searches on UDP 1006 only, so a listener on another port never hears it: then the pairing and the send-back
# announce themselves to the console instead (as on a Mac, where the search often doesn't arrive over Wi-Fi).
DT_ANNOUNCE = MAC or DT_PORTS['discovery'] != 1006 or os.environ.get('SAVEGARAGE_DT_ANNOUNCE') == '1'
# Windows (GitHub #333): on some PCs the PS5's search broadcast never arrives (sharing on, a Private network, firewall
# rules in place, VMware's adapters off) while a send from WSL on the same PC works. "Let Save Garage reach out to the
# PS5" (Experimental, off by default, config.json "reachOut": true, reach_out_after()): the pairing and the send-back
# listen for the search as before and announce themselves to the console, as a Mac's send-back does, only when no
# search has arrived DT_ANNOUNCE_AFTER seconds after they start. The answers go to the console picked from the discovery
# answers (console_answer), by the route toward it. Off by default in 1.60.0: not tested on a PS5 from Windows yet, and
# each announcement is a datagram to every port the PS5 may search from, every other second, which a security suite or
# a router may take for a port scan. A Mac, a phone and Linux are as before (DT_ANNOUNCE_AFTER 0: no switch).
DT_ANNOUNCE_AFTER = 10 if os.name == 'nt' and not DT_ANNOUNCE else 0
REACH_OUT_SETTING = 'reachOut'
# oldmacports-161 (GitHub #374): a Mac older than 10.14, where only root may bind the PS5's ports (1004 to 1006), and
# Save Garage isn't root: the pairing's and the send-back's permission cards say so (state.oldMacPorts)
OLD_MAC_PORTS = privports.old_mac_ports()
# The data address a send-back gives the PS5, pinned (SAVEGARAGE_DT_ADVERTISE, an IPv4 or IPv6 literal: a LAN helper or a
# relay in front of a phone, dev_scratch/research/nopc/04). Unset: dt_source finds this device's own address, as always.
DT_ADVERTISE = os.environ.get('SAVEGARAGE_DT_ADVERTISE', '').strip()
try:
    DT_ADVERTISE = str(ipaddress.ip_address(DT_ADVERTISE)) if DT_ADVERTISE else ''
except ValueError:
    print('SAVEGARAGE_DT_ADVERTISE is not an IP address, ignored: %r' % DT_ADVERTISE, flush=True)
    DT_ADVERTISE = ''
# A phone: this device's addresses come from getifaddrs() (engine/netifs.py), because the host name resolves only to
# loopback there, there is no ifconfig to run and no psutil. SAVEGARAGE_NETIFS=1 asks for it (the Android app, whose
# Python says 'linux'); Python 3.13+ on Android or iOS says so itself. The send-back tool reads the same setting.
NETIFS = os.environ.get('SAVEGARAGE_NETIFS') == '1' or sys.platform in ('android', 'ios')
# Garage Pro: the packaged app listens on 7284, so it never finds an installed Save Garage on 7283 and opens that page
# as if it were its own (already_running). A source run keeps 7283, as before.
PORT =int(os.environ.get('SAVEGARAGE_PORT', '7284' if DESKTOP else '7283'))     # 7283 spells SAVE on a phone keypad
# The UI listens on this computer only unless SAVEGARAGE_HOST says otherwise. SAVEGARAGE_ALLOW lists the client
# networks that may use the UI and API (default: this computer). The Host and Origin checks below also accept
# the SAVEGARAGE_HOST address.
BIND = os.environ.get('SAVEGARAGE_HOST', '127.0.0.1')
ALLOW_NETS = [ipaddress.ip_network(n.strip(), strict=False) for n in os.environ.get('SAVEGARAGE_ALLOW', '127.0.0.0/8').split(',') if n.strip()]
OK_HOSTS = ['127.0.0.1', 'localhost'] + ([BIND] if BIND not in ('', '0.0.0.0', '127.0.0.1', 'localhost') else [])
# The desktop apps start the engine on a random port with a session token in SAVEGARAGE_TOKEN. Every request must then
# carry it: the app's own calls as the X-SaveGarage-Token header, the page as the cookie that GET /?sg_token=<token>
# sets (in the app's window or in the default browser). Other users of this computer, and programs that weren't given
# the token, get 403. Without SAVEGARAGE_TOKEN nothing changes.
TOKEN = os.environ.get('SAVEGARAGE_TOKEN', '')
if TOKEN and not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', TOKEN):
    raise SystemExit('SAVEGARAGE_TOKEN must be 32 to 128 letters, digits, - or _')
COOKIE = 'sg_session_%d' % PORT                 # one per port: a browser sends 127.0.0.1's cookies to every port
# the desktop app that started this engine, "<platform>/<version>" (state.shell), else ''
SHELL = os.environ.get('SAVEGARAGE_SHELL', '')
SHELL = SHELL if re.fullmatch(r'[a-z][a-z-]{0,15}/[0-9][0-9.]{0,15}', SHELL) else ''
# what a browser without the session cookie gets for a page: an old tab of a desktop app's session, or a copied address
CLOSED_PAGE = ('<!doctype html><meta charset="utf-8"><meta name="color-scheme" content="dark"><title>Garage Pro</title>'
               '<body style="font:16px system-ui,sans-serif;background:#100f27;color:#f8f0e8;margin:3em">'
               '<h1>This Garage Pro page has closed</h1><p>Open Garage Pro again from its app.</p></body>').encode('utf-8')
# the page's own file types, named here rather than by the system's MIME table (Windows can map .js to text/plain, which
# a module script with nosniff refuses)
STATIC_TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
                '.svg': 'image/svg+xml', '.webp': 'image/webp', '.png': 'image/png', '.woff2': 'font/woff2',
                '.gz': 'application/octet-stream'}


# DEVELOPMENT ONLY, off unless set: SAVEGARAGE_MAP_ART_DIR=<folder> serves a staged copy of the Leonida map art (the
# folder holding tiles/manifest.json and sat/meta.json, as the Save Garage assets site has them under map/) at /mapart/
# from this server, and /api/models3d names it (mapArt), so the Teleport tab's map uses it in place of the assets
# address; the page's policy stays 'self'. Without the variable, /mapart/ is a 404 like any unknown path.
MAP_ART_DIR = Path(os.environ['SAVEGARAGE_MAP_ART_DIR']).resolve() if os.environ.get('SAVEGARAGE_MAP_ART_DIR') else None
MAP_ART_TYPES = {'.json': 'application/json', '.glb': 'model/gltf-binary', '.webp': 'image/webp', '.jpg': 'image/jpeg',
                 '.jpeg': 'image/jpeg', '.png': 'image/png', '.bin': 'application/octet-stream', '.gz': 'application/octet-stream'}

GTA_TITLES = list(gtatitles.KNOWN)      # GTA VI title IDs (regions); PPSA29660: GarlicSaves treats it as GTA VI too
# the World tab's edits: world.py (time, health, armour), player.py (each character and the relationship), levels.py
# (strength, cardio and focus), growth.py (the four capacity bars), fog.py (the map), and teleport.py (where the player
# loads in, the Teleport tab) while savedit.TELEPORT is on (held back from 1.49.0, on in 1.50.0); 1.55.0: radio.py (story-gated
# radio tracks turned on) and phonecontacts.py (phone contacts put back or added), both experimental; 1.57.0: newsapp.py
# (news articles marked read), experimental
WORLD_KEYS = ('time', 'health', 'armour', 'lucia', 'jason', 'relationship', 'relationshipForce', 'levels', 'growth',
              'fog', 'radio', 'contacts', 'news') + (('teleport',) if savedit.TELEPORT else ())
NOWIN = 0x08000000 if os.name == 'nt' else 0
PY = sys.executable
# Process-free mode (SAVEGARAGE_INPROC=1): the PS5 tools run as threads in this process (engine/inproc.py), for a host
# that can't start a process (Save Garage for iPhone; the Android app may use it too, instead of its launcher). Off
# unless set, and then nothing below changes: py_cmd's command lines go to inproc instead of a new process.
INPROC = os.environ.get('SAVEGARAGE_INPROC') == '1'
if INPROC:
    import inproc
    inproc.install()
    PY = inproc.PYTHON
# the program Windows Firewall rules have to name: this process's own image, which is the one that listens (under a
# venv or the Microsoft Store Python, PY is a launcher for another python.exe; winfirewall.this_program, 1.57.0)
FW_PROGRAM = PY if INPROC else winfirewall.this_program()
LAST_SEEN ={'t': time.time()}


def py_cmd(mod, *args):
    """Run a module in a subprocess: through main.py from source, through the executable itself when packaged."""
    head = [PY, '--mod'] if FROZEN else [PY, '-u', str(ROOT / 'engine' / 'main.py'), '--mod']
    return head + [mod, *map(str, args)]
LOCK = threading.RLock()

CFG = {}
try:
    CFG = json.loads((DATA / 'config.json').read_text('utf-8'))
except Exception:
    pass
if not isinstance(CFG, dict):
    CFG = {}

# The GarlicSaves sign-in. GarlicSaves authorises each installation with the user's own account (garlic.Garlic.sign_in,
# docs/API.md). The worker key it gives is kept with the installation ID and the username in config.json in the data
# folder, as "garlicSaves", in a file only its owner can read (mode 600), and is sent nowhere but GarlicSaves: never to
# the page, the job log or an error. The update install and rollback (bootstrap.py) never touch the data folder's
# config.json. A key in SAVEGARAGE_DEV_WORKER_KEY, for development and tests only, takes the stored key's place.
SIGNED_IN = 'garlicSaves'                                   # its entry in config.json
DEV_KEY = os.environ.get(garlic.DEV_KEY_ENV) if garlic.valid_key(os.environ.get(garlic.DEV_KEY_ENV)) else None


# 1.59.3 (GitHub #348): the last thing GarlicSaves said of the account's Priority (the account check's answer, or the
# sign-in's) is kept with the sign-in, as its "priority" entry: {"supporter": true | false, "supporterUntil": Unix
# seconds | null, "checkedAt": Unix seconds, "username": the stored sign-in's username}. No key and nothing else of the
# answer. It stands for the account while GarlicSaves gives no answer (a check that hangs, a restart before the next
# one): "supporter" true until "supporterUntil" when it has one, otherwise (and for false) for PRIORITY_KEEP_FOR after
# "checkedAt". A fresh answer replaces it; a sign-out, a new sign-in or an answer naming another account drops it.
PRIORITY_KEPT = 'priority'                                  # its entry within SIGNED_IN's
PRIORITY_KEEP_FOR = 7 * 86400
PRIORITY_SKEW = 300             # seconds a "checkedAt" may be ahead of this computer's clock (beyond: not used)


def kept_priority(v):
    """A "priority" entry (PRIORITY_KEPT) read back, checked: {'supporter', 'until', 'at', 'username'}, or None."""
    if not isinstance(v, dict) or not isinstance(v.get('supporter'), bool):
        return None
    at, until = v.get('checkedAt'), v.get('supporterUntil')
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 1e8 < x < 1e11
    if not num(at) or not (until is None or num(until)):
        return None
    return {'supporter': v['supporter'], 'until': float(until) if until is not None and v['supporter'] else None,
            'at': float(at), 'username': garlic.clean_username(v.get('username'))}


def priority_entry(prio, until, username, now=None):
    """The "priority" entry to store for what GarlicSaves just said (PRIORITY_KEPT), or None when it didn't say."""
    if not isinstance(prio, bool):
        return None
    until = until if prio and isinstance(until, (int, float)) and not isinstance(until, bool) else None
    return {'supporter': prio, 'supporterUntil': int(until) if until is not None else None,
            'checkedAt': int(time.time() if now is None else now), 'username': username or ''}


def remembered_priority(a, now=None):
    """The kept Priority of the stored sign-in a while it still stands (see PRIORITY_KEPT): {'supporter', 'until', 'at',
    'username'}, or None (none kept, kept for another account, ended, too old, or from a clock ahead of this one)."""
    k = (a or {}).get('kept')
    if not k or k['username'] != ((a or {}).get('username') or ''):
        return None
    now = time.time() if now is None else now
    if k['at'] > now + PRIORITY_SKEW:
        return None
    if k['supporter'] and k['until'] is not None:
        return k if k['until'] > now else None
    return k if now - k['at'] <= PRIORITY_KEEP_FOR else None


def stored_signin(cfg):
    """The sign-in config.json holds, checked: {'key', 'installation', 'username', 'kept'} ('kept': its remembered
    Priority, kept_priority, or None), or None."""
    a = cfg.get(SIGNED_IN) if isinstance(cfg, dict) else None
    if not isinstance(a, dict) or not garlic.valid_key(a.get('workerKey')):
        return None
    inst = a.get('installationId')
    return {'key': a['workerKey'], 'installation': inst if isinstance(inst, str) and garlic.INSTALL_RE.fullmatch(inst) else '',
            'username': garlic.clean_username(a.get('username')), 'kept': kept_priority(a.get(PRIORITY_KEPT))}


ACCOUNT = {'signin': stored_signin(CFG)}                     # the stored sign-in, or None
G = garlic.Garlic(CFG.get('serverUrl'), DEV_KEY or (ACCOUNT['signin'] or {}).get('key'), CFG.get('proxy'),
                  install_id=None if DEV_KEY else (ACCOUNT['signin'] or {}).get('installation'))
G.user_agent = garlic.user_agent(VERSION)                   # GitHub #190: Save Garage's own, not curl's
G.priority = lambda: account_priority()       # 1.59.2: the account's Priority (GitHub #344), for the line and Show details
# 1.59.0: GarlicSaves' public stats for the page's waiting lines and GarlicSaves problem cards (GET /api/garlic/stats),
# asked through G's curl, cached and backed off (engine/garlicstats.py); never asked by a job
GARLIC_STATS = garlicstats.Stats(lambda: G)


def garlic_route():
    """How usable GarlicSaves is for this sign-in now, by its public stats (GARLIC_STATS, cached 30 s) and the account's
    Priority (account_priority): 'open' (workers online, free queue open), 'priority' (1.60.0, GitHub #344: workers
    online and the account has Priority, so the free queue doesn't hold its jobs), 'workers' (workers online, the free
    queue closed or paused, and the account check got no answer, so Priority isn't known), or None. FailoverGarlic asks
    it, in the background, only while a save job waits on a busy backup service, to give GarlicSaves the job again."""
    d = GARLIC_STATS.get()
    if not d.get('ok') or not (d.get('workers') or 0) > 0:
        return None
    if d.get('closed') is False and not d.get('cooldown'):
        return 'open'
    prio = account_priority()
    return 'priority' if prio is True else 'workers' if prio is None else None


def garlic_usable():
    """1.59.1: whether GarlicSaves clearly takes jobs now (garlic_route 'open', or 1.60.0 'priority'). The key relay
    asks it before asking a busy relay console as a hedge."""
    return garlic_route() in ('open', 'priority')

# GitHub #253, waiting in GarlicSaves' queue: when GarlicSaves is overloaded, a key request, a decrypt or an encrypt keeps
# its place in GarlicSaves' queue (the same job, checked until it is done) instead of failing after a few seconds, and a
# download whose PS5 gave up on slow keys tries again by itself. config.json "queueWait": the most minutes to wait,
# 0 for off (the waits before 1.57.0), null for no limit; QUEUE_WAIT_DEFAULT when it isn't set. garlic.Garlic.queue_wait.
# nolimit-161: the default is no limit (it was 30 minutes, QUEUE_WAIT_OLD_DEFAULT). While GarlicSaves' free queue is
# closed a save can wait longer than that, and 1.61.0 keeps the computer awake while it waits (engine/keepawake.py).
# Before 1.61.0 picking 30 minutes left "queueWait" out of config.json, the same as never picking, so a config.json
# without it now reads as no limit (the old default, never told apart from an explicit 30). From 1.61.0 every choice
# made in the app is written, 30 and no limit included, so "queueWait" being there is the mark of a choice and is kept.
QUEUE_SETTING = 'queueWait'
QUEUE_WAIT_DEFAULT = None
QUEUE_WAIT_OLD_DEFAULT = 30
QUEUE_WAIT_MAX = 24 * 60


def queue_wait_minutes():
    """The most minutes Save Garage waits in GarlicSaves' queue: 0 (off), None (no limit) or 1 to QUEUE_WAIT_MAX."""
    if QUEUE_SETTING not in CFG:
        return QUEUE_WAIT_DEFAULT
    v = CFG.get(QUEUE_SETTING)
    if v is None:
        return None
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= QUEUE_WAIT_MAX:
        return v
    return QUEUE_WAIT_DEFAULT


def apply_queue_wait():
    """Give GarlicSaves' client the queue-wait setting (garlic.Garlic.queue_wait: seconds, 0 off, None no limit)."""
    m = queue_wait_minutes()
    G.queue_wait = None if m is None else m * 60


def queue_state():
    """state.queueWait for the page (docs/API.md): {'on', 'minutes' (None: no limit), 'default' (None: no limit)}."""
    m = queue_wait_minutes()
    return {'on': m != 0, 'minutes': m, 'default': QUEUE_WAIT_DEFAULT}


def set_queue_wait(body):
    """POST /api/queue/settings: {"minutes": 0 (off) | 1 to QUEUE_WAIT_MAX | null (no limit)}. Always written to
    config.json (nolimit-161), the default too, so a choice stays the player's if the default changes again."""
    if 'minutes' not in body:
        raise ValueError('minutes must be given')
    m = body.get('minutes')
    if m is not None and (not isinstance(m, int) or isinstance(m, bool) or not 0 <= m <= QUEUE_WAIT_MAX):
        raise ValueError('minutes must be a whole number from 0 to %d, or null' % QUEUE_WAIT_MAX)
    save_config(**{QUEUE_SETTING: m})
    apply_queue_wait()
    return queue_state()


apply_queue_wait()


def _codec_keys():
    """The GTA VI save keys (data/xbox/keys.json, as the Xbox import feature stores them) the local worker needs for the
    ASAV<->JSAV codec, so it can do the whole save crypto on this computer, or None when they aren't there."""
    try:
        import xboxsave
        return xboxsave.parse_keys((DATA / 'xbox' / 'keys.json').read_bytes())
    except Exception:
        return None


# The user's own worker (1.56.0, GitHub #200): GarlicTransfer's save helper on the user's own jailbroken PS5
# (engine/localworker.py), set on the Sign in step and kept in config.json as
#     "worker": {"mode": "local", "host": "<address>", "keyPort": 9022, "jobPort": 9023, "use": "first" | "busy"}
# The order the services are asked in:
#   "use": "first"  the user's worker, then GarlicSaves, then Save Garage's relay at savegarage.dev (keys, and the backup
#                   service for the save crypto) while the backup switch is on. GarlicSaves (and the relay behind it)
#                   only steps in when the worker fails or times out.
#   "use": "busy"   GarlicSaves, then the user's worker in the relay's place, as before 1.56.0 (and what a setting
#   (or none)       without "use" means): the relay isn't used.
#   no worker       GarlicSaves, then the relay, exactly as before.
# Without a GarlicSaves sign-in the user's worker is asked first either way (nothing else could do the job). It does the
# save crypto only in an official build with the codec keys (_codec_keys); otherwise it gives the transfer keys only,
# and decrypt and encrypt stay with GarlicSaves. The backends are built by build_backends() as Save Garage starts, and
# again when the setting changes (apply_worker_setting): no restart is needed.
OWN_STATS = {'keys': 0, 'decrypt': 0, 'encrypt': 0, 'resign': 0}      # what the user's worker has done since start
OWN_CHECK = {'result': None, 'at': None, 'setting': None}          # its last Test connection or key check


def _own_worker():
    """The user's own worker config.json asks for and how to use it: (localworker.LocalWorker, 'first' or 'busy'), or
    (None, None) without one."""
    w = CFG.get('worker') if isinstance(CFG, dict) else None
    if isinstance(w, dict) and w.get('host'):
        try:
            import localworker, relayworker
            keys = _codec_keys() if relayworker.load_token() else None      # the codec only in official builds
            return (localworker.LocalWorker(w['host'], w.get('keyPort', localworker.KEY_PORT),
                                            w.get('jobPort', localworker.JOB_PORT), keys=keys), localworker.use_of(w))
        except Exception:
            return None, None
    return None, None


def _relay_keys():
    """Save Garage's own key relay at savegarage.dev when this is an official build (it carries a signing token; a
    source build or fork has none and gets None). Keys only: nothing of a save ever goes to it."""
    try:
        import relayworker
        r = relayworker.RelayWorker(version=VERSION)
        return r if r.available() else None
    except Exception:
        return None


def _failover_backend(own=None, use=None):
    """The backend that steps in for the transfer keys when GarlicSaves is rate limited, busy or too slow (the key
    relay's `local`): the user's own worker when it is used only then ("busy"), else Save Garage's own relay
    (_relay_keys). GarlicSaves stays primary; this only steps in. With the user's worker asked first ("first") the
    relay is what steps in for GarlicSaves behind it. own, use: _own_worker()'s, read from config.json when not given."""
    if own is None and use is None:
        w = CFG.get('worker') if isinstance(CFG, dict) else None
        if isinstance(w, dict) and w.get('host'):
            own, use = _own_worker()
            if own is None:
                return None
    if own is not None and use != 'first':
        return own
    return _relay_keys()


def _backup_service(use=None):
    """Save Garage's backup service for the save crypto (relayworker.RelayCrypto, savegarage.dev's relay running the job
    on the maintainer's worker console): only in an official build (it carries the relay token), and only when the user
    has no worker of their own in config.json, or asks theirs first ("use": "first"; the backup is then GarlicSaves'
    fallback behind it). It needs a GarlicSaves sign-in and only runs while backup_on(). None otherwise."""
    w = CFG.get('worker') if isinstance(CFG, dict) else None
    if isinstance(w, dict) and w.get('host'):
        import localworker
        if (use or localworker.use_of(w)) != 'first':
            return None
    try:
        import relayworker
        b = relayworker.RelayCrypto(version=VERSION)
        return b if b.available() else None
    except Exception:
        return None


def backup_on():
    """Whether the user lets the backup service step in (config.json "backupService", on unless set to false)."""
    return CFG.get(BACKUP_SETTING, True) is not False


BACKUP_SETTING = 'backupService'                            # its entry in config.json: false switches the backup off


def _garlic_side():
    """W's GarlicSaves side: W, or with the user's own worker in front of it (FailoverGarlic.first), what it falls
    back to. Its .fallback is the save-crypto fallback actually behind GarlicSaves (the own console, the maintainer
    backup, or the ordered poolrouting.CryptChain when the pool is folded in)."""
    return W.fallback if isinstance(W, garlic.FailoverGarlic) and W.first else W


# ---------------- the volunteer PS5 pool, consent and per-install token (ps5-pool/01, 03; ps5-crypto/05 step C) ----
# The pool routes a key or save job to a VOLUNTEER's jailbroken console, not the maintainer's one box. For a save that is
# a materially different privacy fact (a community member's console sees the save and its PSN account ID, in memory
# only, not stored or logged), so the client sends to the pool only with the player's explicit consent. Keys
# (ppr_derive) send no save, so they take a lighter, separate consent. Both are OFF by default and separate from the
# backup switch. The two gates below are the exact, testable rule the routing (poolrouting) enforces.
POOL_SETTING = 'pool'                                      # config.json {"keys": bool, "crypt": bool}, both default false


def _pool_cfg():
    p = CFG.get(POOL_SETTING) if isinstance(CFG, dict) else None
    return p if isinstance(p, dict) else {}


def pool_keys_allowed():
    """Whether the player opted the pool in for transfer keys (ppr_derive): the lighter consent, because a key request
    is the 32-byte handshake only and carries no save, account ID or sign-in. Off by default."""
    return _pool_cfg().get('keys') is True


def pool_crypt_allowed():
    """Whether the player opted the pool in for the save crypto (decrypt, encrypt, resign): the explicit consent,
    because the save and its PSN account ID are decrypted/encrypted on a volunteer's console, held in memory only. Off
    by default, and never implied by the keys consent or the backup switch."""
    return _pool_cfg().get('crypt') is True


def _token_provider():
    """The per-install token provider (installtoken): the shared release token (relay.token) is its bootstrap
    credential, and a per-install token, once enrolled, signs pool and relay requests instead (migration keeps old
    builds and today's relay working). None when installtoken can't be loaded."""
    try:
        import relayworker, installtoken
        return installtoken.TokenProvider(relayworker.load_token(), DATA)
    except Exception:
        return None


TOKEN_PROVIDER = _token_provider()


def _pool_keys_service():
    """PoolWorker for transfer keys through the pool, in an official build (it signs with the per-install token, or the
    shared token until enrolled). None for a source build or fork (no token)."""
    if TOKEN_PROVIDER is None or not TOKEN_PROVIDER.available():
        return None
    try:
        import relayworker
        p = relayworker.PoolWorker(version=VERSION, signer=TOKEN_PROVIDER.signer())
        return p if p.available() else None
    except Exception:
        return None


def _pool_crypt_service():
    """PoolCrypto for the save crypto through the pool, in an official build. None otherwise."""
    if TOKEN_PROVIDER is None or not TOKEN_PROVIDER.available():
        return None
    try:
        import relayworker
        p = relayworker.PoolCrypto(version=VERSION, signer=TOKEN_PROVIDER.signer())
        return p if p.available() else None
    except Exception:
        return None


POOL_KEYS = _pool_keys_service()
POOL_CRYPT = _pool_crypt_service()


def crypto_failover(op, phase, error):
    """FailoverGarlic's notify: a line in the job log each time the fallback steps in for GarlicSaves, and, when it is
    Save Garage's backup service, the step marked in state.job.backup so the page can say so (state.job.worker when it
    is the user's own worker). No save content: the operation, the reason GarlicSaves gave (its type and HTTP status)
    and the fallback's error text, scrubbed by log. When more than one off-device fallback is in play (the pool as well
    as the maintainer backup), the fallback is a poolrouting.CryptChain and its SERVICE names whichever member is
    working now, so a community console in the pool reads as such in the job log and in state.job.backup (backupBy)."""
    fallback = getattr(_garlic_side(), 'fallback', None)
    service = getattr(fallback, 'SERVICE', 'the worker')
    refused = error.error if isinstance(error, garlic.ResultRefused) else None
    if phase in ('start', 'back') and offdevice_service(service):
        with LOCK:                              # 1.60.0: once a job, what is known of the account's Priority (#342)
            said = JOB.get('accountSaid')
            JOB['accountSaid'] = True
        if not said:
            log(account_line())
    if phase == 'start' and isinstance(refused, DamagedCopy):
        log('GarlicSaves sent back a damaged copy (%s), so %s is decrypting it' % (refused, service))
    elif phase == 'start' and refused is not None:
        log("GarlicSaves sent back a result that failed Save Garage's check, so %s is doing the %s" % (service, op))
    elif phase == 'start' and isinstance(error, garlic.FreeWait):      # 1.59.4: the backup again, in a free wait
        log('Trying %s again for this %s (%s)' % (service, op, error))
    elif phase == 'start' and isinstance(error, garlic.QueueBusy):
        log("GarlicSaves hasn't finished this %s yet (%s), so %s is trying it too; the first good result is used, and "
            "only that one" % (op, error, service))
    elif phase == 'start':
        log("GarlicSaves couldn't %s this save (%s), so %s is doing it" % (op, garlic_why(error), service))
    elif phase in ('wait', 'again', 'park', 'unreachable'):    # 1.59.4: a free wait starts; GarlicSaves asked again, or
        # not for now; 1.61.0: the backup's web server answered with its own error, tried again after a growing gap
        log('%s (%s)' % (str(error)[:1].upper() + str(error)[1:], op))
    elif phase == 'held':                       # 1.59.4: GarlicSaves' try in a free wait ended without the job
        log("GarlicSaves couldn't take this %s yet (%s), so Save Garage keeps waiting" % (op, garlic_why(error)))
    elif phase == 'busy':                       # 1.59.4: the backup busy again in a free wait
        # 1.62.0: the gap grows while it stays busy (garlic.FailoverGarlic.BACKUP_CAP); the race notes it on the error
        again = getattr(error, 'again_in', None)
        log('%s is busy too (%s), trying it again in %d s' % (service, str(error)[:120], again if isinstance(again, int)
                                                                and again > 0 else garlic.FailoverGarlic.BACKUP_EVERY))
    elif phase == 'waitover':
        log('Stopped waiting: %s (%s)' % (error, op))
    elif phase == 'done':
        log('%s: %s finished' % (service, op))
        if offdevice_service(service):          # the maintainer backup or a community console in the pool really did it
            with LOCK:
                if JOB.get('status') == 'running':
                    if op not in JOB.setdefault('backup', []):
                        JOB['backup'].append(op)
                    JOB['backupBy'] = service    # which off-device service did it, so the page can name it
        elif fallback is not None and (fallback is OWN or service == getattr(OWN, 'SERVICE', None)):
            own_did(op)                          # the user's own console (bare, or the chain member that worked)
    elif phase == 'resume':
        log('Waiting for GarlicSaves to %s it instead' % op)
    elif phase == 'back':                       # 1.59.1: the backup was busy and GarlicSaves looked usable again
        log('%s (%s)' % (error, op))
    elif phase == 'superseded':
        log("GarlicSaves finished the %s first, so %s's try was stopped and not used" % (op, service))
    elif isinstance(refused, DamagedCopy):
        log('%s sent back a damaged copy too (%s)' % (service, refused))
    elif refused is not None:
        log("%s's result failed Save Garage's check too" % service)
    else:
        log("%s couldn't %s it either: %s" % (service, op, str(error)[:200]))


def garlic_why(error):
    """Why GarlicSaves couldn't do a save job, in a few words for the job log: its error's kind and, when its public stats
    (cached, never asked here) say its free queue is closed, that too (1.59.4: a 429 read as "no answer from it" while
    its free queue was closed with 308 waiting). A request that got no answer while a rate limit GarlicSaves announced is
    on reads as the limit."""
    if isinstance(error, garlic.JobTimedOut):
        why = str(error)
    elif isinstance(error, garlic.JobFailed):
        why = "its worker couldn't finish the image: %s" % str(error)[:120]
    elif isinstance(error, garlic.BadResult):
        why = "what it sent back isn't a save image"
    elif isinstance(error, garlic.RateLimited) or (isinstance(error, (garlic.NetworkError, garlic.Unavailable))
                                                   and not isinstance(error, garlic.Challenged) and G.limited()):
        left = G.limit_left()
        why = 'it is limiting requests' + (', for about %d s more' % left if left else '')
    elif isinstance(error, garlic.KeyDisabled):     # keydis-161: the backup steps in for a refused key too
        why = 'it turned the request down for this sign-in (HTTP %s)' % error.status
    elif isinstance(error, garlic.Unavailable):
        why = 'it is down or overloaded (HTTP %s)' % error.status
    else:
        why = 'no answer from it'
    if account_priority() is not True:
        try:
            d = GARLIC_STATS.peek()
        except Exception:
            d = {}
        if d.get('ok') and (d.get('closed') or d.get('cooldown')):
            n = d.get('freeQueued')
            why += "; its free queue is closed" + (' (%d waiting)' % n if isinstance(n, int) else '')
    return why


def relayworker_pool_service():
    try:
        import relayworker
        return relayworker.POOL_SERVICE
    except Exception:
        return 'a community console in the Save Garage pool'


# An off-device service is one that is not the player's own hardware: the maintainer's backup service, or a volunteer
# console in the pool. The page names such a step as the backup (state.job.backup/backupBy); the user's own worker is
# not. Checked by the service's own SERVICE string, so a new own-worker name is never mistaken for off-device.
OFFDEVICE_SERVICES = ("Save Garage's backup service", relayworker_pool_service())


def offdevice_service(name):
    return bool(name) and name in OFFDEVICE_SERVICES


def own_did(what):
    """The user's own worker did `what` ('keys', 'decrypt', 'encrypt' or 'resign'): counted for the usage view
    (state.failover) and, during a job, marked in state.job.worker so the page can say the user's PS5 did it."""
    with LOCK:
        OWN_STATS[what] = OWN_STATS.get(what, 0) + 1
        if JOB.get('status') == 'running' and what not in JOB.setdefault('worker', []):
            JOB['worker'].append(what)


def _own_why(error):
    """Why the user's own worker didn't do a job, in a few words for the details. Its own errors never name its address;
    anything else is named by its type only."""
    refused = error.error if isinstance(error, garlic.ResultRefused) else None
    if isinstance(refused, DamagedCopy):
        return 'it sent back a damaged copy (%s)' % refused
    if refused is not None:
        return "what it sent back failed Save Garage's check"
    text = str(error)
    if type(error).__module__ == 'localworker' and text:
        return (text[len('network: '):] if text.startswith('network: ') else text)[:200]
    return type(error).__name__


def own_first_notify(op, phase, error):
    """The notify of the user's own worker asked first (FailoverGarlic.first): its result used ('own'), or GarlicSaves
    doing the job because it failed ('start', then 'done' or 'failed'). Lines in the job log, never the worker's address."""
    if phase == 'own':
        log('Your PS5: %s finished' % op)
        own_did(op)
    elif phase == 'start':
        log("Your PS5 couldn't %s this save (%s), so GarlicSaves is doing it" % (op, _own_why(error)))
    elif phase == 'done':
        log('GarlicSaves: %s finished' % op)
    elif phase == 'failed':
        log("GarlicSaves couldn't %s it either: %s" % (op, str(error)[:200]))


def own_first_now():
    """Whether the user's own worker is asked before GarlicSaves now: it is set to "first", or there is no GarlicSaves
    sign-in (nothing else could do the job)."""
    return OWN is not None and (OWN_USE == 'first' or not G.key)


# ---- one unified ordered fallback chain for keys and for the save crypto (ps5-pool/05 step C; reconciled with #200) --
# The fallback behind GarlicSaves is one ordered chain for keys and one for the save crypto. The order, both: the user's
# own console first (as #200 built it, best privacy), then the pool (only with its own consent), then the maintainer
# relay/backup (only while the backup switch is on). poolrouting.KeyChain/CryptChain presents one fallback to
# garlic.OracleRelay (its `local`) and garlic.FailoverGarlic (its `fallback`) and enforces each member's gate inside, so
# the layers above never learn there is a chain. The user's worker asked FIRST ("Use it first" / no GarlicSaves sign-in)
# stays in front of GarlicSaves (#200's OracleRelay.first / FailoverGarlic.first), not in this behind-GarlicSaves chain.
#
# Byte-for-byte #200 when the pool is off: in a build with no pool service (POOL_KEYS / POOL_CRYPT None, e.g. a source
# build or any build without the pool wired) there is exactly one member, so these helpers return that single bare
# service object (not a chain). So r.local stays the user's own worker or the relay, W.fallback stays the own console or
# the backup, and every gate is the one #200 used. The chain only appears once the pool actually adds a second member.
def _key_fallback(local):
    """GarlicSaves' transfer-key fallback (OracleRelay.local): `local` (the user's own worker, or the maintainer relay,
    exactly as #200 built it) with the pool folded in as an ordered member (poolrouting.KeyChain) when a pool keys
    service exists. The own worker is always allowed; the maintainer relay keeps its backup-switch gate (key_backup_
    allowed); the pool keeps its separate keys consent. With no pool service this is `local` itself, byte-for-byte."""
    if POOL_KEYS is None:
        return local                                    # byte-for-byte #200: the single bare key fallback (or None)
    is_relay = getattr(local, 'SERVICE', '') == 'the Save Garage relay'
    ms = []
    if local is not None and not is_relay:
        ms.append(poolrouting.Member(local))            # the user's own worker as the key fallback: always allowed
    ms.append(poolrouting.Member(POOL_KEYS, pool_keys_allowed))     # the pool: the separate keys consent
    if local is not None and is_relay:
        ms.append(poolrouting.Member(local, backup_on))  # the maintainer key relay: the backup switch
    return poolrouting.KeyChain(ms, default_service=ms[0].service.SERVICE)


def _crypt_fallback(fallback, backup):
    """GarlicSaves' save-crypto fallback (FailoverGarlic.fallback): `fallback` (the user's own console when it is the
    fallback and not asked first, else the maintainer backup, exactly as #200 built it) with the pool folded in
    (poolrouting.CryptChain) when a pool crypt service exists. Own console always allowed; the maintainer backup keeps
    its backup-switch gate; the pool keeps its separate crypt consent. With no pool service this is `fallback`
    itself, byte-for-byte #200."""
    if POOL_CRYPT is None:
        return fallback                                 # byte-for-byte #200: the single bare crypt fallback (or None)
    own_fb = fallback if (fallback is not None and fallback is not backup) else None
    ms = []
    if own_fb is not None:
        ms.append(poolrouting.Member(own_fb))           # the user's own console: always allowed
    ms.append(poolrouting.Member(POOL_CRYPT, pool_crypt_allowed))   # the pool: the separate crypt consent
    if backup is not None:
        ms.append(poolrouting.Member(backup, backup_on))  # the maintainer backup: the backup switch
    return poolrouting.CryptChain(ms, default_service=ms[0].service.SERVICE)


def build_backends():
    """The services, from config.json (see above): {'own', 'use', 'local' (the key relay's fallback), 'crypto' (the
    user's worker when it does the save crypto), 'backup', 'fallback' (GarlicSaves' fallback for the save crypto),
    'W'}. Without a worker of the user's own and with the pool off: exactly what Save Garage built before 1.56.0. 'local'
    and 'fallback' stay the single #200 services; the pool is folded into the relay's `local` and into W's fallback by
    _key_fallback / _crypt_fallback, so one ordered chain carries the user's own worker, the pool and the backup."""
    own, use = _own_worker()
    first = own is not None and use == 'first'
    local = _failover_backend(own, use) if own is not None else _failover_backend()
    crypto = own if getattr(own, 'keys', None) is not None else None
    backup = _backup_service(use) if crypto is None or first else None
    fallback = crypto if crypto is not None and not first else backup
    crypt_fb = _crypt_fallback(fallback, backup)        # the own console / backup, with the pool folded in when on
    if isinstance(crypt_fb, poolrouting.CryptChain):
        wg = garlic.FailoverGarlic(G, crypt_fb, allowed=crypt_fb.any_allowed, notify=crypto_failover,
                                   garlic_stats=GARLIC_STATS.get,
                                   garlic_up=garlic_route, priority=lambda: account_priority())
    elif crypt_fb is not None:
        wg = garlic.FailoverGarlic(G, crypt_fb, allowed=(backup_on if crypt_fb is backup else None),
                                   notify=crypto_failover, garlic_stats=GARLIC_STATS.get,
                                   garlic_up=garlic_route, priority=lambda: account_priority())
    else:
        wg = G
    # the user's worker in front of GarlicSaves' side: asked first with "first", or without a sign-in
    w = garlic.FailoverGarlic(crypto, wg, notify=own_first_notify, first=own_first_now) if crypto is not None else wg
    return {'own': own, 'use': use, 'local': local, 'crypto': crypto, 'backup': backup, 'fallback': fallback, 'W': w}


def _use_backends(b):
    """Make b (build_backends) the services in use, the key relay's too when it is running already. The relay's `local`
    is the key fallback with the pool folded in (_key_fallback); its gate matches (a bare fallback keeps key_backup_
    allowed, a chain uses its own any_allowed)."""
    global OWN, OWN_USE, LOCAL_WORKER, _CRYPTO_FALLBACK, BACKUP, _FALLBACK, W
    OWN, OWN_USE, LOCAL_WORKER, _CRYPTO_FALLBACK = b['own'], b['use'], b['local'], b['crypto']
    BACKUP, _FALLBACK, W = b['backup'], b['fallback'], b['W']
    r = RELAY.get('r') if 'RELAY' in globals() else None
    if r is not None:
        key_fb = _key_fallback(LOCAL_WORKER)
        r.local = key_fb
        r.local_allowed = key_fb.any_allowed if isinstance(key_fb, poolrouting.KeyChain) else key_backup_allowed
        r.first, r.first_allowed = OWN, own_first_now


def key_fallback_ready():
    """Whether a key fallback that is NOT the user's own console can serve now, so the "do not delete your save" gate can
    promise keys without GarlicSaves: the maintainer key relay while the backup switch is on (one owner-run, highly
    available service). The own worker is judged by whether it actually answered (key_service_state), never assumed
    ready here, so GarlicSaves' limited / paused / busy is never hidden behind a worker that went quiet. The volunteer
    pool is deliberately NOT counted here (IH1): it is best-effort and designed to fail safe to GarlicSaves (it serves
    no keys unless the owner's trusted reference console or enough volunteers are online), and PoolWorker.available()
    only checks that a signer/token exists, never that any keys worker is reachable, so keys-consent alone is no promise
    that keys can be obtained. Counting it would let the Send-back step tell a player it is safe to delete the only
    console copy when keys may be unobtainable, risking a stranded save; instead the gate falls through to the
    GarlicSaves reachability probe and the normal busy / limited / unreachable reporting. The pool is still used to
    fetch keys when opted in (poolrouting.KeyChain); only this delete-step readiness claim excludes it. Pool off and no
    maintainer relay: False, exactly as #200's "the relay can step in" test."""
    if LOCAL_WORKER is not None and LOCAL_WORKER is not OWN and key_backup_allowed():
        return True
    return False


OWN = OWN_USE = LOCAL_WORKER = _CRYPTO_FALLBACK = BACKUP = _FALLBACK = W = None
_use_backends(build_backends())


def backup_state():
    """state.backupService for the page (docs/API.md): whether this build has Save Garage's backup service (an official
    build without a worker of the user's own, or with one asked first) and whether the user lets it step in."""
    return {'available': BACKUP is not None, 'on': backup_on()}


def pool_state():
    """state.pool for the page: whether this build can use the volunteer pool at all (an official build, so there is a
    token to sign with) and the two separate consents, both off by default. keys routes transfer keys through a
    community console (no save); crypt routes the save crypto through one (the save and its PSN account ID)."""
    return {'available': (POOL_KEYS is not None or POOL_CRYPT is not None),
            'keys': pool_keys_allowed(), 'crypt': pool_crypt_allowed()}


def backend_reachable():
    """Whether a download or a decrypt can go ahead: GarlicSaves is reachable, or a worker on the user's own console
    can do the whole flow (its transfer keys and its crypto) in its place. Without a crypto-capable worker this is just
    G.reachable(), so a GarlicSaves outage blocks exactly as before. A worker asked first is asked first here too."""
    if _CRYPTO_FALLBACK is not None and own_first_now():
        return _CRYPTO_FALLBACK.reachable() or G.reachable()
    return G.reachable() or (_CRYPTO_FALLBACK is not None and _CRYPTO_FALLBACK.reachable())


def unreachable_code():
    """Why GarlicSaves couldn't be reached, for a Fail: tls_revocation_check when the latest probe (G.reachable) failed
    on Windows' revocation check (garlic.revocation_failure: a firewall, antivirus or network blocks the revocation
    server), else garlic_unreachable."""
    return 'tls_revocation_check' if getattr(G, 'tls_revocation', False) else 'garlic_unreachable'


def write_private(path, text):
    """Write a file so a reader never sees half of it and it survives a power cut once this returns, readable and
    writable by its owner only (mode 600; on Windows the per-user data folder keeps it to the user)."""
    path = Path(path)
    tmp = path.with_name('%s.%s.tmp' % (path.name, secrets.token_hex(4)))
    # GitHub #374 (macOS 10.12): with stdin, stdout or stderr closed, the file would be opened as descriptor 0, 1 or 2,
    # and anything printed meanwhile (a child's output, a stack dump) would land in it: a config.json that wasn't JSON.
    # stdfds.repair (main.py runs it at start) points a closed one at os.devnull first, so the file never gets one.
    stdfds.repair()
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(text if isinstance(text, bytes) else text.encode('utf-8'))
            f.flush()
            os.fsync(f.fileno())
        if os.name != 'nt':
            os.chmod(str(tmp), 0o600)           # whatever the umask
        os.replace(str(tmp), str(path))
    except BaseException:
        try:
            os.unlink(str(tmp))
        except OSError:
            pass
        raise
    if os.name != 'nt':                         # the rename itself, too
        try:
            d = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(d)
            finally:
                os.close(d)
        except OSError:
            pass


# 1.60.1 (GitHub #374, macOS 10.12): a config.json that isn't valid JSON (text written into it by something else, a
# file cut short) made every save_config refuse, while start-up ignored it, so signing in failed with not_saved for
# good. Such a file is now moved aside as config.json.broken-<time> (the newest CONFIG_BROKEN_KEEP are kept, for a
# report) and a new one written from the settings Save Garage still holds (CFG: what it read at start-up and saved
# since). CONFIG_NOTE: the Show details line that says so, for the Sign in step (state garlic.configNote).
CONFIG_BROKEN_KEEP = 3
CONFIG_NOTE = {'line': None}


def set_aside_config(path, why):
    """Move an unreadable config.json aside as config.json.broken-<YYYYmmdd-HHMMSS>, keep the newest CONFIG_BROKEN_KEEP
    of those, log it (no path, the name only) and return the new name. An OSError is the caller's."""
    def order(q):                               # (time, n): config.json.broken-<time>[-<n>], oldest first
        m = re.search(r'\.broken-(\d{8}-\d{6})(?:-(\d+))?$', q.name)
        return (m.group(1), int(m.group(2) or 1)) if m else ('', 0)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    had = sorted(path.parent.glob(path.name + '.broken-*'), key=order)
    n = max([order(q)[1] + 1 for q in had if order(q)[0] == stamp] or [1])
    dest = path.with_name('%s.broken-%s%s' % (path.name, stamp, '-%d' % n if n > 1 else ''))
    while os.path.lexists(str(dest)):
        n += 1
        dest = path.with_name('%s.broken-%s-%d' % (path.name, stamp, n))
    os.replace(str(path), str(dest))
    for old in sorted(path.parent.glob(path.name + '.broken-*'), key=order)[:-CONFIG_BROKEN_KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    line = ('Settings: the old settings file (config.json in the Save Garage data folder) was unreadable (%s), so it '
            'was set aside as %s and a new one was written with the %d settings Save Garage still had.'
            % (why, dest.name, len(CFG)))
    CONFIG_NOTE['line'] = line
    log(line)
    print(line, file=sys.stderr, flush=True)
    return dest.name


def config_write_cause(e, path=None):
    """Why config.json couldn't be read or written (an OSError), for the sign-in card and Show details: {'cause':
    'disk_full' | 'read_only' | 'not_owner' | 'folder_not_writable' | 'file_not_writable' | 'denied' | 'other',
    'line': the Show details line}. Names the errno, never a path (the user name is in it): "the Save Garage data
    folder". not_owner: the folder or the file belongs to another user (POSIX st_uid, made with sudo)."""
    path = Path(path or DATA / 'config.json')
    folder = path.parent
    name = errno.errorcode.get(e.errno, 'errno %s' % e.errno) if isinstance(e.errno, int) else type(e).__name__
    cause, why = 'other', 'an error the system gave'
    uid = os.getuid() if hasattr(os, 'getuid') else None
    if e.errno in DISK_FULL_ERRNO or getattr(e, 'winerror', None) in DISK_FULL_WINERROR:
        cause, why = 'disk_full', 'the drive that holds the Save Garage data folder is full'
    elif e.errno == errno.EROFS:
        cause, why = 'read_only', 'the drive that holds the Save Garage data folder is read-only'
    elif e.errno in DENIED_ERRNO or isinstance(e, PermissionError):
        cause, why = 'denied', 'the system refused it (an antivirus or a privacy setting can do that)'
        for p, what in ((folder, 'the Save Garage data folder'), (path, 'its settings file (config.json)')):
            try:
                st = p.stat()
            except OSError:
                continue
            if uid is not None and st.st_uid != uid:
                cause = 'not_owner'
                why = ('%s belongs to another user (uid %d, Save Garage runs as uid %d), as when Save Garage was '
                       'started once with sudo or as an administrator' % (what, st.st_uid, uid))
                break
        else:
            if folder.exists() and not os.access(str(folder), os.W_OK):
                cause, why = 'folder_not_writable', 'the Save Garage data folder isn\'t writable'
            elif path.exists() and not os.access(str(path), os.R_OK | os.W_OK):
                cause, why = 'file_not_writable', 'its settings file (config.json) isn\'t readable and writable'
    return {'cause': cause, 'line': 'Settings: config.json in the Save Garage data folder couldn\'t be saved (%s): %s.'
            % (name, why)}


def save_config(remove=(), **changes):
    """Save settings to config.json in the data folder (written by write_private, mode 600: it can hold the sign-in),
    keeping what else it holds (serverUrl, proxy, autoUpdate, garlicSaves, ...). remove: entries to take out. A file
    that isn't valid JSON (or not an object) is set aside (set_aside_config) and replaced by the settings in CFG; one
    that can't be read or written raises its OSError (config_write_cause says why)."""
    path = DATA / 'config.json'
    with LOCK:
        bad = None
        try:
            cur = json.loads(path.read_text('utf-8'))
        except FileNotFoundError:
            cur = {}
        except ValueError:
            bad = 'not valid JSON'
        else:
            if not isinstance(cur, dict):
                bad = 'not a JSON object'
        if bad:
            set_aside_config(path, bad)
            cur = dict(CFG)                     # what Save Garage read at start-up and saved since
        elif not changes and not any(k in cur for k in remove):
            return                              # nothing to change: the file is left as it is
        cur.update(changes)
        for k in remove:
            cur.pop(k, None)
        DATA.mkdir(parents=True, exist_ok=True)
        write_private(path, json.dumps(cur, indent=2))
        give_back_data([DATA, path], recurse=False)     # started with sudo: the file stays the user's (#374)
        CFG.update(changes)
        for k in remove:
            CFG.pop(k, None)


def give_back_data(paths=None, recurse=True):
    """oldmacports-161 (GitHub #374): Save Garage started with sudo on macOS or Linux (as root, SUDO_UID set): what it
    made in the data folder (config.json, downloads, backups, pairings, logs) is given back to the user who started it,
    so a normal start later can read and write it all again (privports.give_back: only inside the data folder, only what
    root owns, never through a symbolic link). Nothing happens on a normal start. Called at start-up (which also repairs
    an earlier run with sudo), after config.json is written, when each job ends, every GIVE_BACK_EVERY seconds and on
    the way out."""
    try:
        n = privports.give_back(DATA, paths=paths, recurse=recurse)
    except Exception:
        return 0
    if n and paths is None:
        say_log('Started with administrator rights (sudo): %d file%s in the data folder given back to the user who '
                'started Save Garage.' % (n, '' if n == 1 else 's'))
    return n


GIVE_BACK_EVERY = 60


def give_back_watch():
    """While Save Garage runs with sudo: give the data folder's new files back every GIVE_BACK_EVERY seconds, so a run
    that ends without its exit handlers (a closed Terminal window, a crash) leaves at most a minute's files to root."""
    while True:
        time.sleep(GIVE_BACK_EVERY)
        give_back_data()


def private_data_folder(folder=None):
    """secapp-160: on macOS and Linux the data folder (its saves, backups, PS5 pairings, sign-in) is made readable by its
    owner only (mode 700) when it was made with the umask's 755, as before 1.60.0: other users of the computer could
    read every download and pairing in it. Only a folder this user owns is changed, and nothing else in it; Windows
    keeps LOCALAPPDATA to the user already. Returns whether the folder was changed."""
    folder = Path(folder or DATA)
    if os.name == 'nt':
        return False
    try:
        st = folder.stat()
        if folder.is_symlink() or st.st_uid != os.geteuid() or not st.st_mode & 0o077:
            return False
        os.chmod(str(folder), 0o700)
        return True
    except (OSError, AttributeError):
        return False


def load_signin():
    """Read the sign-in from config.json in the data folder again and use its key (the development key, when one is
    set, still comes first). A config.json holding a sign-in that others may read is made private (mode 600)."""
    path = DATA / 'config.json'
    try:
        cfg = json.loads(path.read_text('utf-8'))
    except (OSError, ValueError):
        cfg = {}
    a = stored_signin(cfg)
    if a and os.name != 'nt':
        try:
            if path.stat().st_mode & 0o077:
                os.chmod(str(path), 0o600)
        except OSError:
            pass
    with LOCK:
        ACCOUNT['signin'] = a
        G.set_signin(DEV_KEY or (a or {}).get('key'), None if DEV_KEY else (a or {}).get('installation'))
    return a


# Updates (engine/updater.py): a check at start-up and every 6 hours while autoUpdate is on (the default). A release
# build downloads and stages a newer signed version, installed on the next start; a source checkout or any other
# layout only shows that one is out. The page's update prompt can install one version the user chooses
# (/api/update/install) and skip one (skipVersion).
UPDATER = updater.Updater(VERSION, updater.detect(ROOT, VERSION, DESKTOP), proxy=G.proxy,
                          busy=lambda: JOB['status'] == 'running', auto=CFG.get('autoUpdate', True) is not False,
                          skip=CFG.get('skipVersion'))
RESTART = threading.Event()                                 # set by /api/update/restart: main() starts Save Garage again
SRV = {'s': None}

STATE = {'console': None, 'paired': False, 'pairingStatus': 'unpaired', 'session': None, 'user': None, 'entryId': None, 'title': None, 'fileCount': 0,
         'slots': [], 'skipped': [], 'users': [], 'readyToUpload': False, 'network': None, 'reuseSummary': None,
         'platform': None, 'encrypted': None, 'titleCopy': None, 'removedSaves': [], 'localFrom': None}
JOB = {'id': 0, 'kind': None, 'status': 'idle', 'stage': None, 'needPower': False, 'progress': None, 'error': None, 'hint': None, 'accounts': None,
       'wait': None, 'log': [], 'backup': [], 'crypto': {}}
CHOICE = {'event': threading.Event(), 'owner': None, 'title': None}   # the PS5 account and GTA VI copy picked on the download page
CANCEL = threading.Event()                                  # set by /api/cancel, so a job waiting between tries stops
G.stop = CANCEL                                             # ... and one waiting for a GarlicSaves save job (garlic.Cancelled)
PROC = {'p': None}
RELAY = {'r': None}

# ---------------- the Save Garage line (engine/saveline.py; dev_scratch/research/queue/01-design.md) ----------------
# Save Garage's own waiting line for GarlicSaves at savegarage.dev/queue/v1, apart from the community pool. OFF by
# default: config.json "saveLine": true, or SAVEGARAGE_QUEUE=1 (=0 forces it off). It works with waiting in GarlicSaves'
# queue (#253): with that off, nothing waits, in the line or anywhere. Only an official build (a release token) takes
# part; the line never sees a save, a key request, an account or the sign-in. Whatever goes wrong with it, the app goes
# to GarlicSaves directly, as before the line (saveline fail-open).
LINE_SETTING = 'saveLine'


def line_on():
    forced = saveline.env_setting()
    return forced if forced is not None else CFG.get(LINE_SETTING) is True


def _line_signer():
    """The shared release-token signer (every official build has it), or None for a source build or fork."""
    if TOKEN_PROVIDER is None or not TOKEN_PROVIDER.available():
        return None
    import installtoken
    return installtoken.Signer(TOKEN_PROVIDER.shared)


def _line_install_signer():
    """The per-install signer, once this install has one; used only when the line says it verifies them."""
    if TOKEN_PROVIDER is None or not TOKEN_PROVIDER.enrolled():
        return None
    return TOKEN_PROVIDER.signer()


def _garlic_fine():
    """Whether GarlicSaves answered this app fine lately (its own timings): a waiting app whose line fails then goes
    direct at once instead of after a random spread (02-research 4.2)."""
    st = G.health.state()
    return bool(st and st.get('state') == 'ok')


def _key_seconds():
    """The newest transfer-key timing this app saw (seconds), for the line's key gate, or None."""
    k = G.health.recent('keys')
    return k['seconds'] if k else None


def keys_slow():
    """Whether transfer keys are too slow for a PS5 Data Transfer right now: this app's newest key timing was 10 s or
    more (Health.KEYS_SLOW), or the line says so from everyone's."""
    k = G.health.recent('keys')
    return bool(k and (k['seconds'] >= garlic.Health.KEYS_SLOW or k['state'] != 'ok')) or LINE.keys_slow()


LINE = saveline.Line(_line_signer, lambda: TOKEN_PROVIDER.install_id() if TOKEN_PROVIDER is not None else None,
                     data_dir=DATA, enabled=line_on, version=VERSION, per_install=_line_install_signer,
                     healthy=_garlic_fine, key_seconds=_key_seconds)
G.line = LINE
TURN = {'p': None, 'since': None}   # the transfer turn this job holds (line_reserve) and when its wait began


def line_state():
    """state.saveLine for the page: {'on', 'available' (an official build), 'forced' (SAVEGARAGE_QUEUE set),
    'needsQueueWait' (on, but waiting in GarlicSaves' queue is off, so nothing waits)}."""
    return {'on': line_on(), 'available': _line_signer() is not None, 'forced': saveline.env_setting() is not None,
            'needsQueueWait': line_on() and not G.holds()}


def reach_out_after():
    """The seconds the pairing and the send-back wait for the PS5's search before they announce themselves to it (GitHub
    #333), or 0: never. Windows only, and only with "Let Save Garage reach out to the PS5" on (see DT_ANNOUNCE_AFTER)."""
    return DT_ANNOUNCE_AFTER if DT_ANNOUNCE_AFTER and CFG.get(REACH_OUT_SETTING) is True else 0


def reach_out_state():
    """state.reachOut for the page: {'available': this computer has the switch (Windows), 'on', 'after' (seconds)}."""
    return {'available': bool(DT_ANNOUNCE_AFTER), 'on': bool(reach_out_after()), 'after': DT_ANNOUNCE_AFTER}


def set_reach_out(body):
    """POST /api/reachout/settings: {"on": true | false}. Off is the default, so off removes the entry."""
    on = body.get('on')
    if not isinstance(on, bool):
        raise ValueError('on must be true or false')
    if on and not DT_ANNOUNCE_AFTER:
        raise Fail('bad_request', 'reaching out to the PS5 is a Windows setting')
    if on:
        save_config(**{REACH_OUT_SETTING: True})
    else:
        save_config(remove=(REACH_OUT_SETTING,))
    return reach_out_state()


def set_line(body):
    """POST /api/line/settings: {"on": true | false}."""
    on = body.get('on')
    if not isinstance(on, bool):
        raise ValueError('on must be true or false')
    if on:
        save_config(**{LINE_SETTING: True})
    else:
        save_config(remove=(LINE_SETTING,))     # off is the default: nothing to keep
    return line_state()


def line_can_skip(lane):
    """Whether "don't wait" is offered while waiting in `lane`: only when something else can do the job, so leaving
    the line never strands the player. Keys: the maintainer relay (or the player's own PS5); a save job: a crypt
    fallback the player allows (the backup service, the pool with its consent, or their own PS5)."""
    try:
        if lane == 'transfer':
            return OWN is not None or bool(key_fallback_ready())
        side = _garlic_side()
        return isinstance(side, garlic.FailoverGarlic) and side._can_failover()
    except Exception:
        return False


def line_reserve(kind):
    """Before a download's or a send-back's PS5 step: wait for a transfer turn in the Save Garage line, so the keys
    are asked for when GarlicSaves can give them in time (the PS5 gives up after about 30 s, NW-102254-4). The page
    says "Get your PS5 ready, you're next", then "It's your turn" with a start window. Nothing to do when the line is
    off or can't be reached (fail-open), or when the player's own PS5 gives the keys first."""
    if not (LINE.usable() and G.holds()) or own_first_now():
        return None
    if keys_slow() and line_can_skip('transfer'):
        # 02-research 3.2: keys that take 10 s or more can't make a PS5 transfer, so a turn would be wasted. Another key
        # source can do it (the player's own PS5, the backup relay or the pool, with their consent): the relay asks
        # it first while GarlicSaves' keys are slow (OracleRelay._degraded), so go ahead without a turn.
        log('GarlicSaves\' transfer keys are slow right now, so Save Garage asks its other key sources first.')
        with LOCK:
            JOB['keyNote'] = 'sources'
        return None
    stage('line_wait')
    limit = G.hold_limit()
    TURN['since'] = time.monotonic()
    try:
        turn = LINE.wait_turn('transfer', 'keys', stop=CANCEL, limit=None if math.isinf(limit) else limit)
    except saveline.LineSkipped:
        log('Not waiting in the Save Garage line: going ahead now.')
        return None
    if not turn.real and not math.isinf(limit) and time.monotonic() - TURN['since'] >= limit:
        # the line used up the wait the player allows (02-research 2.7.1): say so, never start a fresh wait
        raise Fail('key_queue_cap', "waited %d min in the Save Garage line, the most Save Garage is set to wait"
                   % max(1, round(limit / 60)))
    if turn.express or turn.ticket is not None:     # an express turn's ticket comes from a join made in parallel
        TURN['p'] = turn
        log('Your turn in the Save Garage line: %s.'
            % ('start Data Transfer on the PS5 now' if kind == 'upload' else 'connecting to the PS5'))
    else:
        log('The Save Garage line is off or can\'t be reached: going to GarlicSaves directly, as before.')
    return turn


# what a download's or a send-back's ending means for the line: its keys came in time, or not (sgqueue line.SIGNALS)
TURN_OUTCOMES = {'key_timeout': 'timeout', 'key_queue_cap': 'timeout', 'key_rate_limited': 'rate_limited',
                 'send_keys_late': 'timeout',
                 'garlic_unreachable': 'down', 'garlic_unavailable': 'down', 'garlic_result_pending': 'down',
                 'cancelled': 'cancelled'}


def line_turn_end():
    """Report the transfer turn this job held, if any, when the job ends (start_job). Never raises."""
    turn, TURN['p'], TURN['since'] = TURN['p'], None, None
    if turn is None:
        return
    try:
        err = JOB.get('error') or {}
        outcome = 'ok' if JOB.get('status') == 'done' else TURN_OUTCOMES.get(err.get('code'), 'unused')
        if outcome == 'ok' and not turn.started:
            outcome = 'unused'                  # no key was asked for: nothing to learn about GarlicSaves
        turn.done(outcome, key_seconds=_key_seconds())
    except Exception:
        pass


HOME = os.path.expanduser('~')
CONSOLE_DIR_RE = re.compile(r'(consoles[\\/])[0-9A-Fa-f]{12}(?![0-9A-Fa-f])')


def scrub(msg):
    """Text for the details, which people paste into bug reports: the data folder becomes <data>, the home folder (it
    holds the computer's user name) ~, and a PS5's ID in a consoles/ path <console>."""
    s = str(msg)
    for path, short in ((str(DATA), '<data>'), (HOME, '~')):
        if len(path) > 3:
            # internalopen-160: a repr() doubles a Windows path's backslashes, so that spelling is replaced too
            for p in dict.fromkeys((path, path.replace('\\', '\\\\'))):
                s = s.replace(p, short)
    s = USER_DIR_RE.sub(r'\1<user>', s)          # any other user's folder named (C:\Users\<name>, /home/<name>)
    return CONSOLE_DIR_RE.sub(r'\1<console>', s)


USER_DIR_RE = re.compile(r'(?i)((?:\b[A-Z]:(?:\\\\|\\|/)+(?:Users|Documents and Settings)|/home|/Users)(?:\\\\|\\|/)+)'
                         r'(?!<user>)[^\\/\s"\'<>]+')


def internal_detail(e, step):
    """internalopen-160: Show details for an 'internal' answer, so the next report says what failed: the step (the
    request or the job), the exception's class, the function and file of Save Garage where it was raised (no folder),
    then its text; scrubbed (no data folder, home folder, user name or console ID) and at most 300 characters."""
    where = ''
    try:
        tb = traceback.extract_tb(e.__traceback__) if e.__traceback__ is not None else []
        if tb:
            where = ' in %s (%s:%d)' % (tb[-1].name, os.path.basename(tb[-1].filename), tb[-1].lineno or 0)
    except Exception:
        pass
    return scrub('%s: %s%s: %r' % (step, type(e).__name__, where, e))[:300]


def log(msg):
    with LOCK:
        JOB['log'].append({'t': round(time.time(), 1), 'm': scrub(msg)[:300]})
        del JOB['log'][:-200]
        JOB['activeMono'] = time.monotonic()    # the stale-job check (reap_stale_job): the job last did something


def log_lines(msg, limit=300):
    """(1.62.0, lucianpc) A message longer than one log line (log() keeps 300 characters) as several, split after a
    sentence or a comma, so none of it is cut off: a look written without its drawing data says why ("because ...") and
    a long look name ("Shopkeeper Convenience Store Franchise (F) look (Lucia)") took the end of that line."""
    msg = msg.strip()
    while len(msg) > limit:
        cut = max(msg.rfind('. ', 0, limit), msg.rfind(', ', 0, limit))
        cut = cut + 1 if cut > 0 else limit
        log(msg[:cut].strip())
        msg = msg[cut:].strip()
    if msg:
        log(msg)


def key_line(msg):
    """The transfer-key relay's line for the job log. A key that came too late or not at all during a send-back also
    marks the job (keyBusy), for the Send back step's note (issue #48): the PS5 gives up after about 30 seconds and can
    show NW-102254-4 while GarlicSaves' key service is busy. The first file that moves clears it."""
    log(msg)
    if msg.startswith('Key service: your PS5 answered'):       # the user's own worker gave the keys (1.56.0)
        own_did('keys')
        return
    if msg.startswith('Key service:') and not msg.startswith('Key service: answered in'):
        with LOCK:
            if JOB.get('kind') == 'upload' and JOB.get('status') == 'running':
                JOB['keyBusy'] = True


TRACE_PART = 2000           # the most the job log keeps of one part of a traceback: a frame, or the exception's text


def log_traceback(e):
    """The whole traceback of the exception that ended a job, as one entry of the job log, which the page shows under
    "Show details" for bug reports: every frame, scrubbed as every entry is. Only a part longer than TRACE_PART is cut
    (an exception's text can quote a whole value)."""
    parts = [scrub(p) for p in traceback.format_exception(type(e), e, e.__traceback__)]
    text = ''.join(p if len(p) <= TRACE_PART else p[:TRACE_PART] + '…\n' for p in parts).rstrip()
    with LOCK:
        JOB['log'].append({'t': round(time.time(), 1), 'm': text})
        del JOB['log'][:-200]


LIMITS_FILE = 'garlic-limits.json'             # in the data folder: GarlicSaves' rate limit and pauses (garlic.LimitStore)


def keep_limits():
    """From now on keep GarlicSaves' rate limit, the backup-first span and the key relay's pause in the data folder
    (garlic.LimitStore, 1.56.0), and take up the ones still on from before a restart, so a restart doesn't ask GarlicSaves
    again during a limit. Called once as Save Garage starts (main), before the key relay is made. Says in the log what
    it took up: times only."""
    got = G.keep_limits(garlic.LimitStore(DATA / LIMITS_FILE))
    now = time.monotonic()
    words = {'limited': 'GarlicSaves rate limit', 'queueBusy': 'backup first', 'relayPause': 'key relay pause'}
    for k, until in sorted(got.items()):
        log('Kept from before the restart: %s, %d s left' % (words[k], math.ceil(until - now)))
    return got


def key_backup_allowed():
    """Whether the maintainer key relay may be asked (1.52.0): a worker on the user's own console always; Save Garage's
    relay at savegarage.dev (the backup key service) only while the user lets the backup service step in (backup_on).
    The pool has its own, separate consent (pool_keys_allowed). KEY_CHAIN wires these as per-member gates; this helper
    stays as the maintainer-relay gate the chain uses and the one the page and tests read."""
    return getattr(LOCAL_WORKER, 'SERVICE', '') != 'the Save Garage relay' or backup_on()


# ---------------- the transfer keys before a send-back (1.56.0) ----------------
# 8 Dec 2026, four players on 1.55.0: a send-back started while GarlicSaves had no worker free ("no worker free after
# 30 s"), then Save Garage paused its key requests, and the PS5 showed "can't transfer data" or NW-102254-4. They had
# deleted the save on the PS5 first, as the Send back step says, so the console was left with none (the edits were
# safe on the computer). Now the Send back step asks key_service_check before it shows the delete step, and job_upload
# refuses to start (key_service_busy) while the keys can't come: the relay's pause, a rate limit, or GarlicSaves' newest
# key request no more than KEY_BUSY_RECENT seconds ago that got no keys in time.
KEY_BUSY_RECENT = 180


def _own_answers():
    """What the user's own worker last said about its key port, at the Test connection button or a key check no more
    than KEY_BUSY_RECENT seconds ago: True (it answered), False (it didn't), or None (not asked lately)."""
    c = OWN_CHECK
    if OWN is None or c['result'] is None or c['setting'] != own_setting_key(OWN) \
            or time.monotonic() - c['at'] > KEY_BUSY_RECENT:
        return None
    return bool(c['result'].get('keys'))


def key_service_state():
    """state.keyService: {'ready', 'why': None, 'paused' (the relay's pause), 'limited' (GarlicSaves' rate limit),
    'closed' or 'down' (1.60.0, free_queue_block: GarlicSaves' stats say its free queue is closed for an account
    without Priority, or no worker is online), 'busy' (its newest key request got no keys in time, KEY_BUSY_RECENT, or
    the free queue is closed and Priority isn't known) or 'worker' (the user's own worker didn't answer and there is no
    GarlicSaves sign-in), 'seconds': left of the pause or the limit, or until the free queue reopens, or None}.
    From what Save Garage knows already: nothing is sent to find out. Ready whenever the keys can come from the
    user's own worker (unless it didn't answer when last asked), or from a fallback the user lets step in
    (key_fallback_ready: the maintainer relay with the backup switch, or the pool with its keys consent; the relay
    asks it first while GarlicSaves can't). The pool counts here only with that consent, so it never hides a
    limited/paused/busy GarlicSaves by default."""
    if OWN is not None:
        answers = _own_answers()
        if answers is not False:
            return {'ready': True, 'why': None, 'seconds': None}
        if not G.key:
            return {'ready': False, 'why': 'worker', 'seconds': None}
    if key_fallback_ready():
        return {'ready': True, 'why': None, 'seconds': None}
    if G.limited():
        return {'ready': False, 'why': 'limited', 'seconds': G.limit_left()}
    r = RELAY['r']
    left = r.paused() if r is not None else 0
    if left:
        return {'ready': False, 'why': 'paused', 'seconds': math.ceil(left)}
    why, left = free_queue_block(garlic_stats_known())     # 1.60.0 (sendkeys-160): a key request would only wait
    if why:
        return {'ready': False, 'why': why, 'seconds': left}
    keys = G.health.recent('keys')
    if keys and keys['state'] == 'busy' and keys['ago'] <= KEY_BUSY_RECENT:
        return {'ready': False, 'why': 'busy', 'seconds': None}
    return {'ready': True, 'why': None, 'seconds': None}


def key_service_check():
    """GET /api/key-check, asked by the Send back step before it tells the player to delete their PS5 save:
    key_service_state, and when that is ready, whether GarlicSaves answers at all (G.reachable, its home page: no job,
    no key request). why 'unreachable' when it doesn't. With a worker of the user's own (1.56.0) that worker is asked
    first (own_check: its key port takes a connection, its job port greets; no keys are asked for): when it answers the
    keys can come from it, ready; when it doesn't, GarlicSaves' side decides, as without it. 'worker' then says
    whether it answered. A non-own key fallback (key_fallback_ready: the maintainer relay or the pool, each with its
    own gate) means the keys can still come, so GarlicSaves is not asked whether it is reachable."""
    if OWN is not None:
        if own_check(OWN)['keys']:
            return {'ready': True, 'why': None, 'seconds': None, 'worker': True}
        st = dict(key_service_state(), worker=False)
    else:
        st = key_service_state()
    if st['ready'] and not key_fallback_ready():
        if not G.reachable():
            return dict(st, ready=False, why='unreachable', seconds=None)
        if G.limited():                         # the probe got a 429: GarlicSaves is up but busy, not unreachable
            return dict(st, ready=False, why='limited', seconds=G.limit_left())
        why, left = free_queue_block(garlic_stats_known())     # 1.60.0: the stats the probe just read
        if why:
            return dict(st, ready=False, why=why, seconds=left)
    return st


# ---------------- GarlicSaves able to give the keys at once, before a send-back's PS5 step (1.60.0) ----------------
# Discord thread 1581188786333945888 (a Mac on 1.59.x): a send-back's PS5 connected while GarlicSaves' free queue was
# closed. Every try of the PS5 (about every half minute while its Data Transfer screen waits) is a new handshake with
# new values from both ends, so each asked GarlicSaves for a new ppr_derive job, and those only waited in the closed
# queue until the sign-in reached GarlicSaves' limit. After about 8 minutes the PS5 gave up (NW-102254-4) and the send
# ended with a bare key_rate_limited. The jobs GarlicSaves finished later were for connections that had closed:
# transfer keys belong to one connection (vendor/poc/dt_source.py serve_command and serve_data: 16 random bytes from
# the PS5 and 16 from this computer go into each derivation), so a finished job can't serve a later handshake, and its
# result can't be loaded by hand either. So the send-back now waits before its PS5 step (stage key_gate,
# key_gate_wait) while a key request couldn't go out at once, and a send whose PS5 gave up on keys that never came
# ends with send_keys_late, which says so. With a key source other than GarlicSaves (key_fallback_ready, or the user's
# own PS5 while it answers) nothing waits.
PS5_KEY_MINUTES = 8       # about how long a PS5 waits on its Data Transfer screen (players' reports; not measured)
KEY_GATE_EVERY = 2        # seconds between two looks while the gate waits (nothing is sent to GarlicSaves meanwhile)
KEY_GATE_PROBE = 30       # seconds between two probes of GarlicSaves while it waits (G.reachable: its public stats)
KEY_STATS_FRESH = 120     # seconds GarlicSaves' stats count for here (the page's GS_FRESH)
KEY_GATE_WAITS = ('limited', 'paused', 'closed', 'busy', 'down', 'unreachable')     # the reasons the gate waits out
KEY_GATE_WORDS = {'limited': "this sign-in reached GarlicSaves' limit", 'paused': "Save Garage's pause after slow key "
                  'requests', 'closed': "GarlicSaves' free queue is closed", 'busy': 'GarlicSaves is very busy',
                  'down': 'GarlicSaves has no workers online', 'unreachable': "GarlicSaves can't be reached"}
# a send-back whose key requests all came to nothing, with no file and no data connection, that then hears nothing from
# the PS5 for this long: the PS5 has given up (it tries again about every half minute while it waits)
KEYS_GAVE_UP = 180


def garlic_stats_known():
    """GarlicSaves' public stats as Save Garage last read them, never asking: the page's (GARLIC_STATS.peek) or the
    key check's probe (G.reach_stats, garlic.Garlic.reachable), whichever is newer. garlicstats' form, with 'ok' and
    'age' (seconds since they were read); ok False when there are none."""
    best = GARLIC_STATS.peek()
    kept = getattr(G, 'reach_stats', None)
    if kept:
        try:
            at, body = kept
            d = garlicstats.normalize(json.loads(body))
            age = max(0, int(time.monotonic() - at))
            if d is not None and (not best.get('ok') or age < (best.get('age') or 0)):
                best = dict(d, ok=True, age=age)
        except (ValueError, TypeError, UnicodeDecodeError):
            pass
    return best


def free_queue_block(d):
    """Why GarlicSaves' stats d say a key request would only wait now: ('down', None) with no worker online,
    ('closed', seconds) with its free queue closed or paused and the account known to have no Priority, ('busy',
    seconds) the same while Priority isn't known (the page doesn't name the free queue then either), seconds being
    until it reopens when the stats say; else (None, None). An account with Priority isn't held by the free queue.
    Stats that are missing or older than KEY_STATS_FRESH say nothing (as before 1.60.0)."""
    if not isinstance(d, dict) or not d.get('ok') or (d.get('age') or 0) > KEY_STATS_FRESH:
        return None, None
    if d.get('workers') == 0:
        return 'down', None
    if d.get('closed') is True or d.get('cooldown') is True:
        prio = account_priority()
        if prio is True:
            return None, None
        r, age = d.get('reopenIn'), d.get('age') or 0
        left = math.ceil(r - age) if isinstance(r, (int, float)) and r - age > 0 else None
        return ('closed' if prio is False else 'busy'), left
    return None, None


def _keys_elsewhere():
    """Whether a send-back's keys can come from something other than GarlicSaves now: a key fallback that is not the
    user's own console (key_fallback_ready), or the user's own PS5 unless its latest answer was no."""
    return key_fallback_ready() or (OWN is not None and _own_answers() is not False)


def key_gate(probe=False):
    """Why a send-back's key request couldn't go out at once now: {'why', 'seconds'} (why: key_service_state's, or
    'unreachable'), or None when it can, or when the keys can come from elsewhere (_keys_elsewhere). probe: ask
    GarlicSaves' public stats first (G.reachable, as key_service_check does: no job, no key request)."""
    if probe and G.key and not _keys_elsewhere() and not G.reachable():
        return {'why': 'unreachable', 'seconds': None}
    st = key_service_state()
    return None if st['ready'] else {'why': st['why'], 'seconds': st['seconds']}


def key_gate_wait():
    """Right before a send-back's PS5 step (job_upload): while a key request couldn't go out at once (key_gate), wait,
    sending nothing, with the page's "Waiting for GarlicSaves before we start the PS5 step" (stage key_gate,
    job.keyGate), for as long as the queue-wait setting lets Save Garage wait (key_gate_cap after it, cancelled on
    Cancel). With that setting off, or for a reason waiting doesn't fix, key_service_busy at once, as before 1.60.0.
    The stats it goes by are the latest Save Garage has; when they are older than KEY_STATS_FRESH they are read
    first (key_gate's probe: signed in, and GarlicSaves the only key source), and every KEY_GATE_PROBE seconds while
    it waits."""
    known = garlic_stats_known()
    g = key_gate(probe=not known.get('ok') or (known.get('age') or 0) > KEY_STATS_FRESH)
    if g is None:
        return 0.0
    if not (G.holds() and g['why'] in KEY_GATE_WAITS):
        raise Fail('key_service_busy', g['why'] + (' %d s' % g['seconds'] if g['seconds'] else ''))
    limit = G.hold_limit()
    t0 = probed = time.monotonic()
    log('Waiting for GarlicSaves before the PS5 step: %s. A PS5 waits only about %d minutes for its transfer keys, so '
        'Save Garage starts the PS5 step once a key request can go out at once. Nothing is sent meanwhile.'
        % (KEY_GATE_WORDS.get(g['why'], g['why']), PS5_KEY_MINUTES))
    stage('key_gate')
    last = g['why']
    try:
        while g is not None:
            with LOCK:
                JOB['keyGate'] = {'why': g['why'], 'seconds': g['seconds'], 'since': t0, 'limit': queue_wait_minutes()}
                JOB['activeMono'] = time.monotonic()
            if g['why'] != last:
                last = g['why']
                log('Still waiting for GarlicSaves before the PS5 step: %s.' % KEY_GATE_WORDS.get(last, last))
            waited = time.monotonic() - t0
            if waited >= limit:
                raise Fail('key_gate_cap', "waited %d min for GarlicSaves before the PS5 step (%s), the most Save "
                           "Garage is set to wait; the PS5 step didn't start"
                           % (max(1, round(waited / 60)), KEY_GATE_WORDS.get(last, last)))
            if CANCEL.wait(KEY_GATE_EVERY):
                raise Fail('cancelled', 'cancelled while waiting for GarlicSaves before the PS5 step')
            now = time.monotonic()
            probe = now - probed >= KEY_GATE_PROBE
            if probe:
                probed = now
            g = key_gate(probe)
    finally:
        with LOCK:
            JOB.pop('keyGate', None)
    waited = time.monotonic() - t0
    log('GarlicSaves can take a key request at once now (after %d min %d s), so the PS5 step starts.'
        % (waited // 60, waited % 60))
    stage('preparing')
    return waited


def relay():
    if RELAY['r'] is None:
        key_fb = _key_fallback(LOCAL_WORKER)            # the key fallback with the pool folded in when it is on
        RELAY['r'] = garlic.OracleRelay(
            G, key_line, wait=key_wait, local=key_fb,
            local_allowed=(key_fb.any_allowed if isinstance(key_fb, poolrouting.KeyChain) else key_backup_allowed),
            first=OWN, first_allowed=own_first_now)
        RELAY['r'].garlic_up = garlic_usable
    return RELAY['r']


def vendor_env(extra=None):
    e = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    e.pop(garlic.DEV_KEY_ENV, None)             # the tools get their keys from the relay, never a worker key
    e.update(extra or {})
    return e


PAIRING_TMP = {'dir': None}
FW_PAIR_RE = re.compile(r'^pairing-([0-9a-fA-F]{8})\.bin$')
GT_PAIR_RE = re.compile(r'^([0-9a-fA-F]{12})-([0-9a-fA-F]{8})$')


def remember_pairing():
    """Whether PS5 pairings are kept in the data folder across restarts (config.json rememberPairing, default True)."""
    return CFG.get('rememberPairing', True) is not False


def session_pairing_dir():
    """Private temp folder for session-only pairings, created on first use and removed on exit."""
    if PAIRING_TMP['dir'] is None:
        d = Path(tempfile.mkdtemp(prefix='savegarage-pairing-'))
        if os.name != 'nt':
            os.chmod(str(d), 0o700)
        PAIRING_TMP['dir'] = d
    return PAIRING_TMP['dir']


def cleanup_session_pairings():
    d = PAIRING_TMP.get('dir')
    PAIRING_TMP['dir'] = None
    if d is not None:
        shutil.rmtree(d, ignore_errors=True)


atexit.register(cleanup_session_pairings)

# awake-161 (GitHub #380, Discord): while a job runs (a save job waiting in GarlicSaves' queue or for the backup service,
# a send-back) or saves are being decrypted in the background, the computer is kept from sleeping (engine/keepawake.py:
# system sleep only, the display may sleep), and let sleep again once the last of them ends, fails or is cancelled, and
# when Save Garage exits (awake_off). state.awake says so to the page. A failing OS call is said once in the job log.
AWAKE = keepawake.KeepAwake(log=lambda m: log(m), enabled=False)     # main() enables it: never in tests
atexit.register(AWAKE.shutdown)


def awake_off():
    """Let the computer sleep again before Save Garage exits or restarts (the os._exit paths skip atexit). Never raises."""
    AWAKE.shutdown()


def _valid_prefix(path):
    try:
        return path.exists() and not path.is_symlink() and path.is_file() and path.stat().st_size == 32
    except OSError:
        return False


def console_dir():
    return DATA / 'consoles' / STATE['console']['hostId']


def prefix_path(persistent=None):
    c = STATE['console']
    keep = remember_pairing() if persistent is None else persistent
    if keep:
        return console_dir() / ('pairing-%s.bin' % c['firmware'])
    return session_pairing_dir() / c['hostId'] / ('pairing-%s.bin' % c['firmware'])


def _existing_prefix(c, persistent=None):
    keep = remember_pairing() if persistent is None else persistent
    if keep:
        p = DATA / 'consoles' / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
    else:
        root = PAIRING_TMP.get('dir')
        if root is None:
            return None
        p = root / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
    return p if _valid_prefix(p) else None


def _has_previous_pairing(c):
    """True if this console has a saved 32-byte pairing for a different firmware version."""
    fw = c['firmware'].upper()
    host = c['hostId'].upper()
    keep = remember_pairing()
    cdir = (DATA / 'consoles' / c['hostId']) if keep else (PAIRING_TMP['dir'] / c['hostId'] if PAIRING_TMP.get('dir') else None)
    if cdir is not None and cdir.is_dir() and not cdir.is_symlink():
        try:
            for entry in cdir.iterdir():
                m = FW_PAIR_RE.match(entry.name)
                if m and m.group(1).upper() != fw and _valid_prefix(entry):
                    return True
        except OSError:
            pass
    if keep:
        gt_root = GT_DIR / 'pairings'
        if gt_root.is_dir() and not gt_root.is_symlink():
            try:
                for entry in gt_root.iterdir():
                    m = GT_PAIR_RE.match(entry.name)
                    if m and m.group(1).upper() == host and m.group(2).upper() != fw and not entry.is_symlink():
                        if _valid_prefix(entry / 'pairing-prefix.bin'):
                            return True
            except OSError:
                pass
    return False


def account_registry(sess, user_id):
    """The account registry values to send back with (lib/Transfer-Metadata/user-registry.json, issue #43): this
    download's when they hold the PS5 user, else those of the newest download from this console that does. A save
    deleted from the PS5 can't be downloaded again, but any later download, even one that found no GTA VI save, reads
    them. None when no download has them."""
    name = Path('lib', 'Transfer-Metadata', 'user-registry.json')
    others = sorted((console_dir() / 'sessions').glob('*/' + name.as_posix()), reverse=True)
    for path in [Path(sess) / name] + others:
        try:
            if json.loads(path.read_text('utf-8')).get(str(user_id).lower()):
                return path
        except (OSError, ValueError, AttributeError):
            continue
    return None


def account_prefix(account_id):
    """The pairing a PS5 gives for its owner's account, worked out from that account's PSN account ID (a decimal number)
    instead: its power request carries SHA-256 of the 8-byte account ID (vendor/poc/dt_backend.power_request_prefix; checked
    against a real pairing). None for anything that isn't a 64-bit decimal number."""
    v = str(account_id or '').strip()
    if not re.fullmatch(r'[0-9]{1,20}', v) or int(v) >= 1 << 64:
        return None
    return hashlib.sha256(int(v).to_bytes(8, 'big')).digest()


# Experimental, for a host that can't take the PS5's pairing connection (Save Garage for Android, where the PS5 may not
# follow other ports): SAVEGARAGE_PSN_ACCOUNT_ID, the console owner's PSN account ID, stands in for a pairing. A download
# connects only out to the PS5, so with it nothing has to reach the phone. Sending back still needs the PS5 to connect in.
PSN_ACCOUNT_PREFIX = account_prefix(os.environ.get('SAVEGARAGE_PSN_ACCOUNT_ID'))


def refresh_paired():
    c = STATE['console']
    if not c:
        STATE['paired'] = False
        STATE['pairingStatus'] = 'unpaired'
        return
    if remember_pairing():
        p = prefix_path(persistent=True)
        if not _valid_prefix(p):                      # reuse a pairing GarlicTransfer already made on this computer
            old = GT_DIR / 'pairings' / ('%s-%s' % (c['hostId'].upper(), c['firmware'].upper())) / 'pairing-prefix.bin'
            if _valid_prefix(old) and not old.parent.is_symlink():
                p.parent.mkdir(parents=True, exist_ok=True)
                write_private(p, old.read_bytes())
        if not _valid_prefix(p) and PSN_ACCOUNT_PREFIX:    # no pairing, but the owner's account ID was given
            p.parent.mkdir(parents=True, exist_ok=True)
            write_private(p, PSN_ACCOUNT_PREFIX)
            log('Paired from the PSN account ID given in the app (Experimental): no pairing connection was needed.')
    paired = _existing_prefix(c) is not None
    STATE['paired'] = paired
    STATE['pairingStatus'] = 'paired' if paired else ('previous' if _has_previous_pairing(c) else 'unpaired')


def set_remember_pairing(remember):
    if not isinstance(remember, bool):
        raise ValueError('remember must be true or false')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
    save_config(rememberPairing=remember)
    with LOCK:
        refresh_paired()


def forget_pairing():
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        c = STATE['console']
        if not c:
            raise Fail('no_console')
        for root in (DATA / 'consoles', PAIRING_TMP.get('dir')):
            if root is None:
                continue
            p = root / c['hostId'] / ('pairing-%s.bin' % c['firmware'])
            try:
                if p.exists() or p.is_symlink():
                    p.unlink()
            except OSError:
                pass
        STATE['paired'] = False
        STATE['pairingStatus'] = 'previous' if _has_previous_pairing(c) else 'unpaired'


# ---------------- background jobs ----------------
class Fail(Exception):
    """part and field: for save_bad_request, the part of the edit that was refused and what in it (savedit.named), which
    the page's message names. slot: the save a refusal is about (save_autosave_too_big: always the Autosave), in the job's
    error, so the page can say which save it was when another one is open (1.51.0: "I'm not editing my autosave")."""
    def __init__(self, code, detail='', part=None, field=None, slot=None, info=None):
        super().__init__(code); self.code, self.detail, self.part, self.field, self.slot = code, detail, part, field, slot
        self.info = info or {}                  # more for the page, in the job's error as it is (disk_full: 'free', 'need')


# ---------------- a full drive, or a data folder this computer won't let Save Garage write in (1.57.0) ----------------
# jriftq (Discord, 1.56.0, Windows): opening the editor ended with "Problem: internal ... OSError(28, 'No space left on
# device')" and a traceback: the drive was full. Any OSError a job, a background decrypt or a request ends with goes
# through os_fail first: a full drive (ENOSPC, EDQUOT; Windows ERROR_DISK_FULL 112, ERROR_HANDLE_DISK_FULL 39) is
# disk_full, with how much is free on the data folder's drive; a write in the data folder refused (EACCES, EPERM: an
# antivirus, Windows' Controlled Folder Access, a file another program holds) is data_folder_denied. A refusal outside
# the data folder, or with no file at all (a port on Linux: the page's own permission card), stays as it was. Before a
# download or a decrypt of one, need_room refuses at once with disk_full when the drive has less than DISK_MIN_FREE left,
# and before an edited or recovered save is written with less than EDIT_MIN_FREE, rather than failing half way.
DISK_FULL_ERRNO = {errno.ENOSPC} | ({errno.EDQUOT} if hasattr(errno, 'EDQUOT') else set())
DISK_FULL_WINERROR = {112, 39}                  # ERROR_DISK_FULL, ERROR_HANDLE_DISK_FULL
DENIED_ERRNO = {errno.EACCES, errno.EPERM}
DISK_MIN_FREE = 500 * 1024 * 1024               # a download, its backup (orig/) and the decrypted copies, with room to spare
EDIT_MIN_FREE = 100 * 1024 * 1024               # an edited or recovered save's folder (at most a few tens of MB)


def disk_free(path=None):
    """The bytes free on the drive that holds path (the data folder by default; its nearest folder that exists), or None
    when that can't be read."""
    p = Path(path or DATA)
    try:
        while not p.exists() and p.parent != p:
            p = p.parent
        return shutil.disk_usage(str(p)).free
    except (OSError, ValueError):
        return None


def _in_data(name, root=None):
    """Whether a file name an OSError gives is in the data folder (or in root). A name in Windows' extended form
    (\\\\?\\C:\\..., winpath) counts as the path it stands for."""
    if not name:
        return False
    try:
        path, data = Path(os.path.abspath(winpath.strip(os.fsdecode(name)))), Path(os.path.abspath(str(root or DATA)))
    except (TypeError, ValueError):
        return False
    return path == data or data in path.parents


def os_error_kind(e):
    """'disk_full', 'data_folder_denied' or None for an exception, or the OSError it was raised from or during."""
    seen = set()
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        if isinstance(e, OSError):
            if e.errno in DISK_FULL_ERRNO or getattr(e, 'winerror', None) in DISK_FULL_WINERROR:
                return 'disk_full'
            if e.errno in DENIED_ERRNO and (_in_data(e.filename) or _in_data(getattr(e, 'filename2', None))):
                return 'data_folder_denied'
        e = e.__cause__ or e.__context__
    return None


def disk_full_fail(what='', free=None, need=DISK_MIN_FREE):
    """Fail('disk_full'): the detail says what was being written and how much is free, info gives the page the free
    bytes ('free', None when unknown) and what Save Garage asks for ('need')."""
    free = disk_free() if free is None else free
    said = '%s; ' % what if what else ''
    room = 'free on the data folder\'s drive: %s' % ('unknown' if free is None else '%d MB' % (free // (1024 * 1024)))
    return Fail('disk_full', '%s%s (%s)' % (said, room, DATA), info={'free': free, 'need': need})


def os_fail(e):
    """The Fail an exception is (os_error_kind), or None when it isn't one of these."""
    kind = os_error_kind(e)
    if kind == 'disk_full':
        return disk_full_fail(repr(e))
    if kind == 'data_folder_denied':
        return Fail('data_folder_denied', '%r (%s)' % (e, DATA))
    return None


# ---------------- a folder that isn't there, or a path too long for Windows (1.57.0) ----------------
# wilmer789. (Discord, Windows in Portuguese, version unknown): decrypting ended with "Error code: internal" and
# FileNotFoundError(2, 'O sistema não pode encontrar o caminho especificado'), Windows' "The system cannot find the path
# specified" (ERROR_PATH_NOT_FOUND, 3, which Python gives as errno 2), and was taken for the GarlicSaves outage. Windows
# says that for a folder that isn't there (removed by a cleaner or an antivirus while Save Garage used it, or never made)
# and for a path past MAX_PATH when long paths aren't on. The paths Save Garage builds that long now use the extended
# form (winpath; slotreuse's caches, the decrypted folders) and curl gets its files by name from their folder
# (garlic.curl_file). What is left ends with data_path_missing, not internal: path_fail names the folder (as scrub
# shows it: no user name) and how long the path was, and the page's card says what to do (a shorter data folder for a
# long one). It is never a GarlicSaves code: no service took part. In a download, a decrypt in the background or an
# encrypted save opened (PATH_JOBS) any such error in the data folder or the temp folder counts; in any other job only
# curl's own (garlic.LocalFileError: it couldn't read the save it was to send or write the answer it got), which
# before ended as garlic_unreachable.
PATH_ERRNO = {errno.ENOENT, errno.ENAMETOOLONG}
PATH_WINERROR = {3, 206}                        # ERROR_PATH_NOT_FOUND, ERROR_FILENAME_EXCED_RANGE
PATH_JOBS = ('download', 'enc-open', 'redecrypt')


def path_error(e, broad=True):
    """The OSError e is, or was raised from or during, that is a path this computer couldn't find (path_fail), else
    None. broad: any such error on a file in the data folder or the temp folder (or with no file named, when Windows
    said path not found); else only curl's (garlic.LocalFileError)."""
    seen = set()
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        if isinstance(e, garlic.LocalFileError):
            return e
        if broad and isinstance(e, OSError):
            win = getattr(e, 'winerror', None)
            if e.errno in PATH_ERRNO or win in PATH_WINERROR:
                names = [n for n in (e.filename, getattr(e, 'filename2', None)) if n]
                if any(_in_data(n) or _in_data(n, tempfile.gettempdir()) for n in names) or (not names and win in PATH_WINERROR):
                    return e
        e = e.__cause__ or e.__context__
    return None


def path_fail(e, broad=True):
    """Fail('data_path_missing') for an error path_error finds, else None. info: the folder (scrubbed: <data> for the
    data folder, ~ for the home folder), the path's length, and long: whether it is at or past what Windows takes
    (winpath.LONG_AT, ERROR_FILENAME_EXCED_RANGE, ENAMETOOLONG). curl that couldn't write its answer on a drive with less
    than DISK_MIN_FREE left is disk_full."""
    err = path_error(e, broad)
    if err is None:
        return None
    name = err.filename or getattr(err, 'filename2', None) or ''
    name = winpath.strip(os.fsdecode(name)) if name else ''
    if isinstance(err, garlic.LocalFileError) and err.writing:
        free = disk_free()
        if free is not None and free < DISK_MIN_FREE:
            return disk_full_fail(repr(err), free)
    long = (getattr(err, 'winerror', None) == 206 or err.errno == errno.ENAMETOOLONG
            or bool(name) and winpath.WINDOWS and winpath.too_long(name))
    folder = scrub(os.path.dirname(name)) if name else ''
    detail = '%r: %s' % (err, scrub(name) if name else 'no file named')
    return Fail('data_path_missing', detail, info={'folder': folder[:240], 'length': len(name) if name else None,
                                                   'long': bool(long)})


PATH_INFO = ('folder', 'length', 'long')       # what a data_path_missing error carries for the page


def need_room(what, need=DISK_MIN_FREE):
    """Refuse with disk_full, before anything is written, when the data folder's drive has less than need free. A drive
    whose free space can't be read goes on (a failed write still ends as disk_full)."""
    free = disk_free()
    if free is not None and free < need:
        log('Only %d MB free on the data folder\'s drive, %d MB needed: %s not started' % (free // 2 ** 20, need // 2 ** 20, what))
        raise disk_full_fail('not enough room for ' + what, free, need)


# 1.57.0 (fishman3757, Discord, 1.56.0, Windows, PS5): Send back stopped at "preparing" with tool_failed and dt_metadata's
# traceback, "OSError: [Errno 28] No space left on device": a PS5 tool (a process of its own, or a thread in process-free
# mode) ends with its error as text, never as an exception here, so os_fail never saw it. tool_os_fail reads that text
# for the same errors: a full drive ([Errno 28], ENOSPC, EDQUOT, [WinError 112] or [WinError 39], their messages, or
# SQLite's "database or disk is full") is disk_full, and a write refused ([Errno 13], [Errno 1], [WinError 5]) on a file
# in the data folder is data_folder_denied (a tool's relative names are in the data folder: it runs there). Anything else
# stays the tool's own error. run_tool and the download worker's error go through it.
TOOL_FULL = re.compile(r'\[Errno (?:%s)\]|\[WinError (?:%s)\]|OSError\((?:%s),|\bENOSPC\b|\bEDQUOT\b|No space left on device'
                       r'|Disk quota exceeded|not enough space on the disk|The disk is full|database or disk is full'
                       % ('|'.join(map(str, sorted(DISK_FULL_ERRNO))), '|'.join(map(str, sorted(DISK_FULL_WINERROR))),
                          '|'.join(map(str, sorted(DISK_FULL_ERRNO)))), re.I)
TOOL_DENIED = re.compile(r'\[Errno (?:%s)\]|\[WinError 5\]' % '|'.join(map(str, sorted(DENIED_ERRNO))))
TOOL_NAME = re.compile(r"""'((?:[^'\\\n]|\\.)+)'|"((?:[^"\\\n]|\\.)+)\"""")


def _tool_names(line):
    """The file names a tool's error line gives (as Python prints them: quoted, backslashes doubled), as absolute paths."""
    names = []
    for m in TOOL_NAME.finditer(line):
        name = m.group(1) if m.group(1) is not None else m.group(2)
        names.append(os.path.join(str(DATA), name.replace('\\\\', '\\')))
    return names


def tool_os_fail(text):
    """The Fail a PS5 tool's output says it ended with (disk_full, data_folder_denied; tool_os_fail above), or None."""
    lines = [s.strip() for s in (text or '').splitlines() if s.strip()]
    full = [s for s in lines if TOOL_FULL.search(s)]
    if full:
        return disk_full_fail(full[-1][-200:])
    for s in reversed(lines):
        if TOOL_DENIED.search(s) and any(_in_data(n) for n in _tool_names(s)):
            return Fail('data_folder_denied', '%s (%s)' % (s[-200:], DATA))
    return None


# 1.59.0 (GitHub #333, jamjam915, 1.58.0, Windows, PS5): Send back ended with upload_failed, "process ended", and the card
# blamed the network (a cable, not a guest Wi-Fi), but the log said the send tool itself had stopped while it waited for
# the PS5: "[dt] Traceback ... PermissionError: [Errno 13] Permission denied". Nothing had been sent. The tool hadn't
# printed anything since its prompt, so it ended in its setup: a listener on TCP 1005 or 1004 (bind or listen), before
# "[tcp] source listening". The traceback's frames, which would have said which, were left out of the log. Now:
# - dt_source says what a setup step that failed was refused (SETUP_TAG: the operation, the port or the file, the errno and
#   the Windows error), and a whole traceback of the tool goes into the job's log, frames too;
# - a refusal (EACCES, EPERM, WinError 5 or 10013, Winsock's WSAEACCES: a port Windows reserved for Hyper-V, WSL or
#   Docker, a port another program holds for itself, an antivirus) ends the send with send_permission, not
#   upload_failed: its card says nothing was sent, what was refused, and the steps for that.
DT_SETUP = '[setup] '                           # dt_source.SETUP_TAG
DENIED_WINERROR = {5, 10013}                     # ERROR_ACCESS_DENIED, WSAEACCES
SEND_DENIED = re.compile(r'\bPermissionError\b|\[Errno (?:%s)\]|\[WinError (?:5|10013)\]'
                         % '|'.join(map(str, sorted(DENIED_ERRNO))))
DT_PROMPT = re.compile(r'^(?:\[dt\] )+')
DT_ROLES = {'command': 'the command port', 'data': 'the data port', 'discovery': 'the search port', 'log': 'its log file'}


def send_denied(line):
    """What a line of the send tool (dt_source) says it was refused, as {'kind': 'port', 'file' or 'unknown', 'op', 'port',
    'proto', 'role', 'path' (scrubbed), 'errno', 'winerror', 'message'} (the keys it knows), or None for any other line:
    its SETUP_TAG line for a setup step a refusal ended, or an error line with a refusal in it (a traceback's last line,
    a session that ended on a file it couldn't open). Its prompt ("[dt] ", from its console thread, on a pipe) can come
    first on the line: it is no part of it."""
    line = DT_PROMPT.sub('', line.strip())
    if line.startswith(DT_SETUP):
        try:
            got = json.loads(line[len(DT_SETUP):])
        except ValueError:
            return None
        if not isinstance(got, dict):
            return None
        refused = got.get('errno') in DENIED_ERRNO or got.get('winerror') in DENIED_WINERROR or got.get('type') == 'PermissionError'
        if not refused:
            return None
        out = {k: got[k] for k in ('op', 'role', 'proto', 'errno', 'winerror') if isinstance(got.get(k), (str, int))}
        if isinstance(got.get('port'), int):
            out['port'] = got['port']
        if isinstance(got.get('path'), str) and got['path']:
            out['path'] = scrub(got['path'])[:200]
        if isinstance(got.get('message'), str):
            out['message'] = scrub(got['message'])[:160]
        out['kind'] = 'file' if 'path' in out else 'port' if 'port' in out else 'unknown'
        return out
    if not SEND_DENIED.search(line):
        return None
    names = _tool_names(line)
    m = re.search(r'\[(Errno|WinError) (\d+)\]', line)
    out = {'kind': 'file', 'op': 'open', 'path': scrub(names[-1])[:200]} if names else {'kind': 'unknown'}
    if m:
        out['errno' if m[1] == 'Errno' else 'winerror'] = int(m[2])
    return out


# portleft-160: a listener of the send tool whose port is in use says so on its SETUP_TAG line (bind, errno EADDRINUSE:
# 98 on Linux, 48 on a Mac, WSAEADDRINUSE 10048 on Windows). Only that, or an address-in-use error outside a connection's
# end, is port_in_use: "[data] connection ended: ... [WinError 10048]" is a connection the tool made (to the key relay)
ADDR_IN_USE = {errno.EADDRINUSE, 98, 48, 10048}
SESSION_ENDS = ('[data] connection ended', '[data] session ended', '[cmd] session ended')


def setup_busy(line):
    """What a SETUP_TAG line of the send tool says was in use ({'op', 'role', 'proto', 'port'}), or None."""
    line = DT_PROMPT.sub('', line.strip())
    if not line.startswith(DT_SETUP):
        return None
    try:
        got = json.loads(line[len(DT_SETUP):])
    except ValueError:
        return None
    if not isinstance(got, dict) or not (got.get('errno') in ADDR_IN_USE or got.get('winerror') == 10048):
        return None
    out = {k: got[k] for k in ('op', 'role', 'proto') if isinstance(got.get(k), str)}
    if isinstance(got.get('port'), int):
        out['port'] = got['port']
    return out


def port_words(d):
    return ('port %s %d (%s)' % (d.get('proto', 'tcp').upper(), d['port'], DT_ROLES.get(d.get('role'), d.get('role') or 'a port'))
            if isinstance(d.get('port'), int) else DT_ROLES.get(d.get('role'), 'a port it needs'))


def port_in_use_fail(line, busy=None):
    """port_in_use for the send tool, with what was in use and, when it is Save Garage's own send tool left over from an
    earlier send-back (leftover_send_tools), its process: the card then offers to end it and try again."""
    info = {}
    if busy and isinstance(busy.get('port'), int):
        info['port'] = busy['port']
    left = leftover_send_tools()
    if left:
        info['ownTool'] = {'pid': left[0].pid}
        log('The PS5 connection is held by a send tool Save Garage started for an earlier send-back (process %d), still '
            'running.' % left[0].pid)
    return Fail('port_in_use', line, info=info)


def denied_words(d):
    """A send_denied record in words, for the job's log and the error's detail."""
    what = ('port %s %d (%s)' % (d.get('proto', 'tcp').upper(), d['port'], DT_ROLES.get(d.get('role'), d.get('role') or 'a port'))
            if d['kind'] == 'port' else 'file %s' % d['path'] if d['kind'] == 'file' else 'something it needed (the error did not say what)')
    op = d.get('op')
    code = ', '.join(x for x in ('[Errno %d]' % d['errno'] if 'errno' in d else '',
                                 '[WinError %d]' % d['winerror'] if 'winerror' in d else '') if x)
    return '%s%s%s%s' % ('%s refused on ' % op if op else 'refused: ', what, (': ' + code) if code else '',
                         (' ' + d['message']) if d.get('message') else '')


def write_whole(path, data, sync=False):
    """Write a file so it is either whole or not there: a temporary file next to it, then renamed over it. A write that
    fails (a full drive) leaves the earlier file, or none, never half of one. sync: on the disk itself before it is renamed
    and the rename after it (fsync), so a power cut can't leave it empty either (what swap_in writes)."""
    path = Path(path)
    tmp = path.with_name('.%s.%s.part' % (path.name, secrets.token_hex(4)))
    try:
        with open(tmp, 'wb') as f:
            f.write(data if isinstance(data, bytes) else data.encode('utf-8'))
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    if sync:
        sync_dir(path.parent)


def sync_dir(path):
    """fsync a folder, so the renames in it are on the disk; where a folder can't be (Windows), nothing."""
    if os.name == 'nt':
        return
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def sync_tree(path):
    """fsync every file and folder in path, as far as it can be: what a swap plan says is whole is then whole after a
    power cut, not just in the cache."""
    for root, dirs, names in os.walk(path):
        for name in names:
            try:
                fd = os.open(os.path.join(root, name), os.O_RDWR if os.name == 'nt' else os.O_RDONLY)
            except OSError:
                continue
            try:
                os.fsync(fd)
            except OSError:
                pass
            finally:
                os.close(fd)
        sync_dir(root)


def _beside(path, tag):
    """.<name>.<tag> next to path: what a swap stages (part) or keeps until it is done (old)."""
    return path.with_name('.%s.%s' % (path.name, tag))


def _remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def stage_folder(src, dest, fill=None):
    """A copy of the folder src made next to dest (.<name>.part) and changed by fill(copy) when given (its answer is
    returned), for swap_in to put in dest's place. Anything that can fail (a full drive, a check the encrypt needs) runs
    here, on the copy: a failure leaves dest, and all that goes with it, as it was, and no half-made copy. What an earlier
    swap cut short left in dest's folder is settled first (settle_swaps)."""
    dest = Path(dest)
    dest.parent.mkdir(exist_ok=True)
    settle_swaps(dest.parent)
    work = _beside(dest, 'part')
    try:
        shutil.copytree(src, work)
        return fill(work) if fill else None
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def swap_in(folder, files, mark):
    """1.57.0 (issue #276): an edited save's folder staged by stage_folder, what its edits were (files: {path: text, or
    None for a file to remove}) and its mark (made last), put in place together or not at all. Each new file is written
    whole beside its place first and a plan (.<folder>.swap.json) says what goes where; then only renames are left, the
    mark's last. A failure before the plan is written changes nothing; one after it is undone here (undo_swap), and a
    power cut is finished as Save Garage starts (settle_swaps), the new folder being whole by then. Until 1.57.0 the
    folder was swapped first and the checks ran after it, so a failed second edit left its folder marked to be sent with
    the first edit's changes on the page. Everything staged, then the plan, is on the disk (fsync) before the first rename:
    a plan a power cut left is never empty, nor are the parts it points to."""
    folder = Path(folder)
    parts = [folder] + list(files) + [mark]
    plan = _beside(folder, 'swap.json')
    try:
        sync_tree(_beside(folder, 'part'))
        for path, text in files.items():
            if text is not None:
                write_whole(_beside(path, 'part'), text, sync=True)
        write_whole(_beside(mark, 'part'), '1', sync=True)
        write_whole(plan, json.dumps({'parts': [p.name for p in parts],
                                      'put': [p.name for p in parts if files.get(p, '') is not None],
                                      'had': [p.name for p in parts if p.exists() or p.is_symlink()]}), sync=True)
    except BaseException:
        for path in [plan] + [_beside(path, 'part') for path in parts]:     # the plan first: never one without its parts
            try:
                _remove(path)
            except OSError:
                pass
        raise
    try:
        _put_in(plan)
    except BaseException:
        try:
            undo_swap(plan)
        except OSError as e:                    # left for settle_swaps, as after a power cut
            log('Could not undo an unfinished save of %s: %s' % (folder.name, e))
        raise
    _drop_old(plan)                             # all in: from here a failure is only something left to clear


class BadPlan(ValueError):
    """A swap plan that can't be read (empty or cut short by a power cut before 1.57.0 wrote it to the disk)."""


def _swap_plan(plan):
    try:
        p = json.loads(plan.read_text('utf-8'))
        parts, put, had = p['parts'], p['put'], p['had']
        names = [*parts, *put, *had]
        if not parts or not all(isinstance(n, str) and n and n not in ('.', '..') and '/' not in n and '\\' not in n
                                for n in names):
            raise ValueError('names it can not have')
    except (ValueError, KeyError, TypeError) as e:
        raise BadPlan('%s: %s' % (plan.name, e)) from e
    return [plan.parent / n for n in parts], set(put), set(had)


def _put_in(plan):
    """finish_swap's renames: the earlier mark set aside first, then the folder, the files and the new mark last, each
    renamed over what was there (kept as .<name>.old until all are in), a file the edits drop set aside too. Done again
    after a power cut, it goes on from where it stopped."""
    parts, put, _ = _swap_plan(plan)

    def retire(path):
        if path.exists() or path.is_symlink():
            old = _beside(path, 'old')
            _remove(old)
            path.rename(old)
    mark = parts[-1]
    if _beside(mark, 'part').exists():          # nothing waits to be sent while the parts change
        retire(mark)
    for path in parts:
        new = _beside(path, 'part')
        if path.name not in put:
            retire(path)
        elif new.exists():
            retire(path)
            new.rename(path)


def _drop_old(plan):
    """What _put_in set aside (.<name>.old, a file the edits drop among them) removed, and only then the plan: a power
    cut on the way leaves the plan, so startup finishes the clearing (finish_swap) and never puts back a dropped file as
    if the swap had been cut before its renames. Something that can't be removed (a file another program holds) keeps
    the plan for the next time; nothing fails for it. True when all is cleared."""
    try:
        parts = _swap_plan(plan)[0]
        sync_dir(plan.parent)                   # the renames on the disk before the plan goes
        left = []
        for path in parts:
            try:
                _remove(_beside(path, 'old'))
            except OSError as e:
                left.append('%s (%s)' % (path.name, e))
        if not left:
            plan.unlink()
            sync_dir(plan.parent)
            return True
        log('Could not clear what the save of %s set aside, left for the next start: %s' % (parts[0].name, ', '.join(left)))
    except OSError as e:
        log('Could not clear the plan of a finished save, left for the next start: %s' % e)
    return False


def finish_swap(plan):
    """Put in place what swap_in staged (its plan, _put_in), then clear what was set aside (_drop_old). Done again after a
    power cut, at any point, it goes on from where it stopped."""
    _put_in(plan)
    _drop_old(plan)


def undo_swap(plan):
    """Put back what was there before swap_in's plan began (finish_swap failed half way). The plan is first renamed to
    .<folder>.unswap.json, so an undo a power cut stops is done to the end at startup, not finished the other way."""
    undo = plan.with_name('.%s.unswap.json' % plan.name[1:].rsplit('.', 2)[0])
    if plan != undo and plan.exists():
        os.replace(plan, undo)
        sync_dir(plan.parent)
    parts, _, had = _swap_plan(undo)
    for path in reversed(parts):
        old = _beside(path, 'old')
        if old.exists() or old.is_symlink():
            _remove(path)
            old.rename(path)
        elif path.name not in had:
            _remove(path)
        _remove(_beside(path, 'part'))
    sync_dir(plan.parent)
    undo.unlink()


def _settle_bad_plan(plan, err):
    """A plan that can't be read is taken as no plan: if anything it staged is still waiting (.part), it hadn't all gone
    in, so what it set aside (.old) is put back over it, the earlier save whole; if not, every rename was done and only
    the set-aside copies are left to clear. Either way the plan goes, so Save edits and Re-pack work again."""
    name = plan.name[1:].rsplit('.', 2)[0]
    mine = [p for p in plan.parent.iterdir() if p.name.startswith('.%s.' % name) and p.name.endswith(('.old', '.part'))]
    staged = [p for p in mine if p.name.endswith('.part')]
    for old in mine:
        if old.name.endswith('.old'):
            path = old.with_name(old.name[1:-len('.old')])
            if staged:
                _remove(path)
                old.rename(path)
            else:
                _remove(old)
    for left in staged:
        _remove(left)
    plan.unlink()
    sync_dir(plan.parent)
    log('A save plan for %s could not be read (%s); %s.' % (name, err, 'the earlier save was put back' if staged
                                                                     else 'its save was already in, set-aside copies cleared'))
    return ('put back %s as it was before (its plan could not be read)' % name if staged
            else 'finished saving the edits of %s (its plan could not be read)' % name)


def settle_swaps(mod):
    """What a swap cut short (a power cut, Save Garage closed) left in a download's mod/ folder, settled: one whose plan
    was written has its new parts whole, so it is finished (finish_swap); one being undone is undone to the end; one whose
    plan can't be read is put back, or cleared if it was all in (_settle_bad_plan); otherwise each part set aside
    (.<name>.old) comes back where its place is empty, and what was staged (.<name>.part) goes. Returns what was done,
    as log lines."""
    done = []
    mod = Path(mod)
    if not mod.is_dir() or mod.is_symlink():
        return done
    plans = [(p, undo_swap, 'put back %s as it was before') for p in sorted(mod.glob('.*.unswap.json'))]
    plans += [(p, finish_swap, 'finished saving the edits of %s') for p in sorted(mod.glob('.*.swap.json'))]
    for plan, settle, said in plans:
        if not plan.is_file():
            _remove(plan)
            continue
        try:
            settle(plan)
            done.append(said % plan.name[1:].rsplit('.', 2)[0])
        except BadPlan as e:
            done.append(_settle_bad_plan(plan, e))
    for old in sorted(mod.glob('.*.old')):
        path = old.with_name(old.name[1:-len('.old')])
        if path.exists() or path.is_symlink():
            _remove(old)
        else:
            old.rename(path)
            done.append('put back %s as it was before' % path.name)
    for left in sorted(mod.glob('.*.part')):
        _remove(left)
    return done


def settle_all_swaps():
    """settle_swaps for every download and recovery copy on this computer, as Save Garage starts (main): a save whose
    edits were being saved when it was closed is then either as it was or saved whole, never a mix. Says in the log
    what it did."""
    for mod in sorted([*DATA.glob('consoles/*/sessions/*/mod'), *DATA.glob('consoles/*/sessions/*/recoveries/*/mod')]):
        try:
            for line in settle_swaps(mod):
                log('Save cut short in %s: %s.' % (mod.parent.name, line))
        except (OSError, ValueError, KeyError) as e:
            log('Could not settle a save cut short in %s: %s' % (mod.parent.name, e))


def copy_whole(src, dst):
    """shutil.copyfile, whole or not at all (write_whole's way)."""
    dst = Path(dst)
    tmp = dst.with_name('.%s.%s.part' % (dst.name, secrets.token_hex(4)))
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


# A decrypt or encrypt job GarlicSaves turned down (garlic.GarlicRefused) ends with these codes; an invalid request is 'internal'.
# An HTTP 5xx or a save job that times out ends with garlic_unavailable. No answer at all after the tries garlic.py
# makes ends with garlic_unreachable.
GARLIC_REFUSED = {'rate_limited': 'garlic_rate_limited', 'key_disabled': 'garlic_key_disabled'}
# A save job the worker ran and failed (garlic.JobFailed, from GarlicSaves, the backup service or the PS5 helper) whose
# message is known gets its own code; any other stays 'internal' with its traceback. 'Cannot finalize the populated CoW
# image' is the encrypt worker's last step (GarlicTransfer worker.c, chives_ppr_convert_cow): the filled image could not
# be grown to its size and given its system region on the worker's console. What Save Garage sends is checked for that
# step before it goes (encsave.check_cow: enc_cow_layout, and from 1.57.0 enc_cow_size for a data region the worker
# can't finish, which normalize_allocation fixes on a geometry it knows), so this one is the worker's; nothing was made
# or changed.
JOB_FAILED_CODES = (('populated CoW image', 'enc_cow_failed'),)
# 1.59.1: the endings after which GarlicSaves may still have the job (garlic.Garlic.kept_job): the error says so (kept),
# and the next try of the same save checks that job first instead of sending a new one.
KEPT_CODES = ('garlic_result_pending', 'garlic_queue_cap', 'garlic_unavailable', 'garlic_unreachable', 'backup_unreachable')


def kept_info(e):
    """{'kept': GarlicSaves' job ID} when error e leaves a GarlicSaves job kept for the next try, else None."""
    jid = getattr(e, 'garlic_job', None)
    if not jid:
        return None
    holds = getattr(G, 'holds_job', None)
    try:
        if holds is None or not holds(jid):
            return None
    except Exception:
        return None
    return {'kept': garlic.job_text(jid)}


def job_failed_code(error):
    """The code for a garlic.JobFailed whose message is known (JOB_FAILED_CODES), else None."""
    text = str(error)
    return next((code for known, code in JOB_FAILED_CODES if known in text), None)


# A job's endings that stay as they are when a relay refused a request of the job for this computer's clock (start_job's
# clock_first): a Cancel, and the player's own steps or the save, which no service caused.
CLOCK_KEEPS = ('cancelled', 'backup_clock', 'busy', 'not_signed_in', 'not_paired', 'no_console', 'no_session', 'no_change',
               'nothing_to_upload', 'no_gta_save', 'no_story_slot', 'no_pending_download', 'disk_full', 'data_folder_denied',
               'data_path_missing', 'send_permission', 'console_settings_ticked')


def start_job(kind, fn, slots=None, target=None):
    """slots: the save files a Save edits or an undo job is for (state.job.slotFiles), so the page says its progress, its
    outcome and its error for those saves only, and never for another save opened since (1.57.0, pendslot-157: a manual
    save's bar said the Autosave's "Edits saved and ready to send" while the manual save's edits weren't saved yet).
    None for every other job. target (retrydec-161): what a redecrypt job decrypts (state.job.target, {'backup': the
    download's "<console>/<date>", 'save': the story save asked for or None}), so the page shows it by that download."""
    with LOCK:
        if JOB['status'] == 'running' or RESTART.is_set():      # nothing new starts while Save Garage restarts
            raise Fail('busy')
        JOB.update(id=JOB['id'] + 1, kind=kind, status='running', stage='starting', needPower=False, progress=None, error=None, hint=None, accounts=None,
                   wait=None, log=[], accountSaid=False, slotFile=None, slotFiles=list(slots) if slots else None, target=target, slotIndex=None, slotCount=None, keyBusy=False, backup=[], crypto={},
                   skipped=None, saved=None,
                   started=time.time(), stageSince=time.time(), timings=[], startedMono=time.monotonic(), queueWait=None,
                   ps5=None, ps5Answer=None, activeMono=time.monotonic())
        JOB.pop('worker', None)                 # what the user's own PS5 did, only once it did something (own_did)
        JOB.pop('keyNote', None)                # a send-back that skipped the line for the other key sources
        CANCEL.clear()
        job_id = JOB['id']
    LINE.warm()                                 # the Save Garage line's light, read now so no GarlicSaves job waits for it
    t0 = time.monotonic()

    def clock_first(code, detail):
        """1.55.0: when one of Save Garage's relays refused a request of this job for this computer's clock (HTTP 401,
        garlic.ClockRefused, either relay), the job ends with backup_clock whatever else failed after it (GarlicSaves'
        error, a timeout): the clock is the cause the player can fix. A Cancel stays a Cancel, and so do the endings that
        are about the player's own steps or the save, not a service (CLOCK_KEEPS)."""
        keep = code in CLOCK_KEEPS or code.startswith('save_')
        clock = garlic.clock_refused_since(t0) if not keep else None
        if clock is None:
            return code, detail
        log('Ended with %s %s; a refusal for this computer\'s clock came first' % (code, detail))
        return 'backup_clock', '%s; then %s' % (clock, code)

    def failed(code, detail, part=None, field=None, slot=None, info=None):
        with LOCK:
            if not mine():                      # ended already by the stale-job check: it said what happened
                return
        code, detail = clock_first(code, detail)
        log('FAIL %s %s' % (code, detail))
        error = {'code': code, 'detail': scrub(detail)[:300]}
        if code == 'disk_full' and info:        # the bytes free on the data folder's drive, and what Save Garage asks for
            error.update({k: info[k] for k in ('free', 'need') if k in info})
        if code == 'save_autosave_too_big' and info:  # how big the Autosave would get, and its limit (patch_prepare)
            error.update({k: info[k] for k in ('size', 'limit', 'before') if isinstance(info.get(k), int)})
        if code == 'data_path_missing' and info:  # the folder that wasn't there and how long its path was (path_fail)
            error.update({k: info[k] for k in PATH_INFO if k in info})
        if code == 'port_in_use' and info:     # portleft-160: the port, and Save Garage's own left-over send tool
            if isinstance(info.get('port'), int):
                error['port'] = info['port']
            if isinstance(info.get('ownTool'), dict) and isinstance(info['ownTool'].get('pid'), int):
                error['ownTool'] = {'pid': info['ownTool']['pid']}
        if code == 'send_permission' and info and isinstance(info.get('refused'), dict):   # what the send tool was refused (#333)
            error['refused'] = {k: v for k, v in info['refused'].items() if k in ('kind', 'op', 'port', 'proto', 'role', 'path', 'errno', 'winerror')}
        if code == 'console_settings_ticked' and info:  # consettings-161: whether save files went across before
            error['afterFiles'] = bool(info.get('afterFiles'))
            error.update({k: info[k] for k in ('files', 'total') if isinstance(info.get(k), int)})
        if slot:                                # the save the refusal is about (Fail.slot)
            error['slot'] = str(slot)[:80]
        if info and info.get('kept'):           # 1.59.1: GarlicSaves still has the job; Try again checks it first
            error['kept'] = True
            log('GarlicSaves job %s is kept: Try again checks it first and sends no new job' % info['kept'])
        if part:                                # the part of the edit a save_bad_request was about, and what in it (savedit.named)
            error['part'] = str(part)[:80]
            if field:
                error['field'] = scrub(field)[:120]
        if code in LIMIT_CODES and G.limited():  # when the rate limit ends (issue #49: GarlicSaves can ask for an hour)
            error['until'] = round(time.time() + G.limit_left())
        with LOCK:
            if mine():
                JOB.update(status='error', error=error, needPower=False, accounts=None, wait=None)

    def mine():
        """Under LOCK: whether JOB is still this job, running. Not once the stale-job check ended it (reap_stale_job),
        nor when another job started after that: a worker that comes back late changes nothing then."""
        return JOB['id'] == job_id and JOB['status'] == 'running'

    def internal(e):                            # an error with no code: its traceback, unless the clock explains it
        log_traceback(e)
        if garlic.clock_refused_since(t0) is not None:
            return failed('internal', internal_detail(e, kind))
        with LOCK:
            if mine():
                JOB.update(status='error', error={'code': 'internal', 'detail': internal_detail(e, kind)}, needPower=False, accounts=None)

    def run():
        try:
            with AWAKE.keep():                  # awake-161: the computer doesn't sleep while the job runs
                run_job()
        finally:
            scans_changed()                     # statespeed-161: a download, a send-back or saved edits: read again
            line_turn_end()                     # the Save Garage line hears how a transfer turn went
            give_back_data()                    # started with sudo: the job's downloads and backups stay the user's

    def run_job():
        try:
            fn()
            with LOCK:
                _stage_ended(time.time())
            remember_stage_times()              # before the job reads as done, so the next one has them
            with LOCK:
                if mine():
                    JOB.update(status='done', needPower=False, accounts=None)
        except Fail as e:
            failed(e.code, e.detail, e.part, e.field, e.slot, e.info)
        except garlic.NotSignedIn:              # a backstop: no job that needs the key starts without one, and Sign out waits
            failed('not_signed_in', '')
        except garlic.Cancelled:                # Cancel while a GarlicSaves save job was waited for
            failed('cancelled', '')
        except garlic.GarlicRefused as e:       # its text is the HTTP status and the wait, never GarlicSaves' words
            failed(GARLIC_REFUSED.get(e.reason, 'internal'), e)
        except garlic.ResultPending as e:       # 1.59.1: GarlicSaves finished; its result didn't come through (kept)
            failed('garlic_result_pending', e, info=kept_info(e))
        except garlic.FrontDown as e:           # 1.61.0: the backup service's web server kept answering with its own error
            failed('backup_unreachable', e, info=kept_info(e))
        except garlic.QueueWaitOver as e:      # GitHub #253: waited in GarlicSaves' queue as long as the setting allows
            failed('garlic_queue_cap', e, info=kept_info(e))
        except (garlic.Unavailable, garlic.JobTimedOut) as e:
            failed('garlic_unavailable', e, info=kept_info(e))
        except garlic.Redirected as e:          # 1.60.0: something on the network answered with a redirect, never followed
            failed('garlic_redirected', e)
        except garlic.NetworkError as e:        # no answer at all, after the tries garlic.py makes: the connection or GarlicSaves
            failed('tls_revocation_check' if garlic.revocation_error(e) else 'garlic_unreachable', e, info=kept_info(e))
        except garlic.JobFailed as e:           # the worker's own message, when it is a known one (job_failed_code)
            code = job_failed_code(e)
            if code is None:
                internal(e)
            else:
                failed(code, str(e))
        except Exception as e:
            coded = os_fail(e)                  # a full drive, a data folder Windows won't let it write in: said plainly
            if coded is None:                   # a folder that isn't there, a path too long for Windows (path_fail)
                coded = path_fail(e, broad=kind in PATH_JOBS)
            if coded is None:
                internal(e)
            else:
                log_traceback(e)
                failed(coded.code, coded.detail, info=coded.info)
        except BaseException as e:              # noqa: B036 (1.57.0) a stopped thread still ends its job, never "running" for ever
            failed('job_lost', 'the task stopped (%s)' % type(e).__name__)
        finally:
            with LOCK:
                current = JOB['id'] == job_id
            if current:                         # never the process of a job that started after this one was ended
                kill_proc()
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    with LOCK:                                  # once it runs: a thread not started yet reads as gone
        JOB_THREAD.update(t=worker, id=job_id)
    return job_id


# 1.57.0 (Discord, a Mac on 1.56.0: Send over IPv4 stayed greyed out after a send that stalled): a job that reads as
# running while nothing runs it any more is ended, with what happened, so the page never waits on it for ever: its worker
# thread is gone, or a send-back waiting for the PS5 (UPLOAD_WAITS) did nothing for well over UPLOAD_IDLE (the send-back
# ends itself after UPLOAD_IDLE; this is for one whose worker got stuck). Checked on each state poll.
JOB_THREAD = {'t': None, 'id': None}
STALE_GRACE = 600


def reap_stale_job(now=None):
    """End a running job whose worker is gone or that has done nothing for far too long (see JOB_THREAD). Returns the
    error code it was ended with, or None."""
    now = time.monotonic() if now is None else now
    with LOCK:
        if JOB['status'] != 'running':
            return None
        t = JOB_THREAD['t'] if JOB_THREAD['id'] == JOB['id'] else None
        quiet = now - (JOB.get('activeMono') or now)
        if t is not None and not t.is_alive():
            code, detail = 'job_lost', 'the task stopped without finishing (at %s)' % (JOB.get('stage') or 'its start')
        elif JOB.get('kind') == 'upload' and JOB.get('stage') in UPLOAD_WAITS and quiet > UPLOAD_IDLE + STALE_GRACE:
            code, detail = 'upload_no_ps5', idle_detail(int(quiet // 60), JOB.get('ps5'))
        else:
            return None
        JOB['log'].append({'t': round(time.time(), 1), 'm': 'FAIL %s %s (ended by the stale-task check)' % (code, detail)})
        JOB.update(status='error', error={'code': code, 'detail': detail[:300]}, needPower=False, accounts=None, wait=None)
    CANCEL.set()                                # a worker still waiting somewhere stops at its next check
    kill_proc()
    return code


def stage(s, **kw):
    with LOCK:
        now = time.time()
        if s != JOB.get('stage') or kw.get('slotIndex', JOB.get('slotIndex')) != JOB.get('slotIndex'):
            _stage_ended(now)
            JOB['stageSince'] = now
        JOB.update(stage=s, **kw)
    log('stage: ' + s)


# ---------------- how long a save takes, for the page's estimate (1.53.0) ----------------
# The time each stage of a Save edits job took, the last STAGE_TIMES_KEEP of each, kept in <DATA>/stage-times.json (only
# seconds: nothing about the save). public_state turns them into state.job.estimate while a save of one file runs:
# about how long is left, from this computer's own recent saves, or None until there is one of each stage.
STAGE_TIMES = None
STAGE_TIMES_KEEP = 8
TIMED_STAGES = ('patching', 'encrypting', 'importing')


def _stage_ended(now):
    """Under LOCK: the stage that ends now, with how long it took, in JOB['timings'] (a Save edits job of one save)."""
    if JOB.get('kind') == 'patch' and JOB.get('stage') in TIMED_STAGES and (JOB.get('slotCount') or 1) == 1 \
            and JOB.get('stageSince'):
        JOB.setdefault('timings', []).append((JOB['stage'], max(0.0, now - JOB['stageSince'])))


def stage_times():
    """{stage: [seconds, ...]} of the last Save edits jobs (stage-times.json), read once."""
    global STAGE_TIMES
    if STAGE_TIMES is None:
        try:
            got = json.loads((DATA / 'stage-times.json').read_text('utf-8'))
            STAGE_TIMES = {k: [float(x) for x in got.get(k, [])][-STAGE_TIMES_KEEP:] for k in TIMED_STAGES}
        except (OSError, ValueError, TypeError, AttributeError):
            STAGE_TIMES = {k: [] for k in TIMED_STAGES}
    return STAGE_TIMES


def remember_stage_times():
    """The stage times of the job that just ended well, added to stage-times.json (a job that reused an encrypted
    image or kept its edits on this computer is left out: it says nothing about the next send-back)."""
    with LOCK:
        done = list(JOB.get('timings') or [])
    if {k for k, _ in done} != set(TIMED_STAGES):
        return
    times = stage_times()
    for k, secs in done:
        times[k] = (times[k] + [round(secs, 2)])[-STAGE_TIMES_KEEP:]
    try:
        write_private(DATA / 'stage-times.json', json.dumps(times))
    except OSError:
        pass


def job_estimate(job, now):
    """{'seconds': about how long is left, 'late': the current stage is taking much longer than usual} for a running
    Save edits job of one save, from stage_times() (GarlicSaves' own ETA for the encrypt when it gives one); None when
    there is nothing to go on yet, or for any other job."""
    if job.get('kind') != 'patch' or job.get('status') != 'running' or (job.get('slotCount') or 1) != 1:
        return None
    cur = job.get('stage')
    if cur in ('starting', 'patching'):
        return None                             # 1.56.0: Save edits doesn't encrypt (the send-back does): seconds, no estimate
    if cur not in TIMED_STAGES:
        return None
    times = stage_times()
    if not all(times[k] for k in TIMED_STAGES):
        return None
    med = {k: sorted(v)[len(v) // 2] for k, v in times.items()}
    spent = max(0.0, now - (job.get('stageSince') or now))
    left = med[cur] - spent
    late = spent > max(2 * med[cur], med[cur] + 15)
    etas = [c.get('eta') for c in (job.get('crypto') or {}).values() if c.get('eta') is not None]
    if cur == 'encrypting' and etas:
        left = max(etas)
        late = False
    rest = TIMED_STAGES[TIMED_STAGES.index(cur) + 1:]
    return {'seconds': int(round(max(1.0, left) + sum(med[k] for k in rest))), 'late': late}


def kill_proc():
    """End the running tool (Cancel, a job's end, quitting). portleft-160 (Discord, Windows, 1.59.5: the next send-back
    ended with port_in_use): a taskkill that failed (missing, refused) left the send tool running with the PS5's ports,
    and nothing waited for it to go. Now Python ends it itself when taskkill didn't, and this returns once it is gone
    (at most sendtool.END_WAIT s), so the next send-back finds TCP 1004/1005 and UDP 1006 free."""
    p = PROC['p']; PROC['p'] = None
    if not p:
        return
    if p.poll() is None:
        if os.name == 'nt':
            try:
                subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], stdin=subprocess.DEVNULL, capture_output=True,
                               creationflags=NOWIN, timeout=15)
            except Exception:
                pass
        try:
            if p.poll() is None:
                p.kill()
        except Exception:
            pass
        sendtool.wait_gone(p)
    sendtool.forget(DATA, getattr(p, 'pid', None))


# portleft-160: Save Garage's own send tool left running by an earlier send-back (engine/sendtool.py): found by the
# ports it holds or this data folder's record, checked to be this engine's program, command line and data folder and
# started by nothing alive but this engine, and ended by its PID only. Never another program, never by name.
def send_tool_owner():
    return sendtool.Owner((PY, sys.executable, FW_PROGRAM), None if FROZEN else ROOT / 'engine' / 'main.py', DATA)


def send_ports():
    return {'tcp': [DT_PORTS['command'], DT_PORTS['data']], 'udp': [DT_PORTS['discovery']]}


def current_tool_pids():
    p = PROC['p']
    return {p.pid} if p is not None and isinstance(getattr(p, 'pid', None), int) else set()


def leftover_send_tools():
    """Save Garage's own send tools left over from earlier send-backs: [psutil.Process]; none in process-free mode."""
    if INPROC:
        return []
    try:
        return sendtool.leftovers(send_tool_owner(), send_ports(), current_tool_pids())
    except Exception:
        return []


def end_leftover_send_tools(procs=None):
    """End Save Garage's own send tools left over from earlier send-backs (leftover_send_tools, or procs). Returns the
    PIDs that were ended."""
    procs = leftover_send_tools() if procs is None else procs
    if not procs:
        return []
    try:
        gone = sendtool.end(procs, send_tool_owner(), current_tool_pids())
    except Exception:
        gone = []
    for pid in gone:
        log('A send tool Save Garage started for an earlier send-back was still running (process %d) and held the PS5 '
            'connection. Save Garage ended it.' % pid)
    for p in procs:
        if p.pid not in gone:
            log('A send tool Save Garage started for an earlier send-back is still running (process %d) and could not '
                'be ended.' % p.pid)
    return gone


def spawn(args, env=None, stdin_text=None):
    p = subprocess.Popen(py_cmd(*args), cwd=str(DATA), env=vendor_env(env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.PIPE, text=True, encoding='utf-8', errors='replace', creationflags=NOWIN)
    PROC['p'] = p
    if stdin_text is not None:
        p.stdin.write(stdin_text); p.stdin.flush()
    return p


def run_tool(args, timeout=120):
    # stdin=DEVNULL (macstdio-160, macOS 10.12, 1.59.5): never Save Garage's own standard input, which may be closed or
    # belong to a Terminal that has gone; the new Python then stopped at once (init_sys_streams, Errno 9) on Send back
    r = subprocess.run(py_cmd(*args), cwd=str(DATA), env=vendor_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, creationflags=NOWIN)
    if r.returncode != 0:                       # a full drive, the data folder refused: said plainly (tool_os_fail)
        raise tool_os_fail(r.stdout + r.stderr) or Fail('tool_failed', (r.stdout + r.stderr)[-300:])
    return r.stdout


# ---------------- GarlicSaves sign-in: engine/app_signin.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_signin')


# ---------------- the user's own jailbroken PS5 (1.56.0, GitHub #200) ----------------
# The Sign in step's "Use my own jailbroken PS5 (GarlicTransfer helper)": the address and ports of GarlicTransfer's
# save helper on the user's PS5, a Test connection button, and whether it is asked first. Saved in config.json as
# "worker" (see build_backends), and used at once: the services are built again (apply_worker_setting), which is safe
# because each job takes the services it uses when it starts and the key relay is updated in place; a change is
# refused while a job or a decrypt runs (busy), so nothing in flight switches service half-way.
WORKER_SETTING, WORKER_LAST = 'worker', 'workerLast'        # in config.json: the setting, and the last one switched off


def own_setting_key(w):
    """What identifies a worker's address: (host, key port, job port)."""
    return (getattr(w, 'host', None), getattr(w, 'key_port', None), getattr(w, 'job_port', None))


def worker_form(body, use=True):
    """The worker setting the page sent, checked: {'host', 'keyPort', 'jobPort'} (and 'use' with use=True). A host must
    be an IP address on the home network (private, link-local or loopback) or a host name, without a scheme, a path or a
    port: Fail('worker_host', 'empty' | 'url' | 'invalid' | 'not_lan'); a port a whole number from 1 to 65535:
    Fail('worker_port', 'keyPort' | 'jobPort')."""
    import localworker
    host = body.get('host')
    host = host.strip() if isinstance(host, str) else ''
    if not host:
        raise Fail('worker_host', 'empty')
    if '://' in host or '/' in host or host.lower().startswith(('http:', 'https:')):
        raise Fail('worker_host', 'url')
    if not localworker.valid_host(host):
        raise Fail('worker_host', 'invalid')
    if not localworker.lan_address(host):
        raise Fail('worker_host', 'not_lan')
    out = {'host': host}
    for name, default in (('keyPort', localworker.KEY_PORT), ('jobPort', localworker.JOB_PORT)):
        v = body.get(name, default)
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 65535:
            raise Fail('worker_port', name)
        out[name] = v
    if use:
        u = body.get('use', 'first')
        if u not in localworker.USES:
            raise Fail('worker_use', 'first or busy')
        out['use'] = u
    return out


def own_check(worker):
    """localworker.diagnose at a worker's address (a short timeout per port; nothing is asked of either port), kept as
    the worker's latest answer (OWN_CHECK) when it is the one in use."""
    import localworker
    host, kp, jp = own_setting_key(worker)
    names = localworker.lan_names(host, jp)
    if names is False:
        raise Fail('worker_host', 'not_lan')
    if names is None:
        res = {'ok': False, 'jobs': False, 'keys': False, 'jobsWhy': 'not_found', 'keysWhy': 'not_found', 'hello': None,
               'error': "network: no connection to the local worker's job port (address not found)"}
    else:
        res = localworker.diagnose(host, kp, jp)
    if OWN is not None and own_setting_key(OWN) == (host, kp, jp):
        with LOCK:
            OWN_CHECK.update(result=res, at=time.monotonic(), setting=(host, kp, jp))
    return res


def worker_test(body):
    """POST /api/worker/test: Test connection, for the address and ports the page has (saved or not)."""
    import localworker
    f = worker_form(body, use=False)
    res = own_check(localworker.LocalWorker(f['host'], f['keyPort'], f['jobPort']))
    return {k: res[k] for k in ('ok', 'jobs', 'keys', 'jobsWhy', 'keysWhy', 'hello')}


def apply_worker_setting():
    """Build the services again from config.json (build_backends) and use them, without a restart."""
    b = build_backends()
    with LOCK:
        _use_backends(b)
        OWN_CHECK.update(result=None, at=None, setting=None)


def set_worker(body):
    """POST /api/worker/settings: {"on": false} stops using the user's own worker (its address is kept as workerLast,
    for the form); {"on": true, "host", "keyPort", "jobPort", "use"} saves and uses it. Refused while a job or a decrypt
    runs (busy). Returns own_state()."""
    on = body.get('on')
    if not isinstance(on, bool):
        raise ValueError('on must be true or false')
    f = worker_form(body) if on else None
    with LOCK:
        if JOB['status'] == 'running' or DECRYPTS['workers'] or DECRYPTS['queue']:
            raise Fail('busy')
        if on:
            save_config(remove=(WORKER_LAST,), **{WORKER_SETTING: dict({'mode': 'local'}, **f)})
        else:
            cur = CFG.get(WORKER_SETTING)
            last = {k: cur[k] for k in ('host', 'keyPort', 'jobPort', 'use') if k in cur} if isinstance(cur, dict) else None
            save_config(remove=(WORKER_SETTING,), **({WORKER_LAST: last} if last else {}))
        apply_worker_setting()
    log('Your own PS5: %s' % ('set, asked %s' % ('first' if f['use'] == 'first' else 'only when GarlicSaves is busy')
                              if on else 'switched off'))
    return own_state()


def own_state():
    """state.ownPs5 for the Sign in step (docs/API.md): whether the user's own worker is in use, its address, ports and
    use (or, while off, the last ones, for the form), whether it does the save crypto too ('crypto') and so can work
    without a GarlicSaves sign-in ('alone'), and its latest answer ('last', with 'ago' in seconds)."""
    import localworker
    if OWN is not None:
        cur = CFG.get(WORKER_SETTING) or {}
        out = {'on': True, 'host': OWN.host, 'keyPort': OWN.key_port, 'jobPort': OWN.job_port,
               'use': localworker.use_of(cur), 'crypto': _CRYPTO_FALLBACK is not None,
               'alone': _CRYPTO_FALLBACK is not None}
        c = OWN_CHECK
        out['last'] = None if c['result'] is None or c['setting'] != own_setting_key(OWN) else dict(
            {k: c['result'][k] for k in ('ok', 'jobs', 'keys', 'jobsWhy', 'keysWhy')}, ago=int(time.monotonic() - c['at']))
        return out
    last = CFG.get(WORKER_LAST) if isinstance(CFG.get(WORKER_LAST), dict) else {}
    return {'on': False, 'host': last.get('host') if isinstance(last.get('host'), str) else None,
            'keyPort': last.get('keyPort', localworker.KEY_PORT), 'jobPort': last.get('jobPort', localworker.JOB_PORT),
            'use': localworker.use_of(last) if last else 'first', 'crypto': None, 'alone': False, 'last': None}


def own_alone():
    """Whether the jobs that go through GarlicSaves can run without a sign-in: the user's own worker does the whole flow
    (its keys and its save crypto)."""
    return OWN is not None and _CRYPTO_FALLBACK is not None


# ---------------- steps ----------------
def local_ipv4s():
    """(IP, broadcast) for each local interface. On macOS gethostbyname_ex often returns only 127.0.0.1, so read ifconfig."""
    import socket
    if NETIFS:
        # a phone (see NETIFS): the interfaces themselves, from getifaddrs() (engine/netifs.py); the host name, which
        # knows only loopback there, if they can't be read
        try:
            import netifs
            found = netifs.ipv4_with_broadcast()
        except OSError:
            found = []
        if found:
            return found
        try:
            return [(ip, ip.rsplit('.', 1)[0] + '.255') for ip in set(socket.gethostbyname_ex(socket.gethostname())[2])]
        except OSError:
            return []
    if MAC:
        txt = subprocess.run(['/sbin/ifconfig'], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5).stdout
        return re.findall(r'inet (\d+\.\d+\.\d+\.\d+) netmask \S+ broadcast (\d+\.\d+\.\d+\.\d+)', txt)
    return [(ip, ip.rsplit('.', 1)[0] + '.255') for ip in set(socket.gethostbyname_ex(socket.gethostname())[2])]


def sweep(timeout=2.5):
    """If nobody answers the broadcast, unicast SRCH to every address in this computer's /24. Some routers don't pass broadcasts on (seen with a Mac on Wi-Fi)."""
    import socket, select
    from poc.dt_discovery import SRCH, parse_response
    found, socks = {}, []
    try:
        for ip, _ in local_ipv4s():
            if ip.startswith(('127.', '169.254.', '198.18.')):
                continue
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); socks.append(s)
            s.bind((ip, 0)); s.setblocking(False)
            for n in range(1, 255):
                host = ip.rsplit('.', 1)[0] + '.%d' % n
                if host != ip:
                    try:
                        s.sendto(SRCH, (host, 1006))
                    except OSError:
                        pass
        end = time.time() + timeout
        while socks and time.time() < end:
            for s in select.select(socks, [], [], 0.2)[0]:
                try:
                    d, a = s.recvfrom(4096)
                except OSError:
                    continue
                if d.startswith(b'HTTP/1.1'):
                    found[a[0]] = parse_response(d, a)
    finally:
        for s in socks:
            s.close()
    return list(found.values())


def discover():
    routes = [{'bind': '', 'target': '255.255.255.255'}]
    try:                                        # one broadcast per interface; the global broadcast often leaves through the wrong interface with VPNs or virtual adapters
        for ip, bc in local_ipv4s():
            if not ip.startswith(('127.', '169.254.', '198.18.')):
                routes.append({'bind': ip, 'target': bc})
    except (OSError, subprocess.SubprocessError):
        pass
    out = run_tool(['poc.dt_discovery', '--timeout', '3', '--routes', json.dumps(routes)], timeout=30)
    cons = json.loads(out.strip().splitlines()[-1])['consoles']
    try:                                        # probe the last console used directly (a broadcast cannot reach it from another subnet)
        last = json.loads((DATA / 'last_console.json').read_text('utf-8'))['host']
        if not any(c['host'] == last for c in cons):
            c = probe_host(last)
            if c:
                cons.append(c)
    except Exception:
        pass
    if not cons:
        try:
            cons = sweep()
        except (OSError, subprocess.SubprocessError):
            pass
    # drop transfer processes on this computer that pose as a console (hostId 02000000xxxx)
    cons = [c for c in map(console_answer, cons) if c]
    return [c for c in cons if not c['hostId'].startswith('0200000000') and not c['host'].startswith('127.')]


# What a console's discovery answer may hold (secapp-160). Anything on the network can answer the search on UDP 1006, and
# hostId and firmware become folder and file names (DATA/consoles/<hostId>/pairing-<firmware>.bin), so an answer whose
# host-id isn't 12 hex digits (a PS5's MAC address) or whose system-version isn't 8 hex digits is no console: it could
# have named a folder outside the data folder ("../.." or an absolute path).
CONSOLE_ID_RE = re.compile(r'[0-9A-Fa-f]{12}')
CONSOLE_FW_RE = re.compile(r'[0-9A-Fa-f]{8}|unknown')   # 'unknown': dt_discovery's value when a console sends no system-version
CONSOLE_NAME_BAD = re.compile('[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]')


def console_answer(c):
    """A discovery answer (poc.dt_discovery.parse_response) as {host, name, hostId, firmware}, or None when it is no
    console's: host an IP address, hostId 12 hex digits, firmware 8, the name without control or text-direction
    characters and at most 64 of them."""
    if not isinstance(c, dict):
        return None
    host, hid, fw, name = (c.get(k) for k in ('host', 'hostId', 'firmware', 'name'))
    if not all(isinstance(v, str) for v in (host, hid, fw)):
        return None
    hid, fw = hid.strip(), fw.strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return None
    if not CONSOLE_ID_RE.fullmatch(hid) or not CONSOLE_FW_RE.fullmatch(fw):
        return None
    name = CONSOLE_NAME_BAD.sub('', name if isinstance(name, str) else '').strip()[:64] or 'PS5'
    return {'host': host, 'name': name, 'hostId': hid, 'firmware': fw}


def probe_host(host):
    out = run_tool(['poc.dt_discovery', '--broadcast', host, '--timeout', '3'], timeout=30)
    cons = json.loads(out.strip().splitlines()[-1])['consoles']
    return console_answer(cons[0]) if cons else None


def _select_console(c):
    """Make c (probe_host's answer) the console in use: what POST /api/console and /api/console/last do. Picks up its
    latest download only as restore_session() does after a restart (restorable(): at most RESTORE_HOURS old and never
    sent back), so a save sent back since, or one the player may have played on since, is never opened without asking:
    sending it would put every save of that old download back on the PS5. An older download is opened from the list,
    where the page warns first."""
    c = console_answer(c)
    if c is None:                           # never a folder name from an answer that isn't a console's (console_answer)
        raise Fail('console_not_found')
    with LOCK:
        STATE['console'] = {'host': c['host'], 'name': c['name'], 'hostId': c['hostId'], 'firmware': c['firmware']}
        STATE.update(session=None, slots=[], skipped=[], users=[], readyToUpload=False, user=None, entryId=None, reuseSummary=None,
                     titleCopy=None, removedSaves=[])
        remember_console(STATE['console'])
        refresh_paired()
        try:
            restore_session()
        except Exception as e:
            log('restore skipped: %r' % e)
        if JOB['status'] != 'running':      # what a recovery cut short by closing Save Garage left
            sweep_recoveries(console_dir() / 'sessions')
        (DATA / 'last_console.json').write_text(json.dumps({'host': c['host']}), 'utf-8')


def refused_key_request(t0, upload=False):
    """Pairing and sending back can't go on without the keys of a transfer-key request either: when one GarlicSaves
    turned down (KEY_REFUSED) has ended since t0, a time.monotonic() value, raise its code, with its line as the detail.
    upload (1.60.0): a send-back's rate limit is send_keys_late, whose card says the PS5 couldn't get its keys in time
    and that keys GarlicSaves finishes later can't be used, never the bare rate-limit card."""
    for d in relay().derivations.since(t0):
        why = d.reason()
        if d.answered is False and why in KEY_REFUSED:
            if upload and why == 'rate_limited':
                raise Fail('send_keys_late', d.summary())
            raise Fail(KEY_REFUSED[why], d.summary())


def job_pair():
    c = STATE['console']; prefix_path().parent.mkdir(parents=True, exist_ok=True)
    opts = {'ps5Ip': c['host'], 'hostId': c['hostId'], 'systemVersion': c['firmware'], 'oracleHost': '127.0.0.1', 'oraclePort': relay().port,
            'prefixPath': str(prefix_path()), 'duration': 300}
    if DT_PORTS['command'] != 1004 or DT_PORTS['discovery'] != 1006:
        opts.update(commandPort=DT_PORTS['command'], discoveryPort=DT_PORTS['discovery'])
    if DT_ANNOUNCE and not MAC:     # a Mac pairs on the wildcard address and hears the search; see DT_ANNOUNCE
        opts['announce'] = True
    elif reach_out_after():         # Windows, when switched on: announce when no search has come (#333)
        opts['announceAfter'] = reach_out_after()
    if G.holds():               # GitHub #253: a PS5 that gives up on slow keys doesn't end the pairing (dt_pair keyRetry)
        opts['keyRetry'] = min(G.hold_limit(), QUEUE_WAIT_MAX * 60)
    t0 = time.monotonic()
    p = spawn(['poc.dt_pair', '-'], env=oracle_env(), stdin_text=json.dumps(opts) + '\n')
    stage('pair_waiting_console')
    ok = False
    for line in p.stdout:
        line = line.strip(); log(line)
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get('type') == 'status' and 'connected' in ev.get('message', ''):
            stage('pair_reading')
        if ev.get('type') == 'keywait':         # the PS5 gave up on slow keys: the page asks for Save Garage Pairing again
            with LOCK:
                JOB['queueWait'] = {'since': (JOB.get('queueWait') or {}).get('since') or t0}
            stage('pair_key_retry')
        if ev.get('type') == 'paired':
            ok = True
        if ev.get('type') == 'error':
            refused_key_request(t0)             # GarlicSaves turned the sign-in down: say so, not just "pairing failed"
            raise Fail('pair_failed', ev.get('message'))
    p.wait()
    if not ok:
        refused_key_request(t0)
        raise Fail('pair_failed')
    refresh_paired(); stage('paired')


def sfo_fields(path):
    p = Path(path).read_bytes(); out = {}
    magic, ver, kt, dt, n = struct.unpack_from('<4sIIII', p, 0)
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from('<HHIII', p, 20 + 16 * i)
        k = p[kt + ko:p.index(b'\0', kt + ko)].decode()
        d = p[dt + do:dt + do + ln]
        out[k] = d.rstrip(b'\0').decode('utf-8', 'replace') if fmt == 0x204 else d
    acct = b''
    for off in (0x1b8, 0x15c):
        v = p[off:off + 8]
        if any(v):
            acct = v; break
    out['_account'] = acct.hex()
    return out


DECRYPT_TRIES = 3                       # decrypts of one slot, in all, before it is left out as unreadable


class Unreadable(Exception):
    """A story slot that can't be read: why is 'damaged' (GarlicSaves kept sending back a copy that isn't a save),
    'decrypt' (the decrypt job itself failed on this file, garlic.JobFailed: 'No saves could be decrypted' for an
    Autosave whose manual saves decrypted fine), 'layout' (a save, but not laid out the way Save Garage knows) or
    'empty' (1.53.0: a good copy of a slot the game hasn't saved anything in, empty_copy()).
    backup: Save Garage's backup service was asked for this slot too and sent back a damaged copy as well (1.52.0)."""

    def __init__(self, name, why, detail='', backup=False):
        super().__init__('%s: %s %s' % (name, why, detail))
        self.why, self.backup = why, backup


class DamagedCopy(Exception):
    """load_slot's check of a decrypted copy (W's check=): the copy at path isn't a readable save, and why (damaged()).
    garlic.FailoverGarlic takes it as a refused result and asks its fallback for the slot (1.52.0)."""

    def __init__(self, problem, path):
        super().__init__(problem)
        self.path = path


def inner_name(name):
    return 'memory.dat' if name == 'sdimg_sce_sdmemory' else name.replace('sdimg_SAVEDATA', '')


EMPTY_HEAD = 0x170                      # an ASAV header's size: the game writes its save from the file's first byte


def empty_copy(name, top):
    """Whether a decrypted slot folder is a good copy of a slot with no save in it (1.53.0, GitHub #157). The Autosave's
    memory.dat is a fixed 2 MiB file that starts out as zeros, and the game writes its save container (ASAV) from byte 0
    (every Autosave seen, 40 copies from three title IDs, holds one at 0 and only there). Until the game saves there, or
    for a PS5 account that opened the game without saving, the file is still zeros. GarlicSaves and Save Garage's backup
    service both hand such a file back as it is, so asking them again can't help: its first EMPTY_HEAD bytes are zero
    and chives.dat (the file as the game wrote it, when the service keeps it) holds no ASAV either. A damaged copy
    (issue #11: a save file starting with ASAV, chives.dat missing) never looks like this."""
    f = top / inner_name(name)
    if not f.is_file() or not (top / 'sce_sys' / 'param.sfo').is_file():
        return False
    with open(f, 'rb') as fh:
        head = fh.read(EMPTY_HEAD)
    if not head or any(head):
        return False
    chives = top / 'chives.dat'
    if chives.is_file():
        try:
            with open(chives, 'rb') as fh:
                wrapped = fh.read(xboxsave.MAX_FILE + xboxsave.PS5_AUTOSAVE_SIZE + 64)
        except OSError:
            return False
        if xboxsave.unwrap_slayer(wrapped) is not None:
            return False                    # the game's save is in there: a copy that wasn't taken apart, so damaged
    return True


def extract_marker(top):
    """The file that says a slot's decrypted folder (dec/<slot>) is being written (1.57.0, GitHub #279): made before its
    old copy goes and the decrypt starts (decrypt_now), removed once the folder is whole. Beside the folder, not in it,
    so the decrypt's own extract never sees it."""
    return top.parent / ('.%s.extracting' % top.name)


def extracting(top):
    """A slot's decrypted folder that isn't whole: being written now, or cut short by a crash or a failed decrypt."""
    return extract_marker(top).exists()


def damaged(name, top):
    """Why a slot's decrypted folder (dec/<slot>) isn't a readable save copy, or None: half written (extracting(), 1.57.0,
    GitHub #279: a folder caught mid-extract has a save file and its JSAV header, but not every file the encrypt needs),
    else copy_problem()."""
    if extracting(top):
        return 'it is being written, or its decrypt was cut short'
    return copy_problem(name, top)


def copy_problem(name, top):
    """Why a decrypted slot folder isn't a readable save copy, or None. GarlicSaves has sent back a damaged copy now and
    then (issue #11: the slot's save file replaced by a 450 KB file starting with ASAV and its chives.dat missing), while
    the same image decrypted fine before and after. A good copy of an empty slot (empty_copy()) isn't damaged: None, and
    the caller leaves it out as 'empty' instead of asking for it again (1.53.0). damaged() is this and whether the folder
    is whole; a decrypt's own check of the copy it just made (load_slot) is this alone."""
    f = top / inner_name(name)
    if not f.is_file():
        return 'no %s in it' % inner_name(name)
    if not (top / 'sce_sys' / 'param.sfo').is_file():
        return 'no param.sfo in it'
    with open(f, 'rb') as fh:
        head = fh.read(4)
    if head != b'JSAV':
        if empty_copy(name, top):
            return None
        return 'its save file starts with %r, not JSAV' % head
    return None


def load_slot(sess, name, enc_path, backend=None, progress=True, report=None):
    """Decrypt one save slot and read its balances. A damaged copy is asked for again, up to DECRYPT_TRIES decrypts in all;
    raises Unreadable when the slot still can't be read. A decrypt job that fails (garlic.JobFailed) is about this file
    only and isn't asked for again: Unreadable 'decrypt' at once, so the download goes on with the other slots. Refusals,
    a GarlicSaves that is down and no connection still end the whole job (they would fail every slot the same way).
    backend: what decrypts it, W unless given (an encrypted save file opened on its own picks its own, enc_backend).
    On W with a fallback the user lets step in (garlic.FailoverGarlic), each copy is checked as it comes back (1.52.0):
    a damaged one from GarlicSaves has the fallback (Save Garage's backup service, or the user's own worker) asked for
    the slot at once, and the first good copy is used. When the fallback's copy is damaged too, the slot is left out
    without asking again (Unreadable 'damaged', backup=True when it was Save Garage's backup service). A good copy of
    an empty slot (empty_copy()) is Unreadable 'empty' at once, without asking anyone again (1.53.0).
    progress: say in the running job's state which service has it (crypto_kw); False for a decrypt in the background
    (request_decrypt), which isn't part of whatever job runs meanwhile. report (1.59.0, with progress False): hears
    the same news for the page, and {'try': n, 'tries': DECRYPT_TRIES} as each try starts and {'stage': 'opening'}
    once a copy is back and is being read (decrypt_note)."""
    dec_root = sess / 'dec'
    via = backend or W
    def say(news):
        if report is not None:
            try:
                report(news)
            except Exception:                   # what the page hears must never change the decrypt's outcome
                pass
    for n in range(1, DECRYPT_TRIES + 1):
        refused = []
        say({'try': n, 'tries': DECRYPT_TRIES})

        def check(path, refused=refused):
            problem = copy_problem(name, Path(path))       # its extract_marker is there until decrypt_now is done
            if problem:
                refused.append(problem)
                raise DamagedCopy(problem, path)
        try:
            try:
                top = Path(via.decrypt(str(enc_path), str(dec_root), on_status=lambda s: log('decrypt %s: %s' % (name, s)),
                                       **(crypto_kw(name, 'decrypt', check=check, progress=progress, report=report)
                                          if via is W else {})))
            finally:
                if progress:
                    crypto_end(name)
        except DamagedCopy as e:                # refused by the check: the fallback was off, busy or damaged too
            problem, top = str(e), Path(e.path)
        except garlic.JobFailed as e:
            log('decrypt %s: the decrypt job failed (%s)' % (name, scrub(str(e))[:200]))
            raise Unreadable(name, 'decrypt', scrub(str(e))[:200])
        else:
            say({'stage': 'opening'})
            problem = copy_problem(name, top)
            if not problem and empty_copy(name, top):
                log('decrypt %s: the slot is empty, the game hasn\'t saved anything in it' % name)
                raise Unreadable(name, 'empty')
            if not problem:
                try:
                    return read_slot(name, top)
                except Exception as e:          # a JSAV copy laid out in a way the reader doesn't know
                    raise Unreadable(name, 'layout', repr(e))
        if top.parent == dec_root and top.is_dir():
            shutil.rmtree(top)              # so the next copy isn't mixed with this one's files
        if len(refused) > 1:                # GarlicSaves' copy and the fallback's: both damaged, so not asked again
            service = getattr(getattr(W, 'fallback', None), 'SERVICE', 'the worker')
            log('decrypt %s: GarlicSaves and %s both sent back a damaged copy (%s)' % (name, service, problem))
            raise Unreadable(name, 'damaged', problem, backup=offdevice_service(service))
        log('decrypt %s: GarlicSaves sent back a damaged copy (%s)%s' % (name, problem, '; asking again' if n < DECRYPT_TRIES else ''))
    raise Unreadable(name, 'damaged')


def skipped_slot(sess, name, why):
    """How the page lists a slot left out: its file, and its title and when it was saved (savedAt) when the copy's
    param.sfo can be read. Without one, job_download and restore_session take the time from the download's headers."""
    try:
        sfo = sfo_fields(sess / 'dec' / name / 'sce_sys' / 'param.sfo')
    except Exception:
        sfo = {}
    subtitle = sfo.get('SUBTITLE', '')
    return {'file': name, 'subtitle': subtitle if isinstance(subtitle, str) else '', 'why': why,
            'savedAt': savetimes.from_params(sfo.get('PARAMS'))}



# ---------------- Sending to another account on the same PS5: engine/app_otheraccount.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_otheraccount')


# ---------------- Detail data for the editor: engine/app_detail.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_detail')


# ---------------- Decrypt on demand: engine/app_decrypt.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_decrypt')


# ---------------- Saves taken out of a send-back: engine/app_removed.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_removed')


# ---------------- Check my saves for cloud problems (engine/cloudcheck.py, 1.51.0) ----------------
REPACK_LABEL = 'Re-packed for PS Plus cloud'


def cloud_check():
    """What an older send-back left in the saves of the open download (cloudcheck.check), for the page. Fail('no_slot')
    without a download from a PS5 (a file opened on its own has no image to check)."""
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('slots'):
        raise Fail('no_slot')
    sess = Path(STATE['session'])
    title = sess / 'lib' / 'Saves' / str((STATE.get('user') or {}).get('id', '')) / str(STATE.get('title') or '')
    slots = [(s['file'], s['dir'], bool(s.get('modified'))) for s in ready_slots()]   # not a save still to decrypt
    import cloudcheck
    report = cloudcheck.public(cloudcheck.check(slots, str(source_snapshot(sess) / 'orig'), str(title)))
    for row in report['slots']:                 # a re-pack or a send-back of this session that came back the wrong size
        s = slot_by_file(row['file'])
        if row['repacked'] and s and s.get('cloudRisk'):
            row['problems'].append('allocation_mismatch')
            row['unfixable'].append('allocation_mismatch')
            row['flagged'] = True
    report['flagged'] = sum(r['flagged'] for r in report['slots'])
    report['waiting'] = len(STATE['slots']) - len(slots)    # not decrypted yet, so not checked (1.56.0)
    return report


# ---------------- Earlier clothing edits that aren't on the PS5 (engine/wardrobecheck.py, 1.52.0) ----------------
def earlier_wardrobe_edit(sess, uid):
    """The newest clothing edit saved in a download of this PS5 before sess, for the same account: {'file', 'download',
    'garments'} (wardrobecheck.check's earlier), or None. A download's recovery copies count as that download."""
    import wardrobecheck
    for name, path in sorted(snapshot_history().items(), reverse=True):
        if name >= sess.name or (uid and not (path / 'lib' / 'Saves' / uid).is_dir()):
            continue
        found = []
        for root in [path] + sorted(recovery_copies(path), key=recovery_made):
            mod = root / 'mod'
            for f in (sorted(mod.glob('*' + SAVED_EDITS[0])) if mod.is_dir() and not mod.is_symlink() else []):
                image = f.name[:-len(SAVED_EDITS[0])]
                edits, _ = saved_edits(root, image)
                if wardrobecheck.total(wardrobecheck.added(edits)) < wardrobecheck.MIN_GARMENTS:
                    continue
                before = _jsav_in(root / 'dec' / image) or _jsav_in(path / 'dec' / image)
                g = wardrobecheck.given(edits, before, _jsav_in(mod / image))
                if wardrobecheck.total(g) >= wardrobecheck.MIN_GARMENTS:
                    found.append((f.stat().st_mtime, image, g))
        if found:
            _, file, g = max(found, key=lambda x: x[0])
            return {'file': file, 'download': name, 'garments': g}
    return None


def _jsav_in(folder):
    """The story save file (JSAV) directly in a save's folder, as bytes, or None."""
    try:
        for f in sorted(folder.iterdir()):
            if f.is_file() and not f.is_symlink():
                with f.open('rb') as fh:
                    if fh.read(4) == b'JSAV':
                        return f.read_bytes()
    except OSError:
        pass
    return None


def wardrobe_check():
    """Whether the clothes an earlier edit added are in the saves of the open download (wardrobecheck.check), for the
    page; worked out once a download. Fail('no_slot') without a download from a PS5."""
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('slots') or not STATE.get('console'):
        raise Fail('no_slot')
    import wardrobecheck
    sess = source_snapshot(Path(STATE['session']))
    slots = ready_slots()
    key = ('wardrobe-check', str(sess), STATE.get('selectionId'), len(slots))     # again as saves are decrypted (1.56.0)
    if key not in CACHE:
        uid = str((STATE.get('user') or {}).get('id', '') or '')
        earlier = earlier_wardrobe_edit(sess, uid)
        saves = [(s['file'], (lambda s=s: slot_bytes(s))) for s in slots] if earlier else []
        CACHE[key] = wardrobecheck.check(earlier, saves, incomplete=bool(STATE.get('skipped')) or len(slots) < len(STATE['slots']))
    return CACHE[key]


def job_repack(files, selection):
    """Re-pack the saves named in files for PS Plus cloud (cloudcheck): each one re-encrypted from its own decrypted
    folder with the save file as it is, through the send-back's own steps (room for the save packed, 1.49.0; param.sfo
    declaring the image, 1.50.0), then ready to send back like an edit; since 1.56.0 the encrypt itself runs at the
    send-back, as for an edit (encrypt_pending). Only a slot the check flags
    and can fix is taken: one that is already edited or re-packed, or has a problem a re-pack can't fix, is refused
    (cloud_not_fixable), before anything is encrypted."""
    if selection != STATE.get('selectionId'):
        raise Fail('selection_changed')
    report = cloud_check()
    rows = {r['file']: r for r in report['slots']}
    if not files or any(f not in rows or not rows[f]['fixable'] for f in files):
        raise Fail('cloud_not_fixable')
    sess = Path(STATE['session'])
    for n, name in enumerate(files, 1):
        stage('repacking', slotFile=name, slotIndex=n, slotCount=len(files))
        slot = slot_by_file(name)
        mod = sess / 'mod' / Path(slot['dir']).name
        log('Re-pack for PS Plus cloud: %s (%s).' % (name, ', '.join(rows[name]['problems'])))
        # encrypted at the send-back, as an edit is (1.56.0); 1.57.0: checked on a copy made beside it, then put in place
        # with what it changed and its mark together or not at all, as Save edits does (patch_finish, issue #276)
        stage_folder(slot['dir'], mod, lambda work: prepare_encrypt(work, slot))
        changes = [{'kind': 'stat', 'label': REPACK_LABEL, 'from': '', 'to': 'done'}]
        swap_in(mod, saved_edit_files(sess, slot, {}, changes, None), encrypt_pending_path(sess, slot['file']))
        with LOCK:
            slot['modified'] = True; slot['applied'] = {}; slot['changes'] = changes
            slot['editedAt'] = None; slot['cloudRisk'] = False
            STATE['readyToUpload'] = True
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def backup_digest(path):
    with path.open('rb') as stream:
        result = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
        return result.hexdigest()


@lru_cache(maxsize=256)
def _poll_digest(path, signature):
    return backup_digest(path)


def poll_digest(path):
    status = path.stat()
    return _poll_digest(path, (status.st_ino, status.st_size, status.st_mtime_ns, status.st_ctime_ns))


def snapshot_history(cached=False, wait=True):
    """The chosen PS5's downloads on this computer, {date: folder}: every one whose original is kept (kept_download),
    decrypted or not. cached (statespeed-161, for /api/state only): the list read up to SCAN_TTL seconds ago, unless
    Save Garage changed a download since (scans_changed) or the sessions folder changed (scan_cached); wait as
    scan_cached's. What a request acts on (open, delete, send) always reads the folder again."""
    if not STATE.get('console') or STATE.get('localEdit'):
        return {}
    root = console_dir() / 'sessions'
    if cached:
        return dict(scan_cached('history', str(root), folder_stamp(root), lambda: _history_of(root), wait=wait))
    return _history_of(root)


def _history_of(root):
    history = {}
    for path in root.glob('????????-??????'):
        if kept_download(path):
            history.setdefault(path.name, path)
    return history


def history_entry(key):
    """{date: folder} for the one download a recovery key ("YYYYMMDD-HHMMSS/<id>") or a date names, when it is kept
    (kept_download): what resolve_recovery needs from snapshot_history(), without reading every download's folder
    (statespeed-161: on a slow disk that walk held LOCK for seconds after choosing a PS5)."""
    if not STATE.get('console') or STATE.get('localEdit') or not isinstance(key, str):
        return {}
    date = key.split('/')[0]
    if not re.fullmatch(r'[0-9]{8}-[0-9]{6}', date):
        return {}
    path = console_dir() / 'sessions' / date
    return {date: path} if kept_download(path) else {}


# ---------------- Folder scans kept for /api/state: engine/app_statecache.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_statecache')


# ---------------- The save ready before the delete step: engine/app_encfirst.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_encfirst')


# ---------------- HTTP ----------------
def same_subnet(host):
    """Whether this computer and the console share a /24. If not, downloads work but the console can't find the computer when sending back."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as r:
            r.connect((host, 1006)); mine = r.getsockname()[0]
        return mine.rsplit('.', 1)[0] == host.rsplit('.', 1)[0]
    except OSError:
        return None


# ---------------- Xbox cloud saves: EXPERIMENTAL, Windows only (engine/xbox_cloud, by LotteWS; docs/API.md) ----------------
# Tested on Xbox by players (LotteWS on a Series X, NeoK182, jays8043; Bruh Momentum, иииии on a Series X and mezy on a
# Series S on Discord, 5-6 Dec 2026), not by us. The /api/xbox-cloud/ endpoints answer this computer only
# (H._local_only), and state.xboxCloud (the Xbox account's gamertag and XUID, and local folders) goes only to a page on
# this computer.
_XBOX_CLOUD = None
REQUEST = threading.local()                     # .loopback: whether the request being answered comes from this computer


def xbox_cloud():
    global _XBOX_CLOUD
    with LOCK:
        if _XBOX_CLOUD is None:
            from xbox_cloud.controller import Controller
            _XBOX_CLOUD = Controller(sys.modules[__name__])
        return _XBOX_CLOUD


def xbox_sync():
    """In the Xbox cloud editor: the edits just saved (or undone) written into the download's editable files at once
    (Controller.sync), so they survive closing or restarting Save Garage before Send to Xbox. Until 1.53.0 they only got
    there on Send, and a restart in between left nothing to send (xbox_no_changes, Discord, 6 Dec 2026). A failure here
    leaves the edits in the editor as before: Send to Xbox writes them again and says what is wrong."""
    if not STATE.get('xboxCloudSession'):
        return
    try:
        xbox_cloud().sync()
    except Exception as e:
        log('The edits are saved in the editor, but could not be written into the Xbox download yet (%s). Send to Xbox '
            'tries again.' % (getattr(e, 'code', None) or str(e) or type(e).__name__))


# statespeed-161: an /api/state that takes STATE_SLOW seconds says which of its parts took the time, in the engine's
# output (as the slow answers do), at most once every STATE_SLOW_EVERY seconds
STATE_SLOW = 2.0
STATE_SLOW_EVERY = 60.0
_STATE_SLOW = {'said': None}


class _Parts:
    """How long each part of one public_state took: mark(name) ends the part that started at the last mark."""

    def __init__(self):
        self.start = self.last = time.monotonic()
        self.took = []

    def mark(self, name):
        now = time.monotonic()
        self.took.append((name, now - self.last))
        self.last = now

    def report(self, limit=None):
        """The line to log when the whole took limit (STATE_SLOW) seconds or more and none was said lately, else None."""
        total = self.last - self.start
        if total < (STATE_SLOW if limit is None else limit):
            return None
        now = time.monotonic()
        if _STATE_SLOW['said'] is not None and now - _STATE_SLOW['said'] < STATE_SLOW_EVERY:
            return None
        _STATE_SLOW['said'] = now
        worst = sorted(self.took, key=lambda x: -x[1])[:4]
        return 'slow answer: /api/state took %.1f s; the slowest parts: %s' % (
            total, ', '.join('%s %.1f s' % (n, t) for n, t in worst))


# statespeed-161: every other POST may change the downloads (open, delete, send, take a save out), so what /api/state
# read from the folders is read again after it (scans_changed). These change none and come often (a preview on each
# pick).
SCAN_QUIET_POSTS = frozenset(('/api/preview', '/api/discover', '/api/network', '/api/drafts', '/api/slot-note',
                              '/api/garage/buildpreset-preview', '/api/worker/test', '/api/update/check',
                              '/api/outfit-editor/check', '/api/local-open-folder'))


def public_state(polling=False):
    parts = _Parts()
    reap_stale_job()
    requeue_lost_decrypts()
    parts.mark('waiting for the stale-job checks')
    with LOCK:
        parts.mark('waiting for LOCK')
        s = json.loads(json.dumps({k: v for k, v in STATE.items()}))
        stale = {sl['file'] for sl in STATE['slots'] if decrypt_stale(sl)}
        mono = time.monotonic()
        dec_info = {sl['file']: decrypt_info(sl, mono) for sl in STATE['slots']}
        notes = note_store()
        for sl in s['slots']:
            sl.pop('dir', None); sl.pop('account', None); sl.pop('decryptRun', None); sl.pop('decryptSince', None)
            sl.pop('decryptInfo', None); sl.pop('decryptAsked', None)
            if dec_info.get(sl['file']) is not None:
                sl['decryptInfo'] = dec_info[sl['file']]    # 1.59.0: what its decrypt is at, for the page (decrypt_info)
            # 1.58.0 (#306): the save's own name and note, kept on this computer only (slotnotes.py)
            try:
                sl['noteKey'] = slot_note_key(sl)
            except (OSError, ValueError):
                sl['noteKey'] = None
            sl['note'] = notes.get(sl['noteKey'])
            if sl['file'] in stale:
                sl['decryptStale'] = True       # no progress for a long time: the page offers Try again (GitHub #279)
            for it in sl['items']:
                it.pop('type', None)
        verify = (Path(s['session']), s['user']['id'], s['title'], s['entryId']) if s.get('session') and s.get('user') else None
        snapshot = recovered_key = None
        if s.get('session'):
            active = Path(s['session'])
            s['draftSession'] = hashlib.sha256(str(active).encode()).hexdigest()[:24]
            if active.parent.name == 'recoveries':
                try:
                    source = json.loads((active / 'recovery-source.json').read_text(encoding='utf-8'))
                    s.update(recoveredFrom=source['from'], recoveredSlot=source['slot'])
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            if not s.get('localEdit'):
                snapshot = source_snapshot(active)      # s['snapshot']: below, outside LOCK (statespeed-161)
                if active.parent.name == 'recoveries':
                    recovered_key = recovery_key(active)
        s.pop('session', None)
        s['removedSaves'] = removed_public(STATE.get('removedSaves'))     # 1.60.1: taken out of the send-back
        s['hasSession'] = bool(STATE['session'])
        s['localFrom'] = STATE.get('localFrom') if STATE.get('localEdit') else None     # sendloop-162: local_from
        # 1.60.0 (nostory-160): nothing to send open (no download, or one without edits saved): the download to send
        # instead, for a player who already deleted the PS5's save
        want_kept = not (STATE.get('localEdit') or (STATE['session'] and STATE.get('readyToUpload')))   # kept_send: below
        if s['console']:
            s['console']['sameSubnet'] = same_subnet(s['console']['host'])
            rec = ipv4_remembered(STATE['console'])     # 1.57.0: this PS5 sends back over IPv4 (the automatic fallback)
            s['console']['sendIpv4'] = {'worked': bool(rec.get('worked'))} if rec else None
            # 1.57.0 (#286): this PS5 stalled on the link-local address and this computer has no global IPv6 for it
            s['console']['ipv6Path'] = ipv6_path(STATE['console'])
            # 1.58.0 (#305): while a send-back runs, whether this computer has a global IPv6 address on the network it uses
            # for the PS5 (True, False, None when it can't tell), for the "PS5 connected" checklist's advice
            if JOB.get('kind') == 'upload' and JOB.get('status') == 'running' and STATE['console'].get('host'):
                net = computer_ipv6(STATE['console']['host'])
                s['console']['globalIpv6'] = net['global'] if net else None
        s['job'] = json.loads(json.dumps(JOB)); s['job']['log'] = s['job']['log'][-40:]
        now = time.time()
        for c in (s['job'].get('crypto') or {}).values():      # seconds since the save job started, for the page
            c['elapsed'] = max(0, int(now - c.pop('since', now)))
        job = s['job']                                          # seconds since the job and its stage started, and the estimate
        job['estimate'] = job_estimate(job, now)
        started, since = job.pop('started', None), job.pop('stageSince', None)
        running = job.get('status') == 'running'
        job['elapsed'] = int(max(0, now - started)) if running and started else None
        job['stageElapsed'] = int(max(0, now - since)) if running and since else None
        job.pop('timings', None)
        job['queue'] = job_queue(job)                           # GitHub #253: waiting in GarlicSaves' queue
        job['line'] = line_view(job)                            # the Save Garage line, while this job waits in it
        job.pop('startedMono', None); job.pop('queueWait', None); job.pop('activeMono', None)
        gate = job.get('keyGate')                               # 1.60.0: waiting before the PS5 step (key_gate_wait)
        if isinstance(gate, dict):
            gate['waited'] = int(max(0, time.monotonic() - gate.pop('since', time.monotonic())))
        s['xboxCloud'] = xbox_cloud().public() if getattr(REQUEST, 'loopback', False) else {'supported': False}
        s['titles'] = GTA_TITLES
        s['rememberPairing'] = remember_pairing()
        s['canQuit'] = DESKTOP
        s['shell'] = SHELL or None
        s['version'] = VERSION
        s['update'] = update_state()
        s['garlic'] = garlic_state()
        s['garlicHealth'] = garlic_health()
        s['encryptedCrypto'] = enc_crypto_ready()      # an encrypted PS5 save can be opened and exported (sign-in or worker)
        s['backupService'] = backup_state()
        s['ownPs5'] = own_state()
        s['pool'] = pool_state()
        s['keyService'] = key_service_state()
        s['queueWait'] = queue_state()
        s['awake'] = AWAKE.active()                     # awake-161: the computer is kept from sleeping for a job now
        s['saveLine'] = line_state()
        s['reachOut'] = reach_out_state()
        s['oldMacPorts'] = OLD_MAC_PORTS                  # #374: macOS before 10.14, not root: the ports need admin rights
        fo = failover_state()
        if fo is not None:
            s['failover'] = fo
    parts.mark('the state under LOCK')
    # statespeed-161: what reads the folders runs here, outside LOCK, and reuses what it read for a few seconds
    # (scan_cached). Every poll read every download's folder under LOCK in 1.60.x: 10 to 18 s on a slow disk.
    if snapshot is not None:
        s['snapshot'] = {'date': snapshot.name, 'sent': (snapshot / 'uploaded').exists(),
                         'older': snapshot.name < max(snapshot_history(cached=True, wait=not polling), default=snapshot.name)}
        if recovered_key:
            s['snapshot']['recovery'] = recovered_key
    parts.mark('the download open (snapshot_history)')
    # 1.60.0 (nostory-160): nothing to send open (no download, or one without edits saved): the download to send instead,
    # for a player who already deleted the PS5's save
    s['keptSend'] = kept_send(wait=not polling) if want_kept else None
    parts.mark('keptSend (kept_send)')
    ui_missing = pagecheck.known(UI, say=say_log)       # blackpage-157: the page's own files not all there
    if ui_missing:
        s['uiMissing'] = ui_missing                     # the update step's first start puts the old version back (bootstrap.trial)
    parts.mark('the page\'s files (pagecheck)')
    # Polls snapshot the state under LOCK; hashing must not block other requests.
    s['backupReady'] = None if s['job']['status'] == 'running' else bool(verify and backup_ready(*verify, polling=polling))
    parts.mark('backupReady (backup_ready)')
    # 1.57.0 (encfirst-157): what is left to do on this computer and at GarlicSaves before the delete step can show
    s['sendPrep'] = None if s['job']['status'] == 'running' else send_prep_state()
    parts.mark('sendPrep (send_prep_state)')
    # 1.57.0: how many downloads this computer keeps (every PS5's), and where, so the page can say they are safe before a
    # PS5 is found; to this computer only, as the lists are
    here = getattr(REQUEST, 'loopback', False)
    s['savesHere'] = saves_here(wait=not polling) if here else None
    s['savesFolder'] = str(saves_folder()) if here else None
    s['dataFolder'] = str(DATA) if here else None       # 1.57.0: where a full drive or a refused write is (disk_full)
    parts.mark('savesHere (offline_backups)')
    slow = parts.report()
    if slow:
        print(slow, flush=True)
    return s


def saves_here(wait=True):
    """state.savesHere: how many downloads offline_backups() finds, kept for a few seconds (scan_cached)."""
    consoles = DATA / 'consoles'
    return scan_cached('savesHere', str(DATA), folder_stamp(consoles), lambda: len(offline_backups()), wait=wait)


# GitHub #253: the page's "Waiting in the GarlicSaves queue" (state.job.queue) while a pairing, download or send-back
# waits for its transfer keys there: shown once a key request has waited QUEUE_SHOW seconds, and between a download's
# tries (key_queue_wait) or a pairing's (pair_key_retry).
QUEUE_SHOW = 5
QUEUE_KINDS = ('pair', 'download', 'upload')
QUEUE_STAGES = ('connecting', 'key_queue_wait', 'pair_waiting_console', 'pair_reading', 'pair_key_retry', 'waiting_console',
                'console_connected')


def job_queue(job):
    """state.job.queue: {'waited' (seconds since this job first waited in GarlicSaves' queue), 'status' ('queued',
    'running', 'limited' (GarlicSaves' rate limit), 'held' (Save Garage's own pause) or 'retry' (between tries)),
    'position', 'eta' (when GarlicSaves gives them), 'retryIn' (seconds to the next try), 'tries', 'limit' (the
    queue-wait setting in minutes, None: no limit)}, or None. job: the copy public_state sends, before the times it
    keeps for this are taken out. Only while Save Garage waits in the queue (the setting is on)."""
    if job.get('status') != 'running' or job.get('kind') not in QUEUE_KINDS or job.get('stage') not in QUEUE_STAGES:
        return None
    if not G.holds():
        return None
    q, t0, now = job.get('queueWait') or {}, job.get('startedMono'), time.monotonic()
    r = RELAY['r']
    live = r.live(t0) if r is not None and t0 is not None else None
    if live and now - live['started'] < QUEUE_SHOW:
        live = None
    between = job.get('stage') in ('key_queue_wait', 'pair_key_retry')
    if not live and not between:
        return None
    since = [x for x in (q.get('since'), live['started'] if live else None) if x is not None]
    status = ({'rate_limited': 'limited'}.get(live['status'], live['status']) if live else 'retry')
    return {'waited': int(max(0, now - min(since))) if since else 0, 'status': status,
            'position': live['position'] if live else None, 'eta': live['eta'] if live else None,
            'retryIn': job.get('wait') if job.get('stage') == 'key_queue_wait' else None,
            'tries': q.get('tries', 0), 'limit': queue_wait_minutes()}


def line_view(job):
    """state.job.line: where this job stands in the Save Garage line (saveline.Line.public, plus 'canSkip' and the
    job's kind), or None when it isn't waiting there."""
    if job.get('status') != 'running':
        return None
    v = LINE.public()
    if v is None:
        return None
    if v['state'] == 'admitted' and not (v['lane'] == 'transfer' and v.get('startIn') is not None):
        return None                             # its turn: the job goes on as usual
    v['canSkip'] = v['state'] != 'admitted' and line_can_skip(v['lane'])
    v['limit'] = queue_wait_minutes()          # the player's wait limit: the page says so when the ETA is past it
    return v


def update_state():
    """state.update for the page (docs/API.md): the updater's status, plus whether Restart now can be used."""
    u = UPDATER.public()
    u['canRestart'] = u['status'] == 'ready' and JOB['status'] != 'running' and not RESTART.is_set()
    u['restarting'] = RESTART.is_set()
    return u


# ---------------- Xbox-format saves: engine/app_xboxsaves.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_xboxsaves')


# ---------------- Saves from other platforms: engine/app_platforms.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_platforms')



# ---------------- VODKA saves on this computer: engine/app_vodka.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_vodka')

# ---------------- Encrypted PS5 saves: engine/app_encsaves.py, run here in app's namespace (moved there in Garage Pro) ----------------
_include('app_encsaves')

# ---------------- Compare two saves: engine/app_compare.py, run here in app's namespace (Garage Pro) ----------------
_include('app_compare')


class H(BaseHTTPRequestHandler):
    server_version = "SaveGarage"

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, raw=None, ctype='application/json; charset=utf-8', headers=None):
        body = raw if raw is not None else json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if 'Cache-Control' not in (headers or {}):
            self.send_header('Cache-Control', 'no-store')
        # secapp-160: no answer is ever read as another type, and another website can't embed one (an <img>, a <script>
        # or a <link> pointing here): only this page, from this server, uses what it serves
        if 'X-Content-Type-Options' not in (headers or {}):
            self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.end_headers(); self.wfile.write(body)

    def _octets(self, n, limit=xboxsave.MAX_FILE, empty=False):
        """The request body as raw bytes: application/octet-stream, at most limit bytes."""
        if self.headers.get_content_type() != 'application/octet-stream' or not (0 if empty else 1) <= n <= limit:
            raise Fail('xbox_bad_upload', 'application/octet-stream, 1 to %d bytes' % limit)
        data = self.rfile.read(n) if n else b''
        if len(data) != n:
            raise Fail('xbox_bad_upload', 'the upload ended early')
        return data

    def _json_body(self, n):
        if not 0 < n <= 65536:
            raise Fail('bad_request')
        body = json.loads(self.rfile.read(n) or b'{}')
        if not isinstance(body, dict):
            raise Fail('bad_request')
        return body

    def _xbox(self, method, url, n=0):
        """The /api/xbox/ endpoints (docs/API.md, "Xbox saves"). This computer only, whatever SAVEGARAGE_ALLOW says."""
        path, q = url.path, parse_qs(url.query)
        try:
            try:
                local = ipaddress.ip_address(self.client_address[0]).is_loopback
            except ValueError:
                local = False
            if not local:
                return self._send(403, {'error': 'forbidden'})
            if method == 'GET' and path == '/api/xbox/status':
                return self._send(200, xbox_status())
            if method == 'GET' and path == '/api/xbox/jsav':          # an import's JSAV, for the local-file editor
                d = xbox_import_dir((q.get('id') or [''])[0])
                name = json.loads((d / 'info.json').read_text('utf-8'))['name']
                return self._send(200, raw=(d / 'save.jsav').read_bytes(), ctype='application/octet-stream',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name})
            if method == 'POST' and path == '/api/xbox/inspect':      # what a file is; no key needed, nothing kept
                return self._send(200, xboxsave.detect(self._octets(n)))
            if method == 'POST' and path == '/api/xbox/import':
                return self._send(200, xbox_import(self._octets(n)))
            if method == 'POST' and path == '/api/xbox/export':
                if q.get('slot'):                                     # a slot of the PS5 download
                    if JOB['status'] == 'running':
                        raise Fail('busy')
                    data = xbox_export_slot(q['slot'][0])
                elif q.get('id'):                                     # an import, unchanged or with the edited JSAV
                    data = xbox_export_import(q['id'][0], self._octets(n, empty=True) if n else None)
                else:
                    raise Fail('bad_request')
                z, name = xbox_zip(data)
                return self._send(200, raw=z, ctype='application/zip',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name})
            if method == 'GET' and path == '/api/platform/status':
                return self._send(200, platform_status())
            if method == 'POST' and path == '/api/platform/inspect':     # what a file or zip is, kept for open and export
                return self._send(200, platform_store((q.get('name') or [''])[0], self._octets(n, limit=platforms.MAX_UPLOAD)))
            if method == 'POST' and path == '/api/platform/open':        # one save of an upload, in the editor
                body = self._json_body(n)
                platform_open(body.get('id'), body.get('save'), body.get('platform'))
                return self._send(200, public_state())
            if method == 'POST' and path == '/api/platform/export':      # the save written for a platform
                return self._send(200, platform_export(self._json_body(n)))
            if method == 'GET' and path == '/api/platform/download':
                data, info = platform_download((q.get('id') or [''])[0])
                return self._send(200, raw=data, ctype='application/zip' if info['name'].endswith('.zip') else 'application/octet-stream',
                                  headers={'Content-Disposition': content_disposition(info['name'])})
            if method == 'GET' and path == '/api/vodka/status':          # VODKA's saves on this computer (vodka.py)
                return self._send(200, vodka_status())
            if method == 'POST' and path == '/api/vodka/folder':         # the folder the player chose, or forget it
                return self._send(200, vodka_choose(self._json_body(n)))
            if method == 'POST' and path == '/api/vodka/open':           # one of VODKA's saves, in the editor
                vodka_open(self._json_body(n))
                return self._send(200, public_state())
            if method == 'POST' and path == '/api/vodka/write':          # a save into a VODKA slot, as a new version
                return self._send(200, vodka_write(self._json_body(n)))
            if method == 'POST' and path == '/api/xbox/keys':
                if self.headers.get_content_type() == 'application/octet-stream':
                    if n > xboxsave.MAX_KEY_FILE:         # far bigger than the key file: say it's the wrong file, not "too big"
                        raise Fail('xbox_keys_unknown', 'file too big for the key file')
                    xbox_install_keys(self._octets(n, limit=xboxsave.MAX_KEY_FILE))
                else:
                    body = json.loads(self.rfile.read(n) or b'{}') if 0 < n <= 4096 else {}
                    if not isinstance(body, dict):
                        raise Fail('bad_request')
                    if body.get('forget') is True:
                        (xbox_dir() / 'keys.json').unlink(missing_ok=True)
                    elif body.get('fetch') is True:
                        xbox_fetch_keys()
                    else:
                        raise Fail('bad_request')
                return self._send(200, xbox_status())
            return self._send(404, {'error': 'not_found'})
        except xboxsave.XboxSaveError as e:
            body = {'error': e.code, 'detail': e.detail}
            if getattr(e, 'info', None):        # vodkawrite-162: the VODKA folder refused, the version that doesn't read
                body['vodka'] = e.info
            return self._send(409, body)
        except Fail as e:
            return self._send_fail(e)
        except (KeyError, ValueError) as e:
            return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        except Exception as e:
            coded = os_fail(e)                  # a full drive, the data folder refused (1.57.0)
            if coded is not None:
                return self._send_fail(coded)
            return self._send(500, {'error': 'internal', 'detail': self._why(e)})

    def _enc(self, method, url, n=0):
        """The /api/local-enc/ endpoints (docs/API.md, "Encrypted PS5 saves"). EXPERIMENTAL. This computer only: every
        /api/local- path is (_local_only)."""
        path, q = url.path, parse_qs(url.query)
        try:
            if method == 'POST' and path == '/api/local-enc/inspect':    # an image or a zip: kept, and what it holds
                return self._send(200, enc_store((q.get('name') or [''])[0], self._octets(n, limit=encsave.MAX_UPLOAD)))
            if method == 'POST' and path == '/api/local-enc/open':       # decrypt one image and open it (a job)
                body = self._json_body(n)
                return self._send(200, {'job': enc_open_start(body.get('id'), body.get('name'))})
            if method == 'POST' and path == '/api/local-enc/export':     # encrypt the edited save again (a job)
                return self._send(200, {'job': enc_export_start(self._json_body(n))})
            if method == 'GET' and path == '/api/local-enc/download':    # the last export, under the image's own name
                data, name = enc_download((q.get('selectionId') or [''])[0])
                return self._send(200, raw=data, ctype='application/octet-stream',
                                  headers={'Content-Disposition': content_disposition(name)})
            return self._send(404, {'error': 'not_found'})
        except xboxsave.XboxSaveError as e:
            return self._send(409, {'error': e.code, 'detail': e.detail})
        except Fail as e:
            return self._send_fail(e)
        except (KeyError, ValueError) as e:
            return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        except Exception as e:
            coded = os_fail(e)                  # a full drive, the data folder refused (1.57.0)
            if coded is not None:
                return self._send_fail(coded)
            return self._send(500, {'error': 'internal', 'detail': self._why(e)})

    def _send_fail(self, e):
        """A Fail as the request's answer (409): its code and detail, and for disk_full the bytes free and needed."""
        body = {'error': e.code, 'detail': str(e.detail)}
        if e.code == 'disk_full':
            body['detail'] = scrub(body['detail'])
            body.update({k: e.info[k] for k in ('free', 'need') if k in e.info})
        elif e.code == 'data_folder_denied':
            body['detail'] = scrub(body['detail'])
        if isinstance(e.info.get('found'), dict):   # a zip with no story save: how many files and their names (1.57.0)
            body['found'] = e.info['found']
        return self._send(409, body)

    def _local_only(self, token=True):
        REQUEST.loopback = False
        try:                                    # only clients from SAVEGARAGE_ALLOW networks
            client = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        REQUEST.loopback = client.is_loopback
        path = urlsplit(self.path).path
        if not client.is_loopback and (path.startswith(('/api/local-', '/api/xbox-cloud/', '/api/worker/', '/api/mymods/hq')) or path in
                ('/api/open-history', '/api/recover-slot', '/api/offline-backups', '/api/open-backup-slot', '/api/signout')
                or (getattr(self, 'command', '') == 'POST' and path.startswith('/api/outfit-art'))   # writes to the data folder
                or (STATE.get('localEdit') and path.startswith('/api/'))):
            return False
        if not any(client in net for net in ALLOW_NETS):
            return False
        host = (self.headers.get('Host') or '').split(':')[0]
        if host not in OK_HOSTS:
            return False
        o = self.headers.get('Origin')
        if o and not same_origin(o, self._port()):
            return False
        return not (token and TOKEN) or self._has_token()      # no desktop token set: nothing more to check

    def _port(self):
        """The port this server listens on (PORT, or the one a test server was given)."""
        try:
            return int(self.server.server_address[1])
        except (AttributeError, IndexError, TypeError, ValueError):
            return PORT

    def _has_token(self):
        """With SAVEGARAGE_TOKEN set: whether the request carries it, as the X-SaveGarage-Token header or the cookie."""
        if not TOKEN:
            return True
        got = self.headers.get('X-SaveGarage-Token')
        if got is None:
            for part in (self.headers.get('Cookie') or '').split(';'):
                name, _, value = part.strip().partition('=')
                if name == COOKIE:
                    got = value
                    break
        return got is not None and secrets.compare_digest(got.encode('utf-8', 'replace'), TOKEN.encode('ascii'))

    def _start_session(self, given):
        """GET /?sg_token=<token>: a desktop app opens the page with its token. Sets the session cookie and goes on to
        the page, so the token doesn't stay in the address bar."""
        if not self._local_only(token=False) or not secrets.compare_digest(given.encode('utf-8', 'replace'), TOKEN.encode('ascii')):
            return self._send(403, {'error': 'forbidden'})
        self.send_response(303)
        self.send_header('Location', '/')
        self.send_header('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Strict' % (COOKIE, TOKEN))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def send_response(self, code, message=None):
        self._answered = True                   # a status line went out: an error after it can't be a new answer
        super().send_response(code, message)

    def _why(self, e):
        """internal_detail for this request: its method and path (never its query, which may hold the token)."""
        return internal_detail(e, '%s %s' % (getattr(self, 'command', '') or '?', urlsplit(self.path or '').path))

    def _unexpected(self, e):
        """internalopen-160: an exception no handler caught. Until 1.60.1 it closed the connection without an answer, so
        the page got only "Failed to fetch" and showed Problem: internal with nothing under Show details. Now it is
        a 500 internal with the step, the exception's class and where it was raised (internal_detail), also in the
        app's log. A client that went away gets nothing more."""
        if isinstance(e, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        why = self._why(e)
        say_log('internal error: ' + why)
        if getattr(self, '_answered', False):
            return
        try:
            self._send(500, {'error': 'internal', 'detail': why})
        except OSError:
            pass

    def do_GET(self):
        self._answered = False
        try:
            self._do_get()
        except Exception as e:
            self._unexpected(e)

    def _do_get(self):
        path = urlsplit(self.path).path
        if path == '/api/state' or not path.startswith('/api/'):
            with watch_slow('GET ' + path):        # these answer at once: a slow one says where it waits
                return self._get()
        return self._get()

    def _get(self):
        url = urlsplit(self.path)
        path = url.path
        if TOKEN and path == '/' and 'sg_token' in parse_qs(url.query):
            return self._start_session(parse_qs(url.query)['sg_token'][0])
        if not self._local_only():
            if TOKEN and not path.startswith('/api/') and self._local_only(token=False):
                return self._send(403, raw=CLOSED_PAGE, ctype='text/html; charset=utf-8')
            return self._send(403, {'error': 'forbidden'})
        if path.startswith(('/api/xbox/', '/api/platform/', '/api/vodka/')):
            return self._xbox('GET', url)
        if path.startswith('/api/local-enc/'):
            return self._enc('GET', url)
        if path == '/api/local-file':
            with LOCK:
                if (not STATE.get('localEdit') or parse_qs(url.query).get('selectionId') != [STATE['selectionId']]):
                    return self._send(409, {'error': 'selection_changed'})
                return self._send(200, raw=local_result(STATE['slots'][0]).read_bytes(), ctype='application/octet-stream')
        if path == '/api/offline-backups':
            backups = offline_backups()
            query = parse_qs(url.query)
            if 'backup' in query:
                session = _resolve_offline_session(query['backup'][0])
                if session is None:
                    return self._send(404, {'error': 'bad_slot'})
                saves = backup_saves(session)
                notes, owner = note_store(), download_owner(source_snapshot(session))
                keys = {name: download_note_key(session, name, owner) for name in saves}
                return self._send(200, {'slots': {name: s['title'] for name, s in saves.items()},
                                        'savedAt': {name: s['savedAt'] for name, s in saves.items()},
                                        # retrydec-161: its story saves not decrypted yet, {name: when the PS5 wrote it}
                                        'waiting': kept_waiting(query['backup'][0], session),
                                        # 1.58.0 (#306): each save's own name and note, kept on this computer only
                                        'notes': {name: dict(notes.get(k) or {}, key=k) for name, k in keys.items() if k}})
            return self._send(200, dict(downloads_listing(), folder=str(saves_folder())))
        if path == '/api/drafts':                  # the unsaved edits kept for the saves open now (drafts.py)
            keys = [k for k in parse_qs(url.query).get('keys', [''])[0].split(',') if k][:64]
            mine = draft_keys()
            return self._send(200, {'drafts': draft_store().get([k for k in keys if k in mine])})
        if path == '/api/local-library':
            return self._send(200, {'files': local_edit_files()})
        if path == '/api/local-history':
            with LOCK:
                history = snapshot_history()
                recoveries = [{'id': recovery_key(copy), 'date': date, 'created': int(recovery_made(copy))}
                                  for date in sorted(history, reverse=True) for copy in recovery_copies(history[date])]
                host = (STATE.get('console') or {}).get('hostId')
                # 1.57.0: the other PS5s' downloads too (elsewhere, opened as files as before a PS5 is chosen), and the
                # chosen PS5's not decrypted yet, so no download on this computer is ever missing from the list
                others = downloads_listing(exclude=host) if host else downloads_listing()
                return self._send(200, {'sessions': sorted(history, reverse=True), 'recoveries': recoveries,
                                            'sent': [k for k, p in history.items() if (p / 'uploaded').exists()],
                                            'notDecrypted': [k for k, p in history.items() if not has_decrypted(p)],
                                            'console': host, 'consoles': others['consoles'],
                                            'elsewhere': others['backups'], 'elsewhereRecoveries': others['recoveries'],
                                            'elsewhereSent': others['sentIds'], 'elsewhereNotDecrypted': others['notDecrypted'],
                                            'folder': str(saves_folder())})
        if path == '/api/pending-decrypt':
            return self._send(200, {'pending': pending_decrypt_public()})
        if path == '/api/garlic/stats':                # GarlicSaves right now, for a waiting line or a GarlicSaves problem card (1.59.0)
            return self._send(200, GARLIC_STATS.get())
        if path == '/api/key-check':                   # the Send back step, before it says to delete the PS5 save (1.56.0)
            return self._send(200, key_service_check())
        if path == '/api/firewall':                    # Windows only: the inbound rules pairing needs, the network profile, third-party firewalls (read only)
            return self._send(200, winfirewall.status(FW_PROGRAM))
        if path == '/api/update/notes':                # the latest release's notes, as plain text, for the update prompt
            return self._send(200, UPDATER.notes())
        if path == '/api/state':
            LAST_SEEN['t'] = time.time()
            return self._send(200, public_state(polling=parse_qs(url.query).get('verifyBackup') != ['1']))
        if path == '/api/savedata':                     # browse any section of the save
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import savebrowse
                b = slot_bytes(slot)
                if not q.get('section'):
                    return self._send(200, {'sections': savebrowse.sections(b)})
                p = json.loads((q.get('path') or ['[]'])[0])
                if not isinstance(p, list) or not all(isinstance(x, (str, int)) for x in p):
                    raise ValueError('bad path')
                offset = int((q.get('offset') or ['0'])[0])
                if offset < 0:                  # a slice from the end, not a page of members
                    raise ValueError('bad offset')
                return self._send(200, savebrowse.node(b, int(q['section'][0], 16), p, offset, 200))
            except Exception as e:
                return self._send(400, {'error': 'bad_request', 'detail': repr(e)[:300]})
        if path == '/api/compare':                      # Garage Pro: what differs between two open saves
            status, body = compare_view(parse_qs(url.query))
            return self._send(status, body)
        if path == '/api/health':                       # Garage Pro: is this save in the shape the game writes
            status, body = health_view(parse_qs(url.query))
            return self._send(status, body)
        if path == '/api/gp/starter-file':              # Garage Pro: a ready-made save's file, for the Xbox steps' Open a save
            import gpstarter
            try:
                data = gpstarter.read((parse_qs(url.query).get('id') or [''])[0])
            except gpstarter.StarterError as e:
                return self._send(404 if e.code in ('no_starter', 'missing') else 500, {'error': 'starter_' + e.code})
            return self._send(200, raw=data, ctype='application/octet-stream', headers={'Content-Disposition': content_disposition('memory.dat')})
        if path == '/api/gp/starters':                  # Garage Pro's ready-made saves (engine/gpstarter.py)
            import gpstarter
            return self._send(200, {'starters': gpstarter.listing()})
        if path in ('/api/gp/pack', '/api/gp/kit'):     # Garage Pro's packs and kits: edits worked out, nothing written
            status, body = (gp_pack_view if path == '/api/gp/pack' else gp_kit_view)(parse_qs(url.query))
            return self._send(status, body)
        if path == '/api/gp/update':                    # Garage Pro's version and its own updates (engine/gpupdate.py)
            return self._send(200, GP_UPDATER.public())
        if path == '/api/search':                       # Garage Pro: every place a value or a name appears in an open save
            status, body = search_view(parse_qs(url.query))
            return self._send(status, body)
        if path == '/api/world':                        # time of day, health and armour, the characters, levels, capacities, the map and the position (the Teleport tab, while savedit.TELEPORT is on)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import world, player, levels, growth, fog, teleport, radio, phonecontacts, newsapp
                b = slot_bytes(slot)
                out = world.read(b)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            out['errors'] = {}
            mods = (('player', player), ('levels', levels), ('growth', growth), ('fog', fog), ('radio', radio), ('contacts', phonecontacts),
                    ('news', newsapp)) + ((('teleport', teleport),) if savedit.TELEPORT else ())
            for key, mod in mods:   # each on its own: one that can't be read leaves the rest working
                try:
                    out[key] = mod.read(b)
                except Exception as e:
                    out[key], out['errors'][key] = None, repr(e)[:200]
            return self._send(200, out)
        if path == '/api/teleport/ground':              # where a marker on the Teleport tab's map puts the player (no save needed, nothing written)
            if not savedit.TELEPORT:
                return self._send(404, {'error': 'not_found'})
            q = parse_qs(url.query)
            try:
                import teleport
                x, y = (float((q.get(a) or [''])[0]) for a in ('x', 'y'))
                level = (q.get('level') or ['street'])[0]
                if level not in teleport.LEVELS:
                    raise ValueError(level)
                return self._send(200, dict(teleport.ground(x, y, level), problem=None))
            except ValueError:
                return self._send(400, {'error': 'bad_request'})
            except Exception as e:
                import featurelib
                if isinstance(e, featurelib.FeatureError):      # out_of_range, teleport_water, teleport_no_ground: said on the page
                    return self._send(200, {'problem': str(e)})
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/completion':                   # the Completion tab: stunts and their counters
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                b = slot_bytes(slot)
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            # each part on its own: one a save can't show yet (an early save lacks some records) leaves the rest working
            out, errors = {}, {}
            for key, fn in completion_readers(b, out):
                try:
                    out[key] = fn()
                except Exception as e:
                    out[key], errors[key] = None, repr(e)[:200]
            out['errors'] = errors
            return self._send(200, out)
        if path == '/api/progress-export':              # 1.60.0 Export progress (progexport.py): read only, nothing written
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            fmt = (q.get('format') or ['json'])[0]
            if fmt not in ('json', 'csv'):
                return self._send(400, {'error': 'bad_request'})
            try:
                import progexport
                doc = progress_export(slot_bytes(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
            name = progexport.file_name(doc, fmt)
            if fmt == 'csv':
                return self._send(200, raw=progexport.to_csv(doc).encode('utf-8'), ctype='text/csv; charset=utf-8',
                                  headers={'Content-Disposition': 'attachment; filename="%s"' % name, 'X-Content-Type-Options': 'nosniff'})
            return self._send(200, raw=json.dumps(doc, ensure_ascii=False, indent=1).encode('utf-8'),
                              headers={'Content-Disposition': 'attachment; filename="%s"' % name, 'X-Content-Type-Options': 'nosniff'})
        if path == '/api/completion/reapply':           # done lines the same pick would still change (reapply.py)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import reapply
                return self._send(200, {'lines': cached(('reapply', slot['file']), lambda: reapply.check(slot_bytes(slot)))})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/trophies':                   # the Trophies tab: each story trophy's state and what can be set
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import trophydata
                return self._send(200, trophydata.read(slot_bytes(slot)))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/missions':                   # the Missions tab: the story's missions and which are done (read only)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import missions
                return self._send(200, missions.read(slot_bytes(slot)))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/items/catalog':               # every item the Wardrobe and gear section can add (static)
            try:
                return self._send(200, raw=item_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garments':                    # the clothing catalogue (static, no save needed, nothing written)
            try:
                return self._send(200, raw=garment_catalog())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garment-names':              # the garments' names in the page's language (static, display only)
            try:
                lang = (parse_qs(url.query).get('lang') or [''])[0]
                return self._send(200, raw=garment_names(lang if re.fullmatch(r'[a-zA-Z]{2}(?:-[A-Za-z]{2})?', lang) else 'en'))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/models3d':                    # 3D: where the Save Garage 3D models are, under the grant (1.57.0)
            grant = ASSET_GRANTS.get(force=parse_qs(url.query).get('renew') == ['1']) if models3d.needs_grant(CFG) else None
            out = models3d.index(CFG, grant)
            if MAP_ART_DIR:                            # dev only: the map art served from this computer (see MAP_ART_DIR)
                out = dict(out, mapArt='/mapart/')
            return self._send(200, out)
        if path == '/api/outfit-art':                  # local user-supplied outfit screenshots (read only, never cached)
            try:
                return self._send(200, outfit_art_manifest())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path.startswith('/api/outfit-art/'):
            got = outfit_art_file(path[len('/api/outfit-art/'):])
            if not got:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=got[0], ctype=got[1], headers={'X-Content-Type-Options': 'nosniff'})
        if path == '/api/items':                       # what each character of this save has of the catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_items(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/now':              # the look each character has in the save as last written (slot_looks_now, 1.60.0)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, slot_looks_now(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/presets':          # Character looks of the game's other people (charlooks.generated, 1.58.0): no save read
            try:
                import charlooks
                return self._send(200, charlooks.generated())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/charlooks/hash':             # 1.62.0 (anyhash-162): what a typed custom hash is (charlookshash.check): no save read
            q = parse_qs(url.query)
            try:
                import charlookshash
                import featurelib as _fl
                one = lambda k: (q.get(k) or [''])[0][:120]          # noqa: E731
                return self._send(200, charlookshash.check(one('who'), one('part'), one('hash'), one('slot') or None))
            except _fl.FeatureError as e:
                return self._send(200, {'refused': str(e)})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/modded-looks':               # Saved outfits' Tryhard and modded looks (moddedlooks.py): no save read
            try:
                import moddedlooks
                return self._send(200, moddedlooks.read())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path in ('/api/outfit-editor', '/api/outfit-editor/export'):   # the outfit editor's data, or one slot as JSON
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import outfiteditor
                if path == '/api/outfit-editor':          # read once a save (the page asks again after each save and undo)
                    return self._send(200, cached(('outfitEditor', slot['file']), lambda: outfiteditor.read(slot_bytes(slot))))
                return self._send(200, outfiteditor.export(slot_bytes(slot), (q.get('who') or [''])[0], (q.get('slot') or [''])[0]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/mymods/hq':                   # EXPCODES' FORK: Import 3D models (mmhq.py): the import now, and what ui/mm-hq holds
            import mmhq
            return self._send(200, mmhq.status(UI))
        if path == '/api/mymods/char':                # EXPCODES' FORK: Character glitches, the kits and model now, with ?cat=1 what can be put on (mmchar.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import mmchar
                out = mmchar.read(slot_bytes(slot))
                if (q.get('cat') or [''])[0]:
                    out['catalogue'] = mmchar.catalogue()
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/story-hair':                  # Lucia's story hairstyle now, and with ?style= what a swap would change (storyhair.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import storyhair
                import featurelib as _fl
                out = storyhair.read(slot_bytes(slot))
                style = (q.get('style') or [''])[0]
                if style:                                 # nothing is written
                    try:
                        out['preview'] = storyhair.preview(slot_bytes(slot), {'lucia': {'style': style, 'colour': (q.get('colour') or ['keep'])[0]}})
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/equip':                       # look an item hash up for one character, and preview equipping it (equip.py)
            q = parse_qs(url.query)
            slot = slot_by_file((q.get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import equip
                import featurelib as _fl
                who, h = (q.get('who') or [''])[0], (q.get('hash') or [''])[0]
                out = {'item': cached(('equip', slot['file'], who, h), lambda: equip.inspect(slot_bytes(slot), who, h))}
                mode = (q.get('mode') or [''])[0]
                if mode in ('equip', 'unequip'):          # what applying it would do (nothing is written)
                    edit = {who: {mode: [h], 'addIfMissing': (q.get('add') or [''])[0] == '1',
                                  'acknowledgeUnverified': (q.get('ack') or [''])[0] == '1'}}
                    if mode == 'unequip' and (q.get('kept') or [''])[0] == '1':
                        edit[who]['takeOffKept'] = True      # the Outfit editor's "Take off" (an unequip only, equip.py)
                    try:
                        out['preview'] = equip.preview(slot_bytes(slot), edit)
                    except _fl.FeatureError as e:
                        out['refused'] = str(e)
                return self._send(200, out)
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/item-code':                   # 1.57.0 Add by item code: what a code is and which way adds it (itemcode.py)
            try:                                       # static: no save read, nothing written
                import itemcode
                return self._send(200, itemcode.lookup((parse_qs(url.query).get('code') or [''])[0][:160]))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/garage/mods':                 # the Garage mod editor's slots and options for some models (static data)
            try:
                import garage
                models = [x for v in parse_qs(url.query).get('model') or [] for x in v.split(',') if x][:400]
                return self._send(200, garage.mod_catalogue(models))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage/buildpresets':         # BUILD PRESETS (buildpreset.py, 1.60.0): the presets kept on this computer
            try:
                return self._send(200, build_presets_list())
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage/partswap':             # the Mod shop's parts from other cars for a model (static data;
            try:                                       # garage.py PARTS FROM OTHER CARS, EXPERIMENTAL)
                import garage
                q = parse_qs(url.query)
                model, donor = (q.get('model') or [''])[0], (q.get('donor') or [None])[0]
                return self._send(200, garage.partswap_catalogue(model, donor))
            except Exception as e:
                code = str(e) if type(e).__name__ == 'FeatureError' else 'internal'
                return self._send(400 if code != 'internal' else 500, {'error': code, 'detail': self._why(e) if code == 'internal' else scrub(repr(e))[:300]})
        if path == '/api/wardrobe-check':              # an earlier clothing edit missing from this download (wardrobecheck.py)
            try:
                return self._send(200, wardrobe_check())
            except Fail as e:
                return self._send(404, {'error': e.code})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/cloud-check':                 # Check my saves for cloud problems (cloudcheck.py): nothing is changed
            try:
                return self._send(200, cloud_check())
            except Fail as e:
                return self._send(404, {'error': e.code})
        if path == '/api/mymods/origwords':            # EXPCODES' FORK: every car's part words in the save as downloaded (Start fresh)
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                import garage as _g
                r = _g.read(slot_bytes(slot))
                return self._send(200, {'words': {v['key']: (v.get('mods') or {}).get('words') for v in r['vehicles'] if v.get('key')}, 'base': mm_base_words(slot)})
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path == '/api/garage':                      # the Garage section: vehicles, spots, properties, the model catalogue
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                return self._send(200, raw=slot_garage(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if path in ('/api/slot', '/api/stats'):       # detail data for the editor
            slot = slot_by_file((parse_qs(url.query).get('file') or [''])[0]) if STATE['session'] else None
            if not slot:
                return self._send(404, {'error': 'no_slot'})
            try:
                if path == '/api/slot':
                    return self._send(200, slot_detail(slot))
                return self._send(200, raw=slot_stats(slot))
            except Exception as e:
                return self._send(500, {'error': 'internal', 'detail': self._why(e)})
        if MAP_ART_DIR and path.startswith('/mapart/'):   # dev only (MAP_ART_DIR): a staged map art folder, read only
            f = (MAP_ART_DIR / path[len('/mapart/'):]).resolve()
            if MAP_ART_DIR not in f.parents or not f.is_file() or f.suffix.lower() not in MAP_ART_TYPES:
                return self._send(404, {'error': 'not_found'})
            return self._send(200, raw=f.read_bytes(), ctype=MAP_ART_TYPES[f.suffix.lower()], headers={'X-Content-Type-Options': 'nosniff'})
        base, rel = UI, path.lstrip('/')
        f = (base / (rel or 'index.html')).resolve()
        if base.resolve() not in f.parents or not f.is_file():
            return self._send(404, {'error': 'not_found'})
        if f.name == 'index.html' and f.parent == base.resolve():
            # blackpage-157: index.html's own scripts and stylesheets missing or unreadable would leave a black window
            # with only "Skip to content": say what is missing and how to fix it instead (engine/pagecheck.py)
            found = pagecheck.problems(UI, fresh=True, say=say_log)
            if found:
                return self._send(200, raw=pagecheck.page(found, self.headers.get('Accept-Language') or '', UI).encode('utf-8'),
                                  ctype='text/html; charset=utf-8', headers={
                                      'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
                                      'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; "
                                                                 "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"})
        try:
            data = f.read_bytes()
        except OSError as e:                             # held by an antivirus, or a cloud file not on this computer
            say_log('could not read the page file %s: %s' % (rel or 'index.html', e))
            return self._send(500, {'error': 'unreadable', 'detail': '%s: %s' % (rel or 'index.html', getattr(e, 'strerror', None) or type(e).__name__)})
        # version the script and stylesheet URLs so an update is never served from a stale browser cache. This covers a
        # page that loads; a page left open across Restart now reloads itself when /api/state reports another version
        # (ui/app.js, onState, issue #84), and reads the version it is from out of app.js's own ?v=.
        if f.name == 'index.html':
            data = re.sub(rb'(src|href)="([^"?]+\.(?:js|css))"',
                          rb'\1="\2?v=' + VERSION.encode() + rb'"', data)
        headers = {'X-Content-Type-Options': 'nosniff'}
        if f.suffix == '.html':                          # engine/models3d.py: the page's one policy (Teleport map, View in 3D)
            headers.update({'Content-Security-Policy': models3d.page_csp(data, CFG), 'Referrer-Policy': 'no-referrer'})
        ctype = STATIC_TYPES.get(f.suffix.lower()) or mimetypes.guess_type(str(f))[0] or 'application/octet-stream'
        self._send(200, raw=data, ctype=ctype + ('; charset=utf-8' if f.suffix in ('.html', '.js', '.mjs', '.css') else ''), headers=headers)

    def do_POST(self):
        self._answered = False
        quiet = urlsplit(self.path).path in SCAN_QUIET_POSTS
        if not quiet:
            scans_changed()
        try:
            self._do_post()
        except Exception as e:
            self._unexpected(e)
        finally:
            if not quiet:
                scans_changed()                 # what it changed is read again, not what a poll read meanwhile

    def _do_post(self):
        if not self._local_only():
            return self._send(403, {'error': 'forbidden'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if not 0 <= n <= MAX_BODY:          # secapp-160: a negative length read until the connection closed
                raise Fail('bad_request', 'Content-Length %d' % n)
            if urlsplit(self.path).path.startswith('/api/xbox-cloud/'):
                if urlsplit(self.path).path == '/api/xbox-cloud/prepared':
                    raw = self._octets(n, limit=xboxsave.MAX_FILE)
                    container = parse_qs(urlsplit(self.path).query).get('container', [''])[0]
                    return self._send(200, xbox_cloud().dispatch('prepared', {'container': container, 'data': raw}))
                if not 0 <= n <= 131072:
                    raise Fail('bad_request')
                action = urlsplit(self.path).path[len('/api/xbox-cloud/'):]
                if not re.fullmatch(r'[a-z]{2,12}', action):
                    raise Fail('bad_request')
                return self._send(200, xbox_cloud().dispatch(action, self._json_body(n)))
            if urlsplit(self.path).path.startswith(('/api/xbox/', '/api/platform/', '/api/vodka/')):
                return self._xbox('POST', urlsplit(self.path), n)
            if urlsplit(self.path).path.startswith('/api/local-enc/'):
                return self._enc('POST', urlsplit(self.path), n)
            if urlsplit(self.path).path == '/api/outfit-art':     # a screenshot the user picked, kept in <DATA>/outfit-art/
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= OUTFIT_ART_MAX:
                    raise Fail('bad_request')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('bad_request')
                key = parse_qs(urlsplit(self.path).query).get('key', [''])[0]
                return self._send(200, outfit_art_save(key, data))
            if urlsplit(self.path).path == '/api/local-open':
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('invalid_recovery_file')
                open_decrypted(parse_qs(urlsplit(self.path).query).get('name', [''])[0], data)
                return self._send(200, public_state())
            if urlsplit(self.path).path == '/api/gp/starter':   # Garage Pro: open a ready-made save (engine/gpstarter.py)
                import gpstarter
                if not 0 < n <= 4096:
                    raise Fail('bad_request')
                req = self._json_body(n)
                try:
                    data = gpstarter.read(str(req.get('id') or '') if isinstance(req, dict) else '')
                except gpstarter.StarterError as e:
                    return self._send(404 if e.code in ('no_starter', 'missing') else 500, {'error': 'starter_' + e.code})
                open_decrypted('memory.dat', data)
                return self._send(200, public_state())
            if urlsplit(self.path).path == '/api/recover-slot':
                if STATE.get('localEdit'):
                    raise Fail('selection_changed')
                if not G.key:
                    raise Fail('not_signed_in')
                if self.headers.get_content_type() != 'application/octet-stream' or not 0 < n <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                query = parse_qs(urlsplit(self.path).query)
                name = query.get('file', [''])[0]
                selection = query.get('selectionId', [''])[0]
                if not selection or selection != STATE.get('selectionId'):
                    raise Fail('selection_changed')
                if not slot_by_file(name):
                    if any_slot(name):
                        # 1.60.0 (importsend-160): a save of the download not decrypted yet (decrypt on demand). The file
                        # goes into its decrypted folder, which is encrypted again for the PS5, so it is decrypted first;
                        # until then this said bad_slot ("That save isn't there any more")
                        request_decrypt(name)
                        raise Fail('recover_not_decrypted')
                    raise Fail('bad_slot')
                source_name = query.get('source', [''])[0]
                if not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', source_name):
                    raise Fail('invalid_recovery_file')
                cross_type = (source_name == 'memory.dat') != (inner_name(name) == 'memory.dat')
                if cross_type and query.get('confirmTypeChange') != ['1']:
                    raise Fail('invalid_recovery_file')
                data = self.rfile.read(n)
                if len(data) != n:
                    raise Fail('invalid_recovery_file')
                return self._send(200, {'job': start_job('recover', lambda: job_recover(name, selection, data))})
            if urlsplit(self.path).path == '/api/drafts' and n > 2 * drafts.MAX_DRAFT:
                left = n if n <= 64 * drafts.MAX_DRAFT else 0      # read and dropped, so the answer reaches the page
                while left > 0:
                    got = self.rfile.read(min(left, 1 << 16))
                    if not got:
                        break
                    left -= len(got)
                raise Fail('draft_too_big')
            if n > MAX_JSON_BODY:
                raise Fail('bad_request', 'Content-Length %d' % n)
            body = json.loads(self.rfile.read(n) or b'{}') if n else {}
            path = self.path.split('?')[0]
            if path in ('/api/mymods/hq/ls', '/api/mymods/hq/import'):   # EXPCODES' FORK: Import 3D models (mmhq.py): one step of its folder picker; bring a folder into ui/mm-hq
                import mmhq
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:      # this computer's folders: only from this computer
                    raise Fail('forbidden')
                folder = body.get('path') if isinstance(body, dict) else ''
                try:
                    return self._send(200, mmhq.ls(str(folder or '')) if path.endswith('/ls') else mmhq.start(folder, UI))
                except mmhq.ImportError_ as e:
                    raise Fail(str(e))
            if path == '/api/drafts':                  # one save's unsaved edits kept ({key, draft}), or dropped (draft null)
                if not isinstance(body, dict) or body.get('key') not in draft_keys():
                    raise Fail('bad_slot')       # only a save open now: a draft never lands on another save
                try:
                    if body.get('draft') is None:
                        draft_store().drop(body['key'])
                    else:
                        draft_store().put(body['key'], body.get('file'), body['draft'], body.get('count'), body.get('stunts'))
                except drafts.DraftError as e:
                    raise Fail('draft_too_big' if 'big' in str(e) else 'bad_request', str(e))
                except OSError as e:             # the data folder can't be written: the page keeps its own copy
                    raise Fail('draft_not_kept', repr(e))
                return self._send(200, {'ok': True})
            if path == '/api/slot-note':              # 1.58.0 (#306): {key, name, note}, a save's own name and note (slotnotes.py)
                return self._send(200, set_slot_note(body))
            if path in ('/api/remove-save', '/api/put-back-save'):     # 1.60.1: {file, selectionId} (removedsaves.py)
                body = body if isinstance(body, dict) else {}
                (remove_save if path == '/api/remove-save' else put_back_save)(body.get('file'), body.get('selectionId'))
                return self._send(200, public_state())
            if path == '/api/outfit-art/remove':
                if not isinstance(body, dict):
                    raise Fail('bad_request')
                return self._send(200, outfit_art_remove(body.get('key')))
            if path == '/api/open-backup-slot':
                backup = body.get('backup')
                session = _resolve_offline_session(backup)
                name = body.get('name')
                saves = backup_saves(session) if session is not None else {}
                if not isinstance(name, str) or name not in saves:
                    raise Fail('bad_slot')
                folder = 'sdimg_sce_sdmemory' if name == 'memory.dat' else 'sdimg_SAVEDATA' + name
                with (session / 'dec' / folder / name).open('rb') as source:
                    data = source.read(MAX_RECOVERY + 1)
                title = saves[name]['title']
                open_decrypted(name, data, title, platform_from_backup(session / 'dec' / folder, name, data, title),
                               saved_at=saves[name]['savedAt'], note_key=download_note_key(session, name),
                               from_download=backup)
                return self._send(200, public_state())
            if path == '/api/local-reopen':
                entry = next((e for e in local_edit_files() if e['id'] == body.get('id')), None)
                if not entry:
                    raise Fail('bad_slot')
                saved = DATA / 'decrypted-edits' / entry['id'] / 'edited' / entry['name']
                if not 0 < saved.stat().st_size <= MAX_RECOVERY:
                    raise Fail('invalid_recovery_file')
                kept = platform_reload(DATA / 'decrypted-edits' / entry['id'])
                enc = DATA / 'decrypted-edits' / entry['id'] / ENC_DIR       # opened from an encrypted image: still exportable
                open_decrypted(entry['name'], saved.read_bytes(), (kept or {}).get('info', {}).get('title') or enc_title(enc) or '',
                               kept, saved_at=entry['savedAt'], encrypted=enc if entry['encrypted'] else None,
                               note_key=file_note_key(DATA / 'decrypted-edits' / entry['id'], entry['name']),
                               from_download=read_from_download(DATA / 'decrypted-edits' / entry['id']))
                return self._send(200, public_state())
            if path == '/api/open-history':
                name = body.get('session')
                with LOCK:
                    if JOB['status'] == 'running' or STATE.get('localEdit'):
                        raise Fail('busy')
                    if not STATE.get('console'):
                        raise Fail('no_console')
                    if not isinstance(name, str) or not re.fullmatch(r'[0-9]{8}-[0-9]{6}(?:/[0-9a-f]{24})?', name):
                        raise Fail('bad_slot')
                    if not restore_session(selected_session=name):
                        raise Fail('incomplete_backup')
                    JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                               error=None, hint=None, log=[], accountSaid=False, needPower=False, accounts=None, wait=None)
                    CACHE.clear()
                return self._send(200, public_state())
            if path == '/api/local-close':
                close_decrypted(body.get('selectionId'))
                return self._send(200, public_state())
            if path == '/api/local-delete':
                delete_local_item(body.get('kind'), body.get('id'))
                return self._send(200, {'ok': True, 'state': public_state()})
            if path == '/api/local-open-folder':     # 1.57.0: Open the folder, where a download (or all of them) is kept
                with LOCK:
                    folder = kept_folder(body.get('id') if isinstance(body, dict) else None)
                open_folder(folder)
                return self._send(200, {'opened': True, 'path': str(folder)})
            if path == '/api/firewall/allow':          # Windows only, on the player's click: add the two rules elevated (UAC prompt)
                if not winfirewall.supported():
                    raise Fail('not_supported')
                body = body if isinstance(body, dict) else {}
                public = body.get('public') is True                # the rules for Public networks too: only when the player chose it
                return self._send(200, winfirewall.allow(DATA, FW_PROGRAM, public=public, private=not public or body.get('private') is not False))
            if path == '/api/firewall/disable':        # Windows only, on the player's click: turn off the block rules it was shown (UAC prompt)
                if not winfirewall.supported():
                    raise Fail('not_supported')
                ids = body.get('ids') if isinstance(body, dict) else None
                if not isinstance(ids, list) or not ids or len(ids) > 64 or not all(isinstance(i, str) and 0 < len(i) <= 1024 for i in ids):
                    raise Fail('bad_request')
                return self._send(200, winfirewall.disable_blocks(ids, FW_PROGRAM))
            if path == '/api/gp/kits':                  # Garage Pro's kits: save one from a save, or delete one (nothing in a save changes)
                status, out = gp_kit_post(body)
                return self._send(status, out)
            if path == '/api/gp/update':                # Garage Pro's own updates: check, download, restart, automatic on/off
                status, out = gp_update_post(body)
                return self._send(status, out)
            if STATE.get('localEdit'):
                xbox_multi = STATE.get('xboxCloudSession') and path in ('/api/patch-many', '/api/copy-edits')
                if path not in ('/api/patch', '/api/preview', '/api/stunt-edits', '/api/cancel', '/api/quit', '/api/network',
                                '/api/restore', '/api/update/check', '/api/update/settings', '/api/update/restart', '/api/update/install',
                                '/api/outfit-editor/check', '/api/outfit-editor/import', '/api/garage/share', '/api/charlooks/check',
                                '/api/garage/import', '/api/garage/remove-preview', '/api/garage/buildpresets',
                                '/api/garage/buildpreset-preview') and not xbox_multi:
                    raise Fail('selection_changed')
                if (xbox_multi or path in ('/api/patch', '/api/restore')) and body.get('selectionId') != STATE['selectionId']:
                    raise Fail('selection_changed')
                if path == '/api/restore':
                    with LOCK:
                        if JOB['status'] == 'running':
                            raise Fail('busy')
                        sl = slot_by_file(body.get('slot')) if STATE.get('xboxCloudSession') else STATE['slots'][0]
                        if sl is None:
                            raise Fail('bad_slot')
                        (Path(STATE['session']) / 'edited' / sl['inner']).unlink(missing_ok=True)
                        sl.update(modified=False, applied=None, changes=[])
                        enc_refresh()
                    xbox_sync()                 # an Xbox cloud save: the download gets back the save it opened with
                    return self._send(200, public_state())
            elif path in ('/api/patch', '/api/restore') and body.get('selectionId') and body['selectionId'] != STATE.get('selectionId'):
                raise Fail('selection_changed')         # a page that shows another download (a save's file names repeat)
            if path == '/api/discover':
                cons = discover()
                return self._send(200, {'consoles': cons})
            if path == '/api/console':
                c = probe_host(body['host'])
                if not c:
                    raise Fail('console_not_found')
                _select_console(c)
                return self._send(200, public_state())
            if path == '/api/console/last':            # the PS5 used last (last_console.json), for Send to PS5 (#87)
                try:
                    host = json.loads((DATA / 'last_console.json').read_text('utf-8')).get('host')
                except (OSError, ValueError, AttributeError):
                    host = None
                c = probe_host(host) if isinstance(host, str) and host else None
                if not c:
                    return self._send(200, {'found': False})
                _select_console(c)
                return self._send(200, {'found': True, 'state': public_state()})
            if path == '/api/network':
                ok = G.reachable()
                with LOCK:
                    STATE['network'] = {'ok': ok, 'proxy': bool(G.proxy)}
                return self._send(200, STATE['network'])
            if path == '/api/cancel':
                CANCEL.set(); kill_proc()
                return self._send(200, {'ok': True})
            if path == '/api/send-tool/end':           # portleft-160: {"pid": n}, the port_in_use card's End it and try again
                pid = body.get('pid') if isinstance(body, dict) else None
                if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
                    raise Fail('bad_request')
                with LOCK:
                    if JOB['status'] == 'running':
                        raise Fail('busy')
                left = [p for p in leftover_send_tools() if p.pid == pid]     # only one checked to be ours and left over
                gone = end_leftover_send_tools(left) if left else []
                return self._send(200, {'found': bool(left), 'ended': pid in gone})
            if path == '/api/quit':
                if JOB['status'] == 'running' and JOB['stage'] in ('console_connected', 'transferring', 'waiting_receipts'):
                    raise Fail('busy')
                self._send(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), kill_proc(), cleanup_session_pairings(), awake_off(), gp_install_on_quit(), os._exit(0)), daemon=True).start()
                return
            if path == '/api/pair/settings':           # {"remember": false} keeps pairings for this session only
                set_remember_pairing(body.get('remember'))
                return self._send(200, public_state())
            if path == '/api/queue/settings':          # GitHub #253: {"minutes": 0 | 1-1440 | null}, how long to wait in GarlicSaves' queue
                return self._send(200, set_queue_wait(body))
            if path == '/api/reachout/settings':       # GitHub #333, Windows: {"on": true | false} (off by default)
                return self._send(200, set_reach_out(body))
            if path == '/api/line/settings':           # the Save Garage line: {"on": true | false} (off by default)
                return self._send(200, set_line(body))
            if path == '/api/line/skip':               # "Don't wait": leave the line, something else does the job
                LINE.skip.set()
                return self._send(200, {'ok': True})
            if path == '/api/backup/settings':         # {"on": false} keeps Save Garage's backup service from stepping in
                on = body.get('on')
                if not isinstance(on, bool):
                    raise ValueError('on must be true or false')
                if on:
                    save_config(remove=(BACKUP_SETTING,))      # on is the default: nothing to keep
                else:
                    save_config(**{BACKUP_SETTING: False})
                return self._send(200, backup_state())
            if path == '/api/worker/settings':         # the user's own jailbroken PS5 (GarlicTransfer helper), 1.56.0
                return self._send(200, set_worker(body))
            if path == '/api/worker/test':             # Test connection: its two ports, nothing asked of either
                return self._send(200, worker_test(body))
            if path == '/api/pool/settings':           # {"keys": bool, "crypt": bool}: the two pool consents, off by default
                keys, crypt = body.get('keys'), body.get('crypt')
                for v in (keys, crypt):
                    if v is not None and not isinstance(v, bool):
                        raise ValueError('keys and crypt must be true or false')
                cur = dict(_pool_cfg())
                if keys is not None:
                    cur['keys'] = keys
                if crypt is not None:
                    cur['crypt'] = crypt
                cur = {k: v for k, v in cur.items() if v is True}   # off is the default: keep only what is on
                if cur:
                    save_config(**{POOL_SETTING: cur})
                else:
                    save_config(remove=(POOL_SETTING,))
                return self._send(200, pool_state())
            if path == '/api/update/check':            # check GitHub for a new version now
                UPDATER.check_now()
                return self._send(200, update_state())
            if path == '/api/update/settings':         # {"auto": false} turns automatic updates off; {"skip": "x.y.z" | null}
                auto, skip = body.get('auto'), body.get('skip')
                if 'auto' not in body and 'skip' not in body:
                    raise ValueError('auto or skip must be given')
                if 'auto' in body and not isinstance(auto, bool):
                    raise ValueError('auto must be true or false')
                if 'skip' in body and skip is not None and not updater.parse_version(skip):
                    raise ValueError('skip must be a version or null')
                if 'auto' in body:
                    save_config(autoUpdate=auto)
                    UPDATER.set_auto(auto)
                if 'skip' in body:
                    if skip:
                        save_config(skipVersion=skip)
                    else:
                        save_config(remove=('skipVersion',))
                    UPDATER.set_skip(skip)
                return self._send(200, update_state())
            if path == '/api/update/install':          # the update prompt's Update and restart: get the latest version ready
                why = UPDATER.install_now()
                if why:
                    raise Fail(why)
                return self._send(200, update_state())
            if path == '/api/update/restart':          # start again, so the staged update installs
                with LOCK:
                    if JOB['status'] == 'running' or RESTART.is_set():
                        raise Fail('busy')
                    if not UPDATER.ready() or not SRV['s']:
                        raise Fail('no_update')
                    RESTART.set()
                self._send(200, {'ok': True})
                threading.Thread(target=lambda: (time.sleep(0.3), SRV['s'].shutdown()), daemon=True).start()
                return
            if path == '/api/signin':                  # sign in to GarlicSaves (or go on with the sign-in under way)
                signin_start()
                return self._send(200, garlic_state())
            if path == '/api/signin/cancel':
                signin_cancel()
                return self._send(200, garlic_state())
            if path == '/api/signout':                 # forget the GarlicSaves sign-in on this computer (this computer only)
                sign_out()
                return self._send(200, garlic_state())
            if path == '/api/retry-decrypt' and isinstance(body, dict) and 'backup' in body:
                # retrydec-161 (GitHub #411): a download Open a save on this computer lists, decrypted there with no PS5
                # chosen (job_retry_decrypt); the same sign-in as the Download step's Retry decrypting
                if not G.key and not own_alone():
                    raise Fail('not_signed_in')
                backup, name = body.get('backup'), body.get('name')
                kept_decrypt_target(backup, name)       # what can't be decrypted is refused here, not as a failed job
                return self._send(200, {'job': start_job('redecrypt', lambda: job_retry_decrypt(backup, name),
                                                         target={'backup': backup, 'save': name})})
            if not STATE.get('localEdit') and not STATE['console']:
                raise Fail('no_console')
            if path == '/api/pair/forget':
                forget_pairing()
                return self._send(200, public_state())
            if not STATE.get('localEdit') and path in NEEDS_SIGNIN and not G.key and not own_alone():
                raise Fail('not_signed_in')
            if path == '/api/pair':
                return self._send(200, {'job': start_job('pair', job_pair)})
            if path == '/api/download':
                return self._send(200, {'job': start_job('download', lambda: job_download(body.get('reuse') is True))})
            if path == '/api/retry-decrypt':
                return self._send(200, {'job': start_job('download', job_retry_decrypt)})
            if path == '/api/choose-account':
                choose_account(body.get('owner'), body.get('title'))
                return self._send(200, {'ok': True})
            if not STATE['session']:
                raise Fail('no_session')
            if path == '/api/decrypt-slot':            # a save of the download not decrypted yet, opened on the page (1.56.0)
                if body.get('selectionId') != STATE.get('selectionId'):
                    raise Fail('selection_changed')
                name = body.get('file')
                if not isinstance(name, str) or not any_slot(name):
                    raise Fail('bad_slot')
                request_decrypt(name, retry=body.get('retry') is True)
                return self._send(200, public_state())
            if path == '/api/stunt-edits':             # stat edits that mark whole stunt types (or single stunts) done
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('no_slot')
                ids = [i for i in (body.get('groups') or []) if i in {g[0] for g in savedit.STUNT_GROUPS}]
                # options (pull request #101): only the known keys with a boolean value; anything else is dropped
                opts = body.get('options') if isinstance(body.get('options'), dict) else {}
                opts = {k: v for k, v in opts.items() if k in savedit.STUNT_OPTIONS and isinstance(v, bool)}
                # stunts (1.58.0, GitHub #308): single stunts by key, as savedit.stunts lists them; a key that isn't a
                # stunt is bad_request (savedit.stunt_keys)
                picks = body.get('stunts') or None
                try:
                    savedit.stunt_keys(picks)
                except savedit.SaveError:
                    raise Fail('bad_request')
                return self._send(200, {'edits': savedit.stunt_edits(savedit.section(slot_bytes(slot), money.SEC_STAT), ids, opts, picks)})
            if path == '/api/preview':                 # the 100% checklist after the edits picked so far (nothing is written)
                slot = slot_by_file(body.get('file') or '')
                if not slot:
                    raise Fail('no_slot')
                return self._send(200, completion_preview(slot, body))
            if path == '/api/garage/remove-preview':   # REMOVING A GARAGE (garage.py, #313): what removing would change, nothing written
                import garage
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                pids = body.get('properties')
                if not isinstance(pids, list) or not 1 <= len(pids) <= len(garage.PROPERTIES) or \
                        not all(isinstance(x, str) and len(x) <= 10 for x in pids):
                    raise Fail('bad_request')
                return self._send(200, garage.unown_preview(slot_bytes(slot), pids))
            if path in ('/api/garage/buildpresets', '/api/garage/buildpreset-preview'):   # BUILD PRESETS (buildpreset.py, 1.60.0)
                return self._send(200, build_presets_post(path, body))
            if path in ('/api/garage/share', '/api/garage/import'):   # vehicle share codes and files (vehicleshare.py): nothing written
                import vehicleshare
                import featurelib as _fl
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                b = slot_bytes(slot)
                try:
                    if path == '/api/garage/share':        # parked cars of this save -> their codes (and a file for several)
                        keys = body.get('keys') if 'keys' in body else [body.get('key')]
                        if not isinstance(keys, list) or not 1 <= len(keys) <= vehicleshare.MAX_CARS:
                            raise _fl.FeatureError('bad_request')
                        # truckcode-160 (SHARE WHAT THE PAGE SHOWS): each car as the page's Garage edit leaves it
                        edits = body.get('garage')
                        if edits is not None and not isinstance(edits, dict):
                            raise _fl.FeatureError('bad_request')
                        got = vehicleshare.share(b, keys, edits or None)
                        cars = got['cars']
                        out = {'cars': cars, 'edits': got['edits'], 'experimental': True, 'tested': vehicleshare.TESTED,
                               'file': vehicleshare.build_file([dict(c['car'], label=c['label']) for c in cars]),
                               'fileExt': vehicleshare.FILE_EXT}
                        return self._send(200, out)
                    # a code, a file or one car -> each car held against this save; with "target" ({"spot"} or
                    # {"replace"}) and one car, a trial of the whole Garage edit (garage.apply, nothing kept)
                    if isinstance(body.get('car'), dict):
                        cars = [body['car']]
                    else:
                        # "file" names the save here, as everywhere: a vehicle file's text comes as "text"
                        cars = vehicleshare.read({'code': body['code']} if 'code' in body else {'file': body['text']} if 'text' in body else {})
                    target = body.get('target')
                    if target is not None and (not isinstance(target, dict) or len(cars) != 1):
                        raise _fl.FeatureError('bad_request')
                    return self._send(200, {'cars': [vehicleshare.preview(b, c, target, body.get('plate'), body.get('name'))
                                                     for c in cars], 'experimental': True, 'tested': vehicleshare.TESTED})
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
            if path == '/api/charlooks/check':          # 1.61.0 (lookback): can the kept own look go back? Nothing written
                import charlooks
                import featurelib as _fl
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                try:
                    return self._send(200, charlooks.restore_check(slot_bytes(slot), body.get('who'), body.get('restore')))
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e)})
            if path in ('/api/outfit-editor/check', '/api/outfit-editor/import'):   # nothing written
                import outfiteditor
                import featurelib as _fl
                if path == '/api/outfit-editor/import':
                    if 'code' in body or 'file' in body:      # a share code or an outfit file (outfitshare.py): read, nothing checked against a save yet
                        import outfitshare
                        try:
                            return self._send(200, outfitshare.read(body))
                        except _fl.FeatureError as e:
                            return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None)})
                    try:
                        who, sk, target = outfiteditor.from_export(body.get('data'))
                    except _fl.FeatureError as e:
                        return self._send(200, {'refused': str(e)})
                    return self._send(200, {'character': who, 'slot': sk, 'target': target})
                slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
                if not slot:
                    raise Fail('bad_slot')
                b = slot_bytes(slot)
                try:
                    pieces = outfiteditor.check_pieces(b, body.get('edit'))
                except _fl.FeatureError:
                    pieces = None
                try:
                    problems = outfiteditor.check(b, body.get('edit'))
                    _, plog = outfiteditor.apply(b, {w: {**v, 'acknowledgeUnverified': True} for w, v in (body.get('edit') or {}).items()})
                    return self._send(200, {'problems': problems, 'preview': plog, 'pieces': pieces})
                except _fl.FeatureError as e:
                    return self._send(200, {'refused': str(e), 'detail': getattr(e, 'detail', None), 'field': getattr(e, 'field', None),
                                            'pieces': pieces})
            if path == '/api/patch':                   # every edit for one save in one request
                slot = body['slot']
                if not isinstance(slot, str) or not slot_by_file(slot):
                    raise Fail('bad_slot')        # said before a job starts, as /api/patch-many does
                edits = patch_edits(body)
                return self._send(200, {'job': start_job('patch', lambda: job_patch(slot, edits), slots=[slot])})
            if path == '/api/cloud-fix':               # re-pack the saves the cloud check flags: {"files": [...], "selectionId"}
                files = body.get('files') if isinstance(body, dict) else None
                if not isinstance(files, list) or not files or len(files) > 32 or not all(isinstance(f, str) for f in files) \
                        or len(set(files)) != len(files):
                    raise Fail('bad_request')
                if body.get('selectionId') != STATE.get('selectionId'):
                    raise Fail('selection_changed')
                rows = {r['file']: r for r in cloud_check()['slots']}
                if any(f not in rows or not rows[f]['fixable'] for f in files):
                    raise Fail('cloud_not_fixable')
                sel = body['selectionId']
                return self._send(200, {'job': start_job('repack', lambda: job_repack(files, sel))})
            if path == '/api/patch-many':              # several saves in one job (issue #27): {"items": [{"slot": ..., edits}, ...]}
                items = body.get('items') if isinstance(body, dict) else None
                if not isinstance(items, list) or not items or len(items) > 32 or not all(isinstance(i, dict) and i.get('slot') for i in items):
                    raise Fail('bad_request')
                if any(not slot_by_file(i['slot']) for i in items) or len({i['slot'] for i in items}) != len(items):
                    raise Fail('bad_slot')
                todo = [(i['slot'], patch_edits(i)) for i in items]
                return self._send(200, {'job': start_job('patch', lambda: job_patch_many(todo), slots=[f for f, _ in todo])})
            if path == '/api/copy-edits':              # one save's edits matched to other saves (issue #27), nothing written
                src = slot_by_file(body.get('from') or '') if STATE['session'] else None
                to = body.get('to')
                if not src or not isinstance(to, list) or not to or not all(isinstance(t, str) for t in to):
                    raise Fail('bad_request')
                if any(not slot_by_file(t) or t == src['file'] for t in to):
                    raise Fail('bad_slot')
                import copyedits
                edits = patch_edits(body.get('edits') or {})
                sb = slot_bytes(src)
                results = {}
                for t in to:
                    try:
                        out, skipped = copyedits.translate(sb, slot_bytes(slot_by_file(t)), edits,
                                                           limit=savedit.AUTOSAVE_MAX if t == savedit.AUTOSAVE_FILE else None)
                        results[t] = {'edits': out, 'count': copyedits.count(out), 'skipped': skipped}
                    except money.SaveError as e:
                        results[t] = {'error': str(e) or 'copy_failed'}
                return self._send(200, {'results': results})
            if path == '/api/restore':                 # every save's original, or with {"slot": ...} that save's only
                slot_file = body.get('slot')
                if slot_file is not None and not (isinstance(slot_file, str) and slot_by_file(slot_file)):
                    raise Fail('bad_slot')
                return self._send(200, {'job': start_job('restore', lambda: job_restore(slot_file), slots=[slot_file] if slot_file else None)})
            if path == '/api/upload/ipv4':             # 1.57.0: {"on": false} forgets this PS5's remembered IPv4 send-back
                on = body.get('on') if isinstance(body, dict) else None
                if not isinstance(on, bool) or not STATE.get('console'):
                    raise Fail('bad_request')
                if on:
                    remember_ipv4(STATE['console'])
                else:
                    forget_ipv4(STATE['console'])
                return self._send(200, public_state())
            if path in ('/api/upload', '/api/send-prep'):
                to = body.get('to') if isinstance(body, dict) else None
                if to is not None:              # another account on this PS5: the copy itself is the change
                    if not isinstance(to, str) or not re.fullmatch(r'[0-9a-fA-F]{8}', to) or \
                            to.lower() not in [u['id'] for u in STATE.get('users') or []]:
                        raise Fail('bad_request')
                    if not STATE['session'] or to.lower() == str((STATE['user'] or {}).get('id', '')).lower():
                        to = None
                if not to and not STATE['readyToUpload']:
                    raise Fail('nothing_to_upload')
                if path == '/api/send-prep':    # 1.57.0 (encfirst-157): ready to send before the delete step
                    if not STATE.get('session') or STATE.get('localEdit'):
                        raise Fail('no_session')
                    return self._send(200, {'job': start_job('send-prep', lambda: job_send_prep(to))})
                ipv4 = isinstance(body, dict) and body.get('ipv4') is True     # IPv4 send-back (issue #48)
                global_ipv6 = isinstance(body, dict) and body.get('globalIpv6') is True  # global IPv6 send-back (issue #56)
                overwrite = isinstance(body, dict) and body.get('overwrite') is True     # experimental overwrite-without-deleting test
                return self._send(200, {'job': start_job('upload', lambda: job_upload(to, ipv4, global_ipv6, overwrite))})
            self._send(404, {'error': 'not_found'})
        except Fail as e:
            self._send_fail(e)
        except (KeyError, ValueError) as e:
            self._send(400, {'error': 'bad_request', 'detail': scrub(repr(e))[:300]})
        except Exception as e:
            coded = os_fail(e)                  # a full drive, the data folder refused (1.57.0)
            if coded is not None:
                self._send_fail(coded)
            else:
                self._send(500, {'error': 'internal', 'detail': self._why(e)})


# ---------------- slow answers (1.57.0) ----------------
# GET /api/state and the page's own files answer in milliseconds. One that takes SLOW_REQUEST seconds prints where it is
# waiting, and the stack of the thread that holds LOCK when another one does, once per request, to the engine's output
# (engine.log in the desktop apps; never the page's job log). The Windows app waited four minutes for an engine that
# never answered, with nothing in its log to say why (Discord, 10 Dec 2026).
SLOW_REQUEST = 10                               # seconds
_SLOW = {}                                      # thread id -> [what, started (monotonic), reported]
_SLOW_GATE = threading.Lock()
_SLOW_WATCH = {'thread': None}


def lock_owner(lock=None):
    """The id of the thread holding an RLock (CPython's repr says owner=<id>; 0 when free), or None."""
    m = re.search(r'\bowner=(\d+)', repr(LOCK if lock is None else lock))
    return (int(m.group(1)) or None) if m else None


def _thread_name(tid):
    t = next((t for t in threading.enumerate() if t.ident == tid), None)
    return '%s (%d)' % (t.name, tid) if t is not None else 'thread %d' % tid


def _stack(frame, depth=14):
    return ['    ' + line for entry in traceback.format_stack(frame)[-depth:] for line in entry.rstrip().splitlines()]


def slow_report(now=None, limit=None):
    """The lines for every watched request that has run `limit` seconds and wasn't reported yet: where it is, and who
    holds LOCK when another thread does. Each request is reported once."""
    now = time.monotonic() if now is None else now
    limit = SLOW_REQUEST if limit is None else limit
    with _SLOW_GATE:
        late = [(tid, e[0], e[1]) for tid, e in _SLOW.items() if not e[2] and now - e[1] >= limit]
        for tid, _, _ in late:
            _SLOW[tid][2] = True
    if not late:
        return []
    frames, owner, out = sys._current_frames(), lock_owner(), []
    for tid, what, started in late:
        out.append('slow answer: %s has taken %d s so far. Where it is:' % (what, now - started))
        if tid in frames:
            out += _stack(frames[tid])
        if owner is not None and owner != tid and owner in frames:
            out.append('  it waits for LOCK, held by %s:' % _thread_name(owner))
            out += _stack(frames[owner])
    return out


def _slow_watch():
    while True:
        time.sleep(2)
        for line in slow_report():
            print(line, flush=True)


class watch_slow:
    """with watch_slow('GET /api/state'): the request's thread is watched until it answers (slow_report)."""

    def __init__(self, what):
        self.what = what

    def __enter__(self):
        with _SLOW_GATE:
            _SLOW[threading.get_ident()] = [self.what, time.monotonic(), False]
            if _SLOW_WATCH['thread'] is None:
                _SLOW_WATCH['thread'] = threading.Thread(target=_slow_watch, name='slow-answers', daemon=True)
                _SLOW_WATCH['thread'].start()
        return self

    def __exit__(self, *exc):
        with _SLOW_GATE:
            _SLOW.pop(threading.get_ident(), None)
        return False


def already_running():
    import urllib.request
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request('http://127.0.0.1:%d/api/state' % PORT, headers={'X-SaveGarage-Token': TOKEN} if TOKEN else {})
        with op.open(req, timeout=2) as r:
            return 'titles' in json.loads(r.read().decode('utf-8'))
    except Exception:
        return False


def stale_copy_closed(wait=15.0):
    """Garage Pro: when the copy answering on PORT is a Garage Pro of another version, or one whose page is gone (its
    folder was replaced or deleted while it kept running in the background), ask it to quit and wait for the port to
    free. True when it has gone, so this one starts in its place; False leaves things as before (already_running: open
    its page). A Save Garage on the port (no /api/gp/update), or this same version in good shape, is left alone."""
    import urllib.error
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    head = {'X-SaveGarage-Token': TOKEN} if TOKEN else {}
    base = 'http://127.0.0.1:%d' % PORT
    try:
        with op.open(urllib.request.Request(base + '/api/gp/update', headers=head), timeout=3) as r:
            running = json.loads(r.read().decode('utf-8')).get('current')
    except Exception:
        return False
    try:
        with op.open(urllib.request.Request(base + '/', headers=head), timeout=3) as r:
            page_ok = r.status == 200
    except urllib.error.HTTPError as e:
        page_ok = e.code != 404
    except Exception:
        page_ok = True
    if running == gpversion.VERSION and page_ok:
        return False
    print('Garage Pro: closing the copy already running (%s%s)' % (running, '' if page_ok else ', its files are gone'), flush=True)
    try:
        op.open(urllib.request.Request(base + '/api/quit', data=b'{}', method='POST',
                                       headers=dict(head, **{'Content-Type': 'application/json'})), timeout=3).close()
    except Exception:
        pass
    end = time.time() + wait
    while time.time() < end:
        if not already_running():
            time.sleep(0.5)                     # the socket closes just after the last answer
            return True
        time.sleep(0.3)
    return False


def lifeline_watch():
    """Exit when the desktop app that started this service has gone. With SAVEGARAGE_LIFELINE=stdin the app gives the
    service the read end of a pipe as its standard input and keeps the other end, which closes however the app ends, a
    crash or a force-quit included (the macOS app; the Windows app puts the service in a job object instead). The app
    never writes to it. An update's first start inherits the same standard input, so it ends with the app too."""
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass
    kill_proc()
    cleanup_session_pairings()
    awake_off()
    os._exit(0)


def idle_watch():
    """Exit when the page has been closed for 10 minutes and no job is running, so nothing lingers in the background."""
    while True:
        time.sleep(30)
        if JOB['status'] != 'running' and time.time() - LAST_SEEN['t'] > 600:
            kill_proc(); cleanup_session_pairings(); awake_off(); os._exit(0)


def open_browser(url):
    """Open the page in the default browser. On Linux the packaged app (PyInstaller) runs with LD_LIBRARY_PATH pointing
    at its own bundled libraries, and the desktop's opener (xdg-open, kde-open) inherited it and loaded the bundled
    libssl instead of the system's, so the browser never opened (Discord, gumpton, Steam Deck, 1.51.0: "kde-open:
    .../SaveGarage/_internal/libssl.so.3: version `OPENSSL_3.2.0' not found"). The opener gets the library path the
    app was started with (PyInstaller keeps it in LD_LIBRARY_PATH_ORIG), or none."""
    import webbrowser
    owner = privports.sudo_owner() if MAC else None
    if owner:                                   # started with sudo (#374): the page opens in the user's browser, not root's
        try:
            if subprocess.run(['/usr/bin/sudo', '-n', '-u', '#%d' % owner[0], '/usr/bin/open', url], timeout=20,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    if not (sys.platform.startswith('linux') and getattr(sys, 'frozen', False)):
        return webbrowser.open(url)
    with BROWSER_ENV:
        before = os.environ.get('LD_LIBRARY_PATH')
        orig = os.environ.get('LD_LIBRARY_PATH_ORIG')
        if orig:
            os.environ['LD_LIBRARY_PATH'] = orig
        else:
            os.environ.pop('LD_LIBRARY_PATH', None)
        try:
            return webbrowser.open(url)
        finally:
            if before is None:
                os.environ.pop('LD_LIBRARY_PATH', None)
            else:
                os.environ['LD_LIBRARY_PATH'] = before


BROWSER_ENV = threading.Lock()


def say_log(msg):
    """One line in the app's log (its console output)."""
    try:
        print('Garage Pro: ' + scrub(msg), flush=True)
    except Exception:
        pass


# ---------------- Garage Pro's own updates (engine/gpupdate.py): the packaged Mac app only
import gpupdate
import gpversion
GP_UPDATER = gpupdate.Updater(DATA)


def gp_install_on_quit():
    """Quitting installs a downloaded update (when updates are automatic), so the next start is the new version."""
    try:
        if GP_UPDATER.auto:
            GP_UPDATER.install(relaunch=False)
    except Exception:
        pass


def gp_update_post(body):
    """POST /api/gp/update {"action": "check" | "download" | "restart" | "auto", "on": bool}: (status, body)."""
    act = body.get('action') if isinstance(body, dict) else None
    if act == 'check':
        return 200, GP_UPDATER.check()
    if act == 'download':
        return 200, GP_UPDATER.check(download=True)
    if act == 'auto':
        GP_UPDATER.set_auto(body.get('on') is True)
        return 200, GP_UPDATER.public()
    if act == 'restart':
        if JOB['status'] == 'running':
            return 409, {'error': 'busy'}
        if not GP_UPDATER.install(relaunch=True):
            return 409, {'error': 'not_ready'}
        threading.Thread(target=lambda: (time.sleep(0.4), kill_proc(), cleanup_session_pairings(), awake_off(), os._exit(0)),
                         daemon=True).start()
        return 200, dict(GP_UPDATER.public(), restarting=True)
    return 400, {'error': 'bad_request'}


def main():
    url = 'http://%s:%d' % (BIND if BIND not in ('', '0.0.0.0') else '127.0.0.1', PORT)
    open_ui = (DESKTOP or '--open' in sys.argv) and not os.environ.get('SAVEGARAGE_NO_BROWSER')
    if already_running() and not stale_copy_closed():   # already running: just open the page again (Garage Pro: unless
                                                        # it is another version or its files are gone)
        if open_ui:
            open_browser(url)
        return
    DATA.mkdir(parents=True, exist_ok=True)
    if privports.sudo_owner():                  # started with sudo (#374): what it makes stays the user's
        import signal
        give_back_data()
        atexit.register(give_back_data)
        threading.Thread(target=give_back_watch, daemon=True).start()
        for name in ('SIGHUP', 'SIGTERM'):      # a closed Terminal window: exit through atexit, not around it
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: sys.exit(0))
    private_data_folder()                       # saves, backups and pairings: this user's only (secapp-160)
    load_signin()                               # and a config.json holding a sign-in that others could read is made private
    settle_all_swaps()                          # saves whose edits were being saved when Save Garage was closed (1.57.0)
    keep_limits()                               # GarlicSaves' rate limit and pauses from before a restart (1.56.0)
    srv = ThreadingHTTPServer((BIND, PORT), H)
    SRV['s'] = srv
    try:
        import faulthandler                     # main.py's start-up stack dump: the address is open, it isn't needed
        faulthandler.cancel_dump_traceback_later()
    except Exception:
        pass
    print('Garage Pro running: ' + url, flush=True)
    if getattr(sys, 'frozen', False):
        GP_UPDATER.start()                      # Garage Pro's own updates: the packaged Mac app checks in the background
    pagecheck.problems(UI, fresh=True, say=say_log)     # the page's own files missing: said in the log at once
    if DEV_KEY:
        print('Using the worker key in %s (development and tests only).' % garlic.DEV_KEY_ENV, flush=True)
    if os.environ.get('SAVEGARAGE_LIFELINE') == 'stdin':   # a desktop app owns this service: it ends with the app
        threading.Thread(target=lifeline_watch, daemon=True).start()
    elif DESKTOP and (MAC or os.name == 'nt'):     # desktop builds: quit when the page has been gone a while
        threading.Thread(target=idle_watch, daemon=True).start()
    if open_ui:
        open_browser(url)
    UPDATER.start()
    AWAKE.enable()                              # awake-161: from now on a job keeps the computer from sleeping
    ACCOUNT_INFO['live'] = True
    account_check()                             # the signed-in account's name and Priority (1.59.0), in the background
    srv.serve_forever()
    if RESTART.is_set():                           # Restart now: free the port, then start again (installs the update)
        srv.server_close()
        kill_proc()
        cleanup_session_pairings()
        awake_off()
        print('Garage Pro is restarting to install %s' % (UPDATER.public().get('latest') or 'the update'), flush=True)
        updater.restart_process(chosen=UPDATER.chosen)


if __name__ == '__main__':
    main()
