# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. VODKA saves on this computer: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_vodka')), so its names are app.<name> and it uses app's globals.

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
    return DATA / 'vodka'


def vodka_chosen():
    try:
        got = json.loads((vodka_dir() / 'folder.json').read_text('utf-8')).get('path')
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
        key = os.path.normcase(str(root))
        if key not in seen:
            seen.add(key)
            out.append((root, how))
    return out


def vodka_root(path):
    """One of vodka_roots() by its path, as the page gives it back; never any other folder."""
    for root, _ in vodka_roots():
        if isinstance(path, str) and os.path.normcase(str(root)) == os.path.normcase(path):
            return root
    raise Fail('vodka_no_folder')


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
            'keys': xbox_keys() is not None, 'running': vodka.running() if system in ('windows', 'linux') else None,
            'chosen': vodka_chosen(), 'folders': folders}


def vodka_choose(body):
    """Keep the folder the player chose (it must hold VODKA's 7952987A/saves), or forget it."""
    if body.get('forget') is True:
        (vodka_dir() / 'folder.json').unlink(missing_ok=True)
        return vodka_status()
    path = body.get('path')
    if not isinstance(path, str) or not path.strip() or len(path) > 1024 or '\0' in path:
        raise Fail('vodka_not_a_folder')
    root = vodka.data_root(path.strip().strip('"'))
    if root is None:
        raise Fail('vodka_not_a_folder', 'no 7952987A\\saves folder there')
    vodka_dir().mkdir(parents=True, exist_ok=True)
    (vodka_dir() / 'folder.json').write_text(json.dumps({'path': str(root)}), 'utf-8')
    return vodka_status()


def vodka_open(body):
    """Open one of VODKA's story saves in the editor, as a file on this computer with its container (source 'vodka')."""
    if JOB['status'] == 'running' or STATE.get('localEdit'):
        raise Fail('busy')
    root = vodka_root(body.get('root'))
    rel, slot = body.get('provider'), body.get('slot')
    if not isinstance(rel, str) or not isinstance(slot, str):
        raise Fail('bad_request')
    keys = xbox_keys()
    if keys is None:
        raise Fail('xbox_keys_missing')
    try:
        asav, h, v = vodka.read_slot(root, rel, slot)
        jsav, _ = xboxsave.decode(asav, keys)
    except vodka.VodkaError as e:
        if e.code in ('vodka_no_save', 'vodka_legacy') or not platforms.STORY_RE.fullmatch(slot):
            raise                               # not there, or not a story slot the page could have listed
        raise vodka.unreadable(e, root, rel, slot, vodka_dir() / 'backups') from e
    except (xboxsave.XboxSaveError, OSError) as e:
        # vodkawrite-162: a save of VODKA's that doesn't read says what is wrong with it, its version folder and the copy
        # Save Garage kept (vodka_unreadable), never only a code such as bad_slot
        raise vodka.unreadable(e, root, rel, slot, vodka_dir() / 'backups') from e
    got = {'platform': 'vodka', 'platforms': ['vodka'], 'kind': 'vodka', 'slot': slot, 'name': xboxsave.name_for(slot),
           'title': h.title, 'container': asav}
    public = platform_public(got, {'fileName': v['dir'].parent.name + '/' + v['dir'].name})
    public['vodka'] = {'root': str(root), 'provider': rel, 'slot': slot, 'version': v['number']}
    open_decrypted(xboxsave.name_for(slot), jsav, h.title, {'info': public, 'container': asav, 'base': None})


def vodka_write(body):
    """Put the save open on its own, or a save of the PS5 download (body['file']), into a VODKA slot (docs/API.md)."""
    src = platform_source(body)
    root = vodka_root(body.get('root'))
    dest = body.get('slot') or src['slot']
    if not isinstance(dest, str) or not platforms.STORY_RE.fullmatch(dest):
        raise Fail('platform_bad_slot')
    keys = xbox_keys()
    if keys is None:
        raise Fail('xbox_keys_missing')
    came = src.get('vodka') if isinstance(src.get('vodka'), dict) else {}
    if not body.get('provider') and isinstance(came.get('root'), str) and \
            os.path.normcase(came['root']) == os.path.normcase(str(root)):
        body = dict(body, provider=came.get('provider'))   # review161c: back into the config folder it came from
    rel = body.get('provider') or vodka.default_provider(root, dest)
    if not isinstance(rel, str) or not rel:
        raise Fail('vodka_no_saves_yet')
    vodka.provider_at(root, rel)
    template = None
    try:
        template = vodka.read_slot(root, rel, dest)[0]
    except (vodka.VodkaError, xboxsave.XboxSaveError, OSError):
        template = None                       # a slot VODKA doesn't have yet, or one that doesn't read: a header made new
    jsav, container = src['jsav'], src.get('container')
    unchanged = container is not None and src.get('containerSha256') == hashlib.sha256(jsav).hexdigest()
    asav = platforms.make_asav(jsav, keys, dest, xboxsave.XBOX, container=container, original=jsav if unchanged else None,
                               template=template, title=src['title'],
                               percent=platform_percent(jsav) if container is None and template is None else None)
    same = unchanged and dest == src['slot']
    if not same:              # an edited (or moved) save dated now, so VODKA's game lists it as the newest (platforms.newest)
        asav = platforms.newest(asav, jsav, keys)
    if xboxsave.decode(asav, keys)[0] != bytes(jsav):
        raise Fail('xbox_verify_failed')
    out = vodka.write_slot(root, rel, dest, asav, vodka_dir() / 'backups')
    return dict(out, root=str(root), source=src['source'], unchanged=same, dated=not same, experimental=True, tested=False)
