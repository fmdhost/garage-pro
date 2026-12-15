# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Saves from other platforms and VODKA

Moved out of engine/app.py unchanged in Garage Pro (phase 2), except that every name it uses from app is read as
A.<name>, A being the app module itself: app's settings and state (DATA, CFG, G, ...), and test patches of them, stay
the ones this code sees. app.py imports every name here back (app.PLATFORM_KEEP), so callers and tests use them as before.
"""
import sys

A = sys.modules['app']                      # app.py imports this module part-way through; see the note above


# ---------------- Saves from other platforms: Xbox Series, VIctory and Whiplash. EXPERIMENTAL, not tested there yet ----
# (docs/API.md, "Saves from other platforms"). engine/platforms.py finds the save in what the player has (a file, a slot
# folder, a profile zip, a backup) and writes an edited save back the way each platform takes it. The /api/platform/
# endpoints answer this computer only, as /api/xbox/ does; uploads and exports stay in the data folder's platform/
# folder, the newest PLATFORM_KEEP of each. Nothing is written to a game's own folders, and nothing goes anywhere.
import platforms

PLATFORM_KEEP = 12
PLATFORM_TARGETS = ('xbox', 'victory', 'whiplash', 'pcport', 'ps5-file', 'ps5-container')
# 'pcport' is the neutral PC port of the Xbox build (platforms.PCPORT): it keeps the VIctory-layout title folder, so a
# save goes back as that folder with one slot changed (whiplash_backup, the universal form), or as one slot's folder.
PLATFORM_MODES = {'xbox': ('blobs',), 'victory': ('profile', 'alone', 'folder'), 'whiplash': ('backup', 'folder'),
                  'pcport': ('backup', 'folder'), 'ps5-file': ('file',), 'ps5-container': ('container',)}
PLATFORM_NAMES = {'ps5': 'PS5', 'xbox': 'Xbox Series', 'victory': 'VIctory', 'whiplash': 'Whiplash', 'pcport': 'PC port',
                  'vodka': 'VODKA'}
PLATFORM_README = {
    'victory': '''GTA VI story save for VIctory, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY YET. Keep the zip VIctory makes of your saves before an import.

1. Put this zip in the Saves folder beside game_scarlett_master.exe (where F1 > EXPORT SAVE puts its zips).
2. In the game, press F1 > IMPORT SAVE and pick this zip.
3. Close the game and start it again. VIctory puts the import in place at the start, after zipping your old saves into
   the Saves folder ("backup before import ..."). No new "backup before import" zip there means the import didn't run,
   and the game is still on your old saves: import again and restart.
4. Open Load Game and load this save ({what}) before you play. The game rewrites its Autosave as you play, and
   loading another save brings back that save's look. Once it is loaded, save to a manual slot.

Save Garage dates an edited save with the time you made it, so it is the newest save the game lists.

{keeps}
''',
    'victory-folder': '''GTA VI story save, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON VICTORY OR WHIPLASH YET. Keep a copy of your saves folder first.

The zip holds one slot's folder, {folder}, with a newer version (v{n}) than the
one you have. With the game closed, copy the 7952987A folder in this zip into the game's data folder (the one that holds
7952987A), and let it merge with the folders there or replace that slot's folder. The game reads the newest version.
''',
    'whiplash': '''GTA VI story save for Whiplash, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON WHIPLASH YET.

This is your backup of the game's 7952987A folder with that one save changed: {keeps}
1. Close the game.
2. In the game's data folder, rename the 7952987A folder (to 7952987A-before, for example), so you keep it.
3. Put the 7952987A folder from this zip in its place.
4. Start the game and load the save. To go back, delete the new folder and give the old one its name again.

A build with VIctory's F1 > IMPORT SAVE can import this zip instead: put it in the Saves folder beside the game.
''',
    'xbox': '''GTA VI story save in the Xbox Series format, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON AN XBOX.

{slot}/Save Game Data      the save: the game's ASAV container, version 2 (Xbox)
{slot}/Save Game Header    the 296-byte header the game keeps next to it

On an Xbox the game keeps these two blobs in a connected-storage container named {slot}. There is no known way yet to
copy a save to or from a retail Xbox Series console, so this is for tools that can, now or later.
''',
    'pcport': '''GTA VI story save for a PC port of the Xbox build, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON A REAL PORT YET. Keep a copy of your 7952987A folder before you replace it.

This is your 7952987A folder with that one save changed: {keeps}
1. Close the game.
2. In the game's data folder (the one that holds 7952987A), rename the 7952987A folder (to 7952987A-before, for
   example), so you keep it.
3. Put the 7952987A folder from this zip in its place.
4. Start the game and load the save. To go back, delete the new folder and give the old one its name again.

Save Garage dates an edited save with the time you made it, so it is the newest save the game lists.
''',
    'pcport-folder': '''GTA VI story save for a PC port of the Xbox build, made by Save Garage {version}: {what}.

EXPERIMENTAL: NOT TESTED ON A REAL PORT YET. Keep a copy of your saves folder first.

The zip holds one slot's folder, {folder}, with a newer version (v{n}) than the
one you have. With the game closed, copy the 7952987A folder in this zip into the game's data folder (the one that holds
7952987A), and let it merge with the folders there or replace that slot's folder. The game reads the newest version.
'''}


def platform_dir():
    return A.DATA / 'platform'


def platform_prune(root, keep=PLATFORM_KEEP):
    kept = sorted((p for p in root.glob('*') if A.XBOX_ID_RE.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in kept[keep:]:
        A.shutil.rmtree(p, ignore_errors=True)


def platform_status():
    return dict(A.xbox_status(), maxUpload=platforms.MAX_UPLOAD, platforms=list(platforms.PLATFORMS), targets=list(PLATFORM_TARGETS))


def platform_store(name, data):
    """Keep an upload (a file or a zip) and say what it is (platforms.inspect: no key needed)."""
    name = str(name or '')[-200:]
    info = platforms.inspect(name, data)
    root = platform_dir() / 'uploads'
    uid = A.secrets.token_hex(12)
    d = root / uid
    d.mkdir(parents=True)
    (d / 'upload.bin').write_bytes(data)
    public = dict(info, id=uid, fileName=name.replace('\\', '/').rsplit('/', 1)[-1], created=int(A.time.time()))
    (d / 'info.json').write_text(A.json.dumps(public), 'utf-8')
    platform_prune(root)
    return public


def platform_upload(uid):
    d = platform_dir() / 'uploads' / str(uid)
    if not isinstance(uid, str) or not A.XBOX_ID_RE.fullmatch(uid) or not (d / 'info.json').is_file():
        raise A.Fail('platform_no_upload')
    info = A.json.loads((d / 'info.json').read_text('utf-8'))
    return (d / 'upload.bin').read_bytes(), info


def platform_public(got, info, base=None):
    """What state.platform shows of a save opened from another platform (docs/API.md)."""
    out = {'source': got['platform'], 'platforms': got['platforms'], 'kind': got['kind'], 'slot': got['slot'],
           'name': got['name'], 'title': got.get('title'), 'container': got.get('container') is not None,
           'fileName': info.get('fileName'), 'experimental': True, 'tested': False, 'base': None}
    if base is not None:
        out['base'] = {'kind': info.get('kind'), 'profile': info.get('profile'),
                       'saves': [{k: s.get(k) for k in ('slot', 'name', 'title', 'percent', 'supported')} for s in info.get('saves', [])]}
    return out


def platform_keep(dest, filename, jsav, platform):
    """Keep what a save opened with platform info needs to go back: its container and profile, in dest/platform/."""
    d = dest / 'platform'
    d.mkdir()
    if platform.get('container'):
        (d / 'container.asav').write_bytes(platform['container'])
    if platform.get('base'):
        (d / 'base.zip').write_bytes(platform['base'])
    # the save the container holds: the one opened now, or, for a save edited earlier and opened again, the one it was
    # opened from first (an export of the edited save must never fall back on the container's 1-to-1 copy)
    sha = platform['containerSha256'] if 'containerSha256' in platform else \
        A.hashlib.sha256(jsav).hexdigest() if platform.get('container') else None
    info = dict(platform['info'], jsavSha256=sha)
    (d / 'info.json').write_text(A.json.dumps(info), 'utf-8')
    return {k: v for k, v in info.items() if k != 'jsavSha256'}


def platform_reload(folder):
    """The platform info of a save edited on this computer, to open it again with it (local-reopen)."""
    d = folder / 'platform'
    try:
        info = A.json.loads((d / 'info.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict):
        return None
    container = (d / 'container.asav').read_bytes() if (d / 'container.asav').is_file() else None
    base = (d / 'base.zip').read_bytes() if (d / 'base.zip').is_file() else None
    sha = info.pop('jsavSha256', None)
    return {'info': info, 'container': container, 'base': base, 'containerSha256': sha}


def platform_from_backup(folder, name, data, subtitle):
    """A PS5 save opened on its own from a download on this computer keeps the game's own container (chives.dat),
    so it can go to another platform 1 to 1."""
    try:
        container = A.xboxsave.unwrap_slayer((folder / 'chives.dat').read_bytes())
        if container is None:
            return None
        h = A.xboxsave.parse_header(container)
    except (OSError, A.xboxsave.XboxSaveError):
        return None
    got = {'platform': 'ps5', 'platforms': ['ps5'], 'kind': 'download', 'slot': h.slot, 'name': name, 'title': subtitle,
           'container': container}
    return {'info': platform_public(got, {'fileName': name}), 'container': container, 'base': None}


def platform_open(uid, save_id, source=None):
    """Open one save of an upload in the editor, as a local file with its platform. source: where the player says it
    comes from, one of the upload's platforms (the file alone can't tell an Xbox, VIctory or Whiplash save apart: a
    title-folder backup may be VIctory's as well as Whiplash's); else the one inspect gives."""
    if A.JOB['status'] == 'running' or A.STATE.get('localEdit'):
        raise A.Fail('busy')                          # a file open on its own is closed first, as for every local file
    data, info = platform_upload(uid)
    got = platforms.extract(info.get('fileName') or '', data, save_id, A.xbox_keys())
    if source is not None:
        if source not in got['platforms']:
            raise A.Fail('bad_request')
        got['platform'] = source
    base = data if got.get('profile') is not None else None
    public = platform_public(got, info, base)
    A.open_decrypted(got['name'], got['jsav'], got.get('title') or '', {'info': public, 'container': got.get('container'), 'base': base})


def platform_source(body):
    """The save an export starts from: the file open on its own, or a save of the PS5 download (body['file'])."""
    if A.STATE.get('localEdit'):
        if body.get('selectionId') != A.STATE.get('selectionId'):
            raise A.Fail('selection_changed')
        sl = A.STATE['slots'][0]
        sess = A.Path(A.STATE['session'])
        kept = platform_reload(sess) or {}
        info = kept.get('info') or {}
        jsav = A.local_result(sl).read_bytes()
        slot = info.get('slot') or (A.xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner'])
        return {'jsav': jsav, 'slot': slot, 'title': info.get('title') or sl.get('subtitle') or '', 'container': kept.get('container'),
                'containerSha256': kept.get('containerSha256'), 'base': kept.get('base'), 'source': info.get('source') or 'ps5',
                'name': sl['inner'], 'vodka': info.get('vodka')}
    if A.JOB['status'] == 'running':
        raise A.Fail('busy')
    sl = A.slot_by_file(body.get('file') or '') if A.STATE['session'] else None
    if not sl:
        raise A.Fail('no_slot')
    original = A.slot_bytes(sl)
    edited = A.Path(A.STATE['session']) / 'mod' / A.Path(sl['dir']).name / sl['inner']
    jsav = edited.read_bytes() if sl.get('modified') and edited.is_file() else original
    container = None
    try:
        container = A.xboxsave.unwrap_slayer((A.Path(sl['dir']) / 'chives.dat').read_bytes())
    except OSError:
        pass
    slot = A.xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner']
    return {'jsav': jsav, 'slot': slot, 'title': sl.get('subtitle') or '', 'container': container,
            'containerSha256': A.hashlib.sha256(original).hexdigest() if container else None, 'base': None, 'source': 'ps5',
            'name': sl['inner']}


def platform_base(body, src):
    """The profile an export writes into: an upload the page names (body['base']), the one the save came from
    ('source', the default), or none ('none')."""
    b = body.get('base', 'source')
    if b == 'none':
        return None, None
    if b == 'source' or b is None:
        data = src.get('base')
        if data is None:
            return None, None
    else:
        data, info = platform_upload(b)
        if info.get('kind') not in ('profile', 'backup'):
            raise A.Fail('platform_not_a_profile')
    z, members = platforms.zip_members(data)
    return platforms.read_profile(z, members), data


def platform_percent(jsav):
    """The 100% checklist figure of a save, for a header made from nothing."""
    try:
        import checklist
        o = checklist.read(jsav, items=False)['overall']
        v = o.get('stored') if o.get('stored') is not None else o.get('computed')
        return float(v) if v is not None else 0.0
    except Exception:
        return 0.0


def platform_export(body):
    """Write the save for a platform (docs/API.md): the file kept in the data folder's platform/exports/, and what the
    page shows about it."""
    target = body.get('target')
    if target not in PLATFORM_TARGETS:
        raise A.Fail('bad_request')
    mode = body.get('mode') or None
    if mode is not None and mode not in PLATFORM_MODES[target]:
        raise A.Fail('bad_request')
    src = platform_source(body)
    dest = body.get('slot') or src['slot']
    if not isinstance(dest, str) or not platforms.STORY_RE.fullmatch(dest):
        raise A.Fail('platform_bad_slot')
    jsav = src['jsav']
    if target == 'ps5-file':
        # ending where its JSON does, with the zero bytes the game writes after it (money.jsav_padding): a save of a
        # PS5 download that an edit made shorter keeps its old length, and /api/recover-slot takes at most 17 zero bytes
        # there
        data, name = A.money.repad(jsav), A.xboxsave.name_for(dest)
        summary = {'how': 'file'}
    else:
        if target == 'ps5-container' and dest == A.xboxsave.AUTOSAVE_SLOT and len(jsav) > A.savedit.AUTOSAVE_MAX:
            raise A.Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), A.savedit.AUTOSAVE_MAX))
        keys = A.xbox_keys()
        if keys is None:
            raise A.Fail('xbox_keys_missing')
        profile, _ = platform_base(body, src) if target in ('victory', 'whiplash', 'pcport') else (None, None)
        if mode is None:
            mode = {'xbox': 'blobs', 'ps5-container': 'container', 'victory': 'profile' if profile is not None else None,
                    'whiplash': 'backup' if profile is not None else 'folder',
                    'pcport': 'backup' if profile is not None else 'folder'}[target]
            if mode is None:
                raise A.Fail('platform_need_profile')
        if mode in ('profile', 'backup') and profile is None:
            raise A.Fail('platform_need_profile')
        container = src.get('container')
        unchanged = container is not None and src.get('containerSha256') == A.hashlib.sha256(jsav).hexdigest()
        template = None
        if container is None and profile is not None:
            found = next((s for s in platforms.profile_saves(profile) if s['slot'] == dest and s['asav']), None)
            template = found['asav'] if found else None
        version = A.xboxsave.PS5 if target == 'ps5-container' else A.xboxsave.XBOX
        asav = platforms.make_asav(jsav, keys, dest, version, container=container, original=jsav if unchanged else None,
                                   template=template, title=src['title'],
                                   percent=platform_percent(jsav) if container is None and template is None else None)
        fresh = target in ('victory', 'whiplash', 'pcport') and not (unchanged and dest == src['slot'])
        if fresh:          # 1.52.0: an edited save dated now, so the game lists it as the newest (platforms.newest)
            asav = platforms.newest(asav, jsav, keys)
        h = A.xboxsave.parse_header(asav)
        what = '%s, "%s"' % (dest, h.title)
        if target == 'xbox':
            data, summary = platforms.xbox_zip(asav, dest, jsav, keys, PLATFORM_README['xbox'].format(version=A.VERSION, what=what, slot=dest))
            name = '%s-xbox.zip' % dest
        elif target == 'ps5-container':
            data, summary = platforms.ps5_container(asav, jsav, keys)
            name = A.xboxsave.name_for(dest)
        elif mode == 'folder':
            folder = platforms.TITLE_ID + '/' + platforms.SAVES + platforms.container_folder(dest)
            readme = PLATFORM_README['pcport-folder' if target == 'pcport' else 'victory-folder'].format(
                version=A.VERSION, what=what, folder=folder, n=platforms.folder_version(profile, dest))
            data, summary = platforms.slot_folder_zip(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s folder.zip' % dest
        elif target == 'pcport':
            readme = PLATFORM_README['pcport'].format(version=A.VERSION, what=what,
                                                      keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s PC port.zip' % dest
        elif target == 'victory':
            keeps = ('It keeps your other saves and your VIctory profile as they were in the zip you gave Save Garage.'
                     if mode == 'profile' else
                     'It holds only this save: VIctory replaces all your saves with it, and makes a new profile.')
            readme = PLATFORM_README['victory'].format(version=A.VERSION, what=what, keeps=keeps)
            data, summary = platforms.victory_import(asav, dest, jsav, keys, profile if mode == 'profile' else None, readme)
            name = 'Save Garage - %s for VIctory.zip' % dest
        else:
            readme = PLATFORM_README['whiplash'].format(version=A.VERSION, what=what,
                                                         keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s for Whiplash.zip' % dest
        summary.update(title=h.title, header='container' if container is not None else 'template' if template is not None else 'made',
                       unchanged=unchanged and dest == src['slot'], time=h.time, dated=fresh)
    root = platform_dir() / 'exports'
    eid = A.secrets.token_hex(12)
    d = root / eid
    d.mkdir(parents=True)
    (d / 'file').write_bytes(data)
    out = {'id': eid, 'name': name, 'size': len(data), 'target': target, 'mode': mode, 'slot': dest, 'from': src['slot'],
           'source': src['source'], 'summary': summary, 'experimental': True, 'tested': False, 'created': int(A.time.time())}
    (d / 'info.json').write_text(A.json.dumps(out), 'utf-8')
    platform_prune(root)
    return out


def platform_download(eid):
    d = platform_dir() / 'exports' / str(eid)
    if not isinstance(eid, str) or not A.XBOX_ID_RE.fullmatch(eid) or not (d / 'info.json').is_file():
        raise A.Fail('platform_no_export')
    info = A.json.loads((d / 'info.json').read_text('utf-8'))
    return (d / 'file').read_bytes(), info



# ---------------- VODKA saves on this computer: EXPERIMENTAL, Windows and Linux (engine/vodka.py; docs/API.md) ----------
# 1.61.0 (vodka-161, the owner, players on Discord asking for modded saves on "vodka/pc"): VODKA runs the Xbox Series
# build on a PC and keeps its saves as plain files in VIctory's XGameSave layout, the Xbox blobs as the game wrote them
# (docs/API.md, "VODKA saves"). Save Garage finds that folder, lists its story saves, opens one in the editor as a
# file on this computer (source 'vodka', with its container, so it can also go to an Xbox or a PS5 through the
# existing export), and writes an edited save (or one from a PS5 or Xbox) back into a slot as a new version, the way
# VODKA commits one, after copying the version it replaces into the data folder's vodka/backups/. It writes only while
# VODKA's game is closed. The /api/vodka/ endpoints answer this computer only, as /api/xbox/ does; the folder the player
# chose is kept in vodka/folder.json. A folder is only ever one VODKA's own places give or the player chose.
import vodka


def vodka_dir():
    return A.DATA / 'vodka'


def vodka_chosen():
    try:
        got = A.json.loads((vodka_dir() / 'folder.json').read_text('utf-8')).get('path')
        return got if isinstance(got, str) and got else None
    except (OSError, ValueError, AttributeError):
        return None


def vodka_roots():
    """The data folders with VODKA's saves: [(root Path, how)], the one the player chose first."""
    out, seen = [], set()
    picked = vodka_chosen()
    for path, how in ([(picked, 'chosen')] if picked else []) + vodka.candidates():
        root = vodka.data_root(path)
        if root is None:
            continue
        key = A.os.path.normcase(str(root))
        if key not in seen:
            seen.add(key)
            out.append((root, how))
    return out


