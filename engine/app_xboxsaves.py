# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Xbox-format saves: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_xboxsaves')), so its names are app.<name> and it uses app's globals.

# ---------------- Xbox-format saves: EXPERIMENTAL, not tested on an Xbox yet (docs/API.md, "Xbox saves") ----------------
# engine/xboxsave.py reads and writes the game's own save container. The /api/xbox/ endpoints answer this computer only,
# send nothing anywhere (the one download, the key file, happens only when the user asks for it), and keep their files
# in the data folder's xbox/ folder. Save Garage has no key values of its own: the user gives them (xbox_install_keys).
import xboxsave

XBOX_KEEP = 20                                  # imports kept in the data folder; the oldest go first
XBOX_ID_RE = re.compile(r'[0-9a-f]{24}')
XBOX_NOTE = '''GTA VI story save in the Xbox Series format, made by Save Garage {version}.

EXPERIMENTAL: NOT TESTED ON AN XBOX. Keep a copy of anything you replace with it.

{slot}/Save Game Data      the save: the game's ASAV container, version 2 (Xbox), "{title}"
{slot}/Save Game Header    the 296-byte header the game keeps next to it

On an Xbox the game keeps these two blobs in a connected-storage container named {slot}. There is no known way to copy
a save to or from a retail Xbox Series console, so this is for tools that can, now or later.
'''


def xbox_dir():
    return DATA / 'xbox'


def xbox_keys():
    """The key values the user gave (xbox/keys.json in the data folder, mode 600), or None."""
    try:
        return xboxsave.parse_keys((xbox_dir() / 'keys.json').read_bytes())
    except (OSError, xboxsave.XboxSaveError):
        return None


def xbox_imports():
    """The imports kept, newest first."""
    out = []
    for d in (xbox_dir() / 'imports').glob('*'):
        if XBOX_ID_RE.fullmatch(d.name) and (d / 'info.json').is_file():
            try:
                info = json.loads((d / 'info.json').read_text('utf-8'))
            except ValueError:
                continue
            out.append({k: info.get(k) for k in ('id', 'name', 'slot', 'title', 'platform', 'created')})
    return sorted(out, key=lambda i: i.get('created') or 0, reverse=True)


def xbox_status():
    return {'experimental': True, 'tested': False, 'keys': xbox_keys() is not None, 'keysSource': xboxsave.KEYS_SOURCE_URL,
            'keysSourceSha256': xboxsave.KEYS_SOURCE_SHA256, 'maxBytes': xboxsave.MAX_FILE, 'imports': xbox_imports()}


def xbox_install_keys(data):
    """Keep the four values of a key file the user gave, once they match xboxsave.KEYS_FINGERPRINT (nothing in the file
    runs: the values are read as text)."""
    keys = xboxsave.parse_keys(data)
    xbox_dir().mkdir(parents=True, exist_ok=True)
    write_private(xbox_dir() / 'keys.json', xboxsave.keys_json(keys))
    own_keys_changed()


def own_keys_changed():
    """The key file just came: a worker of the user's own that gave the transfer keys only can do the save crypto now
    (an official build), so the services are built again, unless a job or a decrypt runs (then at the next start or the
    next change of the setting)."""
    with LOCK:
        if OWN is None or OWN.keys is not None or JOB['status'] == 'running' or DECRYPTS['workers'] or DECRYPTS['queue']:
            return
        apply_worker_setting()


XBOX_KEYS_TRIES = 3                     # attempts for the key-file download: a transient network failure is tried again
XBOX_KEYS_BACKOFF = 1.5                 # seconds before a retry, times the attempt number (tests set it to 0)


def xbox_fetch_keys():
    """Only when the user asks on the page: download the published file once (HTTPS, at most 256 KiB, through the proxy
    Save Garage uses, with Save Garage's own User-Agent so GitHub does not turn curl away, GitHub #190/#209) and keep
    its values when it is exactly that file. A transient network failure is retried a couple of times; the exact curl
    error is surfaced in the detail so a real block can be diagnosed (Show details). Nothing about the user or the saves
    goes out, and the manual 'Load the file myself' path stays."""
    fetcher = updater.Fetcher(G.proxy, user_agent=garlic.user_agent(VERSION))
    data = None
    for attempt in range(XBOX_KEYS_TRIES):
        try:
            data = fetcher.get(xboxsave.KEYS_SOURCE_URL, xboxsave.MAX_KEY_FILE, 60, accept='text/plain')
            break
        except updater.UpdateError as e:
            if e.code == 'network' and attempt < XBOX_KEYS_TRIES - 1:
                time.sleep(XBOX_KEYS_BACKOFF * (attempt + 1))
                continue
            # Windows couldn't check GitHub's certificate's revocation (garlic.revocation_failure): not tried again,
            # since a blocked revocation server stays blocked; the page says what to do
            raise Fail('tls_revocation_check' if e.code == 'tls_revocation_check' else 'xbox_keys_download', e.detail or e.code)
    if hashlib.sha256(data).hexdigest() != xboxsave.KEYS_SOURCE_SHA256:
        raise Fail('xbox_keys_unknown', 'the downloaded file is not the one expected')
    xbox_install_keys(data)


