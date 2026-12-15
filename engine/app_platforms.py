# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Saves from other platforms: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_platforms')), so its names are app.<name> and it uses app's globals.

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
    return DATA / 'platform'


def platform_prune(root, keep=PLATFORM_KEEP):
    kept = sorted((p for p in root.glob('*') if XBOX_ID_RE.fullmatch(p.name)), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in kept[keep:]:
        shutil.rmtree(p, ignore_errors=True)


def platform_status():
    return dict(xbox_status(), maxUpload=platforms.MAX_UPLOAD, platforms=list(platforms.PLATFORMS), targets=list(PLATFORM_TARGETS))


def platform_store(name, data):
    """Keep an upload (a file or a zip) and say what it is (platforms.inspect: no key needed)."""
    name = str(name or '')[-200:]
    info = platforms.inspect(name, data)
    root = platform_dir() / 'uploads'
    uid = secrets.token_hex(12)
    d = root / uid
    d.mkdir(parents=True)
    (d / 'upload.bin').write_bytes(data)
    public = dict(info, id=uid, fileName=name.replace('\\', '/').rsplit('/', 1)[-1], created=int(time.time()))
    (d / 'info.json').write_text(json.dumps(public), 'utf-8')
    platform_prune(root)
    return public


def platform_upload(uid):
    d = platform_dir() / 'uploads' / str(uid)
    if not isinstance(uid, str) or not XBOX_ID_RE.fullmatch(uid) or not (d / 'info.json').is_file():
        raise Fail('platform_no_upload')
    info = json.loads((d / 'info.json').read_text('utf-8'))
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
        hashlib.sha256(jsav).hexdigest() if platform.get('container') else None
    info = dict(platform['info'], jsavSha256=sha)
    (d / 'info.json').write_text(json.dumps(info), 'utf-8')
    return {k: v for k, v in info.items() if k != 'jsavSha256'}


def platform_reload(folder):
    """The platform info of a save edited on this computer, to open it again with it (local-reopen)."""
    d = folder / 'platform'
    try:
        info = json.loads((d / 'info.json').read_text('utf-8'))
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
        container = xboxsave.unwrap_slayer((folder / 'chives.dat').read_bytes())
        if container is None:
            return None
        h = xboxsave.parse_header(container)
    except (OSError, xboxsave.XboxSaveError):
        return None
    got = {'platform': 'ps5', 'platforms': ['ps5'], 'kind': 'download', 'slot': h.slot, 'name': name, 'title': subtitle,
           'container': container}
    return {'info': platform_public(got, {'fileName': name}), 'container': container, 'base': None}


def platform_open(uid, save_id, source=None):
    """Open one save of an upload in the editor, as a local file with its platform. source: where the player says it
    comes from, one of the upload's platforms (the file alone can't tell an Xbox, VIctory or Whiplash save apart: a
    title-folder backup may be VIctory's as well as Whiplash's); else the one inspect gives."""
    if JOB['status'] == 'running' or STATE.get('localEdit'):
        raise Fail('busy')                          # a file open on its own is closed first, as for every local file
    data, info = platform_upload(uid)
    got = platforms.extract(info.get('fileName') or '', data, save_id, xbox_keys())
    if source is not None:
        if source not in got['platforms']:
            raise Fail('bad_request')
        got['platform'] = source
    base = data if got.get('profile') is not None else None
    public = platform_public(got, info, base)
    open_decrypted(got['name'], got['jsav'], got.get('title') or '', {'info': public, 'container': got.get('container'), 'base': base})


def platform_source(body):
    """The save an export starts from: the file open on its own, or a save of the PS5 download (body['file'])."""
    if STATE.get('localEdit'):
        if body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        sl = STATE['slots'][0]
        sess = Path(STATE['session'])
        kept = platform_reload(sess) or {}
        info = kept.get('info') or {}
        jsav = local_result(sl).read_bytes()
        slot = info.get('slot') or (xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner'])
        return {'jsav': jsav, 'slot': slot, 'title': info.get('title') or sl.get('subtitle') or '', 'container': kept.get('container'),
                'containerSha256': kept.get('containerSha256'), 'base': kept.get('base'), 'source': info.get('source') or 'ps5',
                'name': sl['inner'], 'vodka': info.get('vodka')}
    if JOB['status'] == 'running':
        raise Fail('busy')
    sl = slot_by_file(body.get('file') or '') if STATE['session'] else None
    if not sl:
        raise Fail('no_slot')
    original = slot_bytes(sl)
    edited = Path(STATE['session']) / 'mod' / Path(sl['dir']).name / sl['inner']
    jsav = edited.read_bytes() if sl.get('modified') and edited.is_file() else original
    container = None
    try:
        container = xboxsave.unwrap_slayer((Path(sl['dir']) / 'chives.dat').read_bytes())
    except OSError:
        pass
    slot = xboxsave.AUTOSAVE_SLOT if sl['inner'] == 'memory.dat' else sl['inner']
    return {'jsav': jsav, 'slot': slot, 'title': sl.get('subtitle') or '', 'container': container,
            'containerSha256': hashlib.sha256(original).hexdigest() if container else None, 'base': None, 'source': 'ps5',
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
            raise Fail('platform_not_a_profile')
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
        raise Fail('bad_request')
    mode = body.get('mode') or None
    if mode is not None and mode not in PLATFORM_MODES[target]:
        raise Fail('bad_request')
    src = platform_source(body)
    dest = body.get('slot') or src['slot']
    if not isinstance(dest, str) or not platforms.STORY_RE.fullmatch(dest):
        raise Fail('platform_bad_slot')
    jsav = src['jsav']
    if target == 'ps5-file':
        # ending where its JSON does, with the zero bytes the game writes after it (money.jsav_padding): a save of a
        # PS5 download that an edit made shorter keeps its old length, and /api/recover-slot takes at most 17 zero bytes
        # there
        data, name = money.repad(jsav), xboxsave.name_for(dest)
        summary = {'how': 'file'}
    else:
        if target == 'ps5-container' and dest == xboxsave.AUTOSAVE_SLOT and len(jsav) > savedit.AUTOSAVE_MAX:
            raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
        keys = xbox_keys()
        if keys is None:
            raise Fail('xbox_keys_missing')
        profile, _ = platform_base(body, src) if target in ('victory', 'whiplash', 'pcport') else (None, None)
        if mode is None:
            mode = {'xbox': 'blobs', 'ps5-container': 'container', 'victory': 'profile' if profile is not None else None,
                    'whiplash': 'backup' if profile is not None else 'folder',
                    'pcport': 'backup' if profile is not None else 'folder'}[target]
            if mode is None:
                raise Fail('platform_need_profile')
        if mode in ('profile', 'backup') and profile is None:
            raise Fail('platform_need_profile')
        container = src.get('container')
        unchanged = container is not None and src.get('containerSha256') == hashlib.sha256(jsav).hexdigest()
        template = None
        if container is None and profile is not None:
            found = next((s for s in platforms.profile_saves(profile) if s['slot'] == dest and s['asav']), None)
            template = found['asav'] if found else None
        version = xboxsave.PS5 if target == 'ps5-container' else xboxsave.XBOX
        asav = platforms.make_asav(jsav, keys, dest, version, container=container, original=jsav if unchanged else None,
                                   template=template, title=src['title'],
                                   percent=platform_percent(jsav) if container is None and template is None else None)
        fresh = target in ('victory', 'whiplash', 'pcport') and not (unchanged and dest == src['slot'])
        if fresh:          # 1.52.0: an edited save dated now, so the game lists it as the newest (platforms.newest)
            asav = platforms.newest(asav, jsav, keys)
        h = xboxsave.parse_header(asav)
        what = '%s, "%s"' % (dest, h.title)
        if target == 'xbox':
            data, summary = platforms.xbox_zip(asav, dest, jsav, keys, PLATFORM_README['xbox'].format(version=VERSION, what=what, slot=dest))
            name = '%s-xbox.zip' % dest
        elif target == 'ps5-container':
            data, summary = platforms.ps5_container(asav, jsav, keys)
            name = xboxsave.name_for(dest)
        elif mode == 'folder':
            folder = platforms.TITLE_ID + '/' + platforms.SAVES + platforms.container_folder(dest)
            readme = PLATFORM_README['pcport-folder' if target == 'pcport' else 'victory-folder'].format(
                version=VERSION, what=what, folder=folder, n=platforms.folder_version(profile, dest))
            data, summary = platforms.slot_folder_zip(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s folder.zip' % dest
        elif target == 'pcport':
            readme = PLATFORM_README['pcport'].format(version=VERSION, what=what,
                                                      keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s PC port.zip' % dest
        elif target == 'victory':
            keeps = ('It keeps your other saves and your VIctory profile as they were in the zip you gave Save Garage.'
                     if mode == 'profile' else
                     'It holds only this save: VIctory replaces all your saves with it, and makes a new profile.')
            readme = PLATFORM_README['victory'].format(version=VERSION, what=what, keeps=keeps)
            data, summary = platforms.victory_import(asav, dest, jsav, keys, profile if mode == 'profile' else None, readme)
            name = 'Save Garage - %s for VIctory.zip' % dest
        else:
            readme = PLATFORM_README['whiplash'].format(version=VERSION, what=what,
                                                         keeps='every other save, your profile and storage stay as they were in it.')
            data, summary = platforms.whiplash_backup(asav, dest, jsav, keys, profile, readme)
            name = 'Save Garage - %s for Whiplash.zip' % dest
        summary.update(title=h.title, header='container' if container is not None else 'template' if template is not None else 'made',
                       unchanged=unchanged and dest == src['slot'], time=h.time, dated=fresh)
    root = platform_dir() / 'exports'
    eid = secrets.token_hex(12)
    d = root / eid
    d.mkdir(parents=True)
    (d / 'file').write_bytes(data)
    out = {'id': eid, 'name': name, 'size': len(data), 'target': target, 'mode': mode, 'slot': dest, 'from': src['slot'],
           'source': src['source'], 'summary': summary, 'experimental': True, 'tested': False, 'created': int(time.time())}
    (d / 'info.json').write_text(json.dumps(out), 'utf-8')
    platform_prune(root)
    return out


def platform_download(eid):
    d = platform_dir() / 'exports' / str(eid)
    if not isinstance(eid, str) or not XBOX_ID_RE.fullmatch(eid) or not (d / 'info.json').is_file():
        raise Fail('platform_no_export')
    info = json.loads((d / 'info.json').read_text('utf-8'))
    return (d / 'file').read_bytes(), info