def vodka_root(path):
    """One of vodka_roots() by its path, as the page gives it back; never any other folder."""
    for root, _ in vodka_roots():
        if isinstance(path, str) and A.os.path.normcase(str(root)) == A.os.path.normcase(path):
            return root
    raise A.Fail('vodka_no_folder')


def vodka_status():
    system = vodka.system_name()
    folders = []
    for root, how in vodka_roots():
        try:
            listing = vodka.list_saves(root)
        except OSError as e:
            listing = {'saves': [], 'other': 0, 'legacy': [], 'damaged': [], 'error': type(e).__name__}
        folders.append(dict(listing, path=str(root), how=how))
    return {'supported': system in ('windows', 'linux'), 'system': system, 'experimental': True, 'tested': False,
            'keys': A.xbox_keys() is not None, 'running': vodka.running() if system in ('windows', 'linux') else None,
            'chosen': vodka_chosen(), 'folders': folders}


def vodka_choose(body):
    """Keep the folder the player chose (it must hold VODKA's 7952987A/saves), or forget it."""
    if body.get('forget') is True:
        (vodka_dir() / 'folder.json').unlink(missing_ok=True)
        return vodka_status()
    path = body.get('path')
    if not isinstance(path, str) or not path.strip() or len(path) > 1024 or '\0' in path:
        raise A.Fail('vodka_not_a_folder')
    root = vodka.data_root(path.strip().strip('"'))
    if root is None:
        raise A.Fail('vodka_not_a_folder', 'no 7952987A\\saves folder there')
    vodka_dir().mkdir(parents=True, exist_ok=True)
    (vodka_dir() / 'folder.json').write_text(A.json.dumps({'path': str(root)}), 'utf-8')
    return vodka_status()