def xbox_import(data):
    """An Xbox-format save file (the "Save Game Data" blob; a PS5 container or a GarlicSaves chives.dat holding one is read
    the same way) -> its JSAV, kept under xbox/imports/<id> in the data folder with the container it came in, and what
    the page shows (docs/API.md)."""
    info = xboxsave.detect(data)
    fmt = info.get('format')
    if fmt == 'jsav':
        raise Fail('xbox_already_decoded')              # open it as a local file instead
    if fmt not in ('asav', 'slayer'):
        raise Fail(info.get('why') or 'xbox_not_a_save')
    if fmt == 'slayer':
        data = xboxsave.unwrap_slayer(data)
    jsav, h = xboxsave.decode(data, xbox_keys())
    root = xbox_dir() / 'imports'
    iid = secrets.token_hex(12)
    d = root / iid
    d.mkdir(parents=True)
    (d / 'source.asav').write_bytes(data[:h.end])
    (d / 'save.jsav').write_bytes(jsav)
    menu = xboxsave.ps5_menu_fields(h)
    out = dict(xboxsave.describe(h), id=iid, created=int(time.time()), source=fmt, experimental=True, tested=False,
               ps5={'subtitle': menu['SUBTITLE'], 'listParam': menu['SAVEDATA_LIST_PARAM'].hex()})
    (d / 'info.json').write_text(json.dumps(out), 'utf-8')
    kept = sorted((p for p in root.glob('*') if XBOX_ID_RE.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in kept[XBOX_KEEP:]:
        shutil.rmtree(p, ignore_errors=True)
    return out


def xbox_import_dir(iid):
    d = xbox_dir() / 'imports' / str(iid)
    if not isinstance(iid, str) or not XBOX_ID_RE.fullmatch(iid) or not (d / 'info.json').is_file():
        raise Fail('xbox_no_import')
    return d


def xbox_export_import(iid, jsav=None):
    """An import as an Xbox "Save Game Data" blob: as it came when jsav is None or unchanged (a PS5 container converted
    1 to 1), else jsav packed into a new container that keeps the import's header (title, slot, time, percentage)."""
    d = xbox_import_dir(iid)
    src = (d / 'source.asav').read_bytes()
    if jsav is None or jsav == (d / 'save.jsav').read_bytes():
        if xboxsave.parse_header(src).version == xboxsave.XBOX:
            return src
        return xboxsave.convert(src, xbox_keys(), xboxsave.XBOX)
    return xboxsave.encode(jsav, src, xbox_keys(), xboxsave.XBOX)


def xbox_export_slot(slot_file):
    """A slot of the PS5 download as an Xbox "Save Game Data" blob: as the game wrote it (its container from chives.dat,
    converted 1 to 1 and checked against the decrypted copy), or, once Save Garage edited it, the edited JSAV packed
    into a new container that keeps the slot's header."""
    slot = slot_by_file(slot_file) if STATE['session'] else None
    if not slot:
        raise Fail('no_slot')
    chives = Path(slot['dir']) / 'chives.dat'
    ps5 = xboxsave.unwrap_slayer(chives.read_bytes()) if chives.is_file() else None
    if ps5 is None:
        raise Fail('xbox_no_container')                 # GarlicSaves sent no chives.dat with this slot
    edited = Path(STATE['session']) / 'mod' / Path(slot['dir']).name / slot['inner']
    if slot.get('modified') and edited.is_file():
        return xboxsave.encode(edited.read_bytes(), ps5, xbox_keys(), xboxsave.XBOX)
    return xboxsave.convert(ps5, xbox_keys(), xboxsave.XBOX, expect=slot_bytes(slot))


def xbox_zip(data):
    """The two blobs of an Xbox slot's container and a note, as a zip: (bytes, file name)."""
    import io
    h = xboxsave.parse_header(data)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr('%s/%s' % (h.slot, xboxsave.BLOB_DATA), data)
        z.writestr('%s/%s' % (h.slot, xboxsave.BLOB_HEADER), xboxsave.save_game_header(data))
        z.writestr('README.txt', XBOX_NOTE.format(version=VERSION, slot=h.slot, title=h.title))
    return buf.getvalue(), '%s-xbox.zip' % h.slot