def vodka_open(body):
    """Open one of VODKA's story saves in the editor, as a file on this computer with its container (source 'vodka')."""
    if A.JOB['status'] == 'running' or A.STATE.get('localEdit'):
        raise A.Fail('busy')
    root = vodka_root(body.get('root'))
    rel, slot = body.get('provider'), body.get('slot')
    if not isinstance(rel, str) or not isinstance(slot, str):
        raise A.Fail('bad_request')
    keys = A.xbox_keys()
    if keys is None:
        raise A.Fail('xbox_keys_missing')
    try:
        asav, h, v = vodka.read_slot(root, rel, slot)
        jsav, _ = A.xboxsave.decode(asav, keys)
    except vodka.VodkaError as e:
        if e.code in ('vodka_no_save', 'vodka_legacy') or not platforms.STORY_RE.fullmatch(slot):
            raise                               # not there, or not a story slot the page could have listed
        raise vodka.unreadable(e, root, rel, slot, vodka_dir() / 'backups') from e
    except (A.xboxsave.XboxSaveError, OSError) as e:
        # vodkawrite-162: a save of VODKA's that doesn't read says what is wrong with it, its version folder and the copy
        # Save Garage kept (vodka_unreadable), never only a code such as bad_slot
        raise vodka.unreadable(e, root, rel, slot, vodka_dir() / 'backups') from e
    got = {'platform': 'vodka', 'platforms': ['vodka'], 'kind': 'vodka', 'slot': slot, 'name': A.xboxsave.name_for(slot),
           'title': h.title, 'container': asav}
    public = platform_public(got, {'fileName': v['dir'].parent.name + '/' + v['dir'].name})
    public['vodka'] = {'root': str(root), 'provider': rel, 'slot': slot, 'version': v['number']}
    A.open_decrypted(A.xboxsave.name_for(slot), jsav, h.title, {'info': public, 'container': asav, 'base': None})


def vodka_write(body):
    """Put the save open on its own, or a save of the PS5 download (body['file']), into a VODKA slot (docs/API.md)."""
    src = platform_source(body)
    root = vodka_root(body.get('root'))
    dest = body.get('slot') or src['slot']
    if not isinstance(dest, str) or not platforms.STORY_RE.fullmatch(dest):
        raise A.Fail('platform_bad_slot')
    keys = A.xbox_keys()
    if keys is None:
        raise A.Fail('xbox_keys_missing')
    came = src.get('vodka') if isinstance(src.get('vodka'), dict) else {}
    if not body.get('provider') and isinstance(came.get('root'), str) and \
            A.os.path.normcase(came['root']) == A.os.path.normcase(str(root)):
        body = dict(body, provider=came.get('provider'))   # review161c: back into the config folder it came from
    rel = body.get('provider') or vodka.default_provider(root, dest)
    if not isinstance(rel, str) or not rel:
        raise A.Fail('vodka_no_saves_yet')
    vodka.provider_at(root, rel)
    template = None
    try:
        template = vodka.read_slot(root, rel, dest)[0]
    except (vodka.VodkaError, A.xboxsave.XboxSaveError, OSError):
        template = None                       # a slot VODKA doesn't have yet, or one that doesn't read: a header made new
    jsav, container = src['jsav'], src.get('container')
    unchanged = container is not None and src.get('containerSha256') == A.hashlib.sha256(jsav).hexdigest()
    asav = platforms.make_asav(jsav, keys, dest, A.xboxsave.XBOX, container=container, original=jsav if unchanged else None,
                               template=template, title=src['title'],
                               percent=platform_percent(jsav) if container is None and template is None else None)
    same = unchanged and dest == src['slot']
    if not same:              # an edited (or moved) save dated now, so VODKA's game lists it as the newest (platforms.newest)
        asav = platforms.newest(asav, jsav, keys)
    if A.xboxsave.decode(asav, keys)[0] != bytes(jsav):
        raise A.Fail('xbox_verify_failed')
    out = vodka.write_slot(root, rel, dest, asav, vodka_dir() / 'backups')
    return dict(out, root=str(root), source=src['source'], unchanged=same, dated=not same, experimental=True, tested=False)


__all__ = ['PLATFORM_KEEP', 'PLATFORM_MODES', 'PLATFORM_NAMES', 'PLATFORM_README', 'PLATFORM_TARGETS', 'platform_base', 'platform_dir', 'platform_download', 'platform_export', 'platform_from_backup', 'platform_keep', 'platform_open', 'platform_percent', 'platform_prune', 'platform_public', 'platform_reload', 'platform_source', 'platform_status', 'platform_store', 'platform_upload', 'platforms', 'vodka', 'vodka_choose', 'vodka_chosen', 'vodka_dir', 'vodka_open', 'vodka_root', 'vodka_roots', 'vodka_status', 'vodka_write']
