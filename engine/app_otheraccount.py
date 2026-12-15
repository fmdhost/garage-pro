# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Sending to another account on the same PS5: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_otheraccount')), so its names are app.<name> and it uses app's globals.

# ---------------- sending to another account on the same PS5 ----------------
def ps5_users(lib):
    """The users of the PS5 the session came from (its transfer data): [{'id': 8-hex user ID, 'name'}]. No account IDs."""
    try:
        db = sqlite3.connect((Path(lib) / 'Transfer-Metadata' / 'metadata.db').as_uri() + '?mode=ro', uri=True)
        try:
            rows = db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl ORDER BY user_id').fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []
    return [{'id': '%08x' % u, 'name': n or l or o or 'user'} for u, n, l, o in rows if isinstance(u, int)]


def sfo_account_of(metadata, user_id):
    """The PSN account ID of a PS5 user, in the byte order param.sfo stores it (what GarlicSaves' encrypt and resign take).
    The transfer data holds it as a 64-bit number whose hex digits run the other way."""
    db = sqlite3.connect(Path(metadata).as_uri() + '?mode=ro', uri=True)
    try:
        row = db.execute('SELECT account_id FROM user_info_tbl WHERE user_id = ?', (int(user_id, 16),)).fetchone()
    finally:
        db.close()
    if not row or not isinstance(row[0], int) or not row[0]:
        raise Fail('resign_failed', 'no account ID for that user')
    return (row[0] & 0xffffffffffffffff).to_bytes(8, 'big')[::-1].hex()


RESIGN_TRIES = 3                        # a resign job GarlicSaves rate-limits is sent again after its wait, this many times


def copy_to_user(sess, lib, entry_id, target):
    """The library entry's saves as another PS5 user's: every file re-signed for that user's account by GarlicSaves (one
    resign job a file), registered as a new entry under /user/home/<target>/savedata_prospero/<title>/. Each file keeps
    the PS5's own GFP5 header with only the entry ID and the user in its path changed. Before anything is sent, one
    re-signed file is decrypted again to check it carries the new account. Returns (new entry ID, {'id', 'name'}). A copy
    already made in this session from the same files is used again."""
    users = {u['id']: u for u in ps5_users(lib)}
    if target not in users:
        raise Fail('bad_request')
    meta = Path(lib) / 'Transfer-Metadata' / 'metadata.db'
    account = sfo_account_of(meta, target)
    root_manifest = Path(lib) / 'Transfer-Metadata' / 'manifest.json'
    doc = json.loads(root_manifest.read_text('utf-8'))
    entry = doc[str(entry_id)]
    owner, title = STATE['user']['id'], STATE['title']
    src_dir = Path(lib) / 'Saves' / owner / title
    sources = [src_dir / it['file'] for it in entry['files']]
    if not sources or not all(s.is_file() for s in sources):
        raise Fail('resign_failed', 'a save file of the entry is missing')
    digests = [slotreuse.digest(src) for src in sources]
    work = sess / 'copies' / target
    marker = work / 'copy.json'
    if marker.is_file():
        try:
            m = json.loads(marker.read_text('utf-8'))
            target_entry = doc.get(str(m.get('entry')), {})
            if (m.get('source') == digests and m.get('account') == account
                    and len(target_entry.get('files', [])) == len(sources)
                    and all(slotreuse.digest(lib / 'Saves' / target / title / f['file']) == f['sha256']
                            for f in target_entry['files'])):
                log('copy for %s: using the one made earlier in this session' % users[target]['name'])
                entry_row(meta, int(m['entry']), target, title, int(m.get('size') or 0))
                return int(m['entry']), dict(users[target])
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    out = []
    fresh = []
    account_cache = slotreuse.cache_scope(console_dir(), 'resigned-cache', slotreuse.account_key(owner), title,
                                         slotreuse.account_key(target), slotreuse.account_key(account))
    for i, src in enumerate(sources):
        with LOCK:
            JOB['progress'] = {'files': i, 'total': len(sources)}
        stage('resigning')
        dest = work / src.name
        cached = account_cache / digests[i] / src.name
        try:
            if cached.is_file() and slotreuse.digest(cached) == cached.with_suffix('.sha256').read_text('ascii'):
                shutil.copyfile(cached, dest)
                out.append(dest)
                continue
        except (OSError, ValueError):
            pass
        for attempt in range(RESIGN_TRIES + 1):
            try:
                try:
                    W.resign(str(src), account, str(dest), on_status=lambda s, n=src.name: log('resign %s: %s' % (n, s)),
                             **crypto_kw(src.name, 'resign'))
                finally:
                    crypto_end(src.name)
                break
            except garlic.RateLimited as e:
                if attempt == RESIGN_TRIES:
                    raise
                wait = min(e.retry_after or 60, 75)
                log('resign %s: GarlicSaves is limiting this sign-in (its own per-sign-in limit), trying again in %d s' % (src.name, wait))
                if pause(wait):
                    raise Fail('cancelled')
            except (garlic.GarlicRefused, garlic.Unavailable, garlic.NetworkError, garlic.JobTimedOut):
                raise
            except garlic.GarlicError as e:
                raise Fail('resign_failed', '%s: %s' % (src.name, e))
        # A re-sign keeps the image's own param.sfo, which is encrypted inside it, so its block counts can't be checked
        # here (CE-100028-1; encsave.check_allocation): only that the copy is the size of the image it came from.
        if dest.stat().st_size != src.stat().st_size:
            log('Image allocation of %s: unchecked; the re-signed copy is %d bytes, the original %d.'
                % (src.name, dest.stat().st_size, src.stat().st_size))
        fresh.append((dest, cached))
        out.append(dest)
    with LOCK:
        JOB['progress'] = {'files': len(sources), 'total': len(sources)}
    # check one copy: decrypted again, it must carry the new account (the smallest story slot, else the first file)
    if fresh:
        created = [src for src, _ in fresh]
        probe = min((d for d in created if SLOT_RE.fullmatch(d.name)), key=lambda d: d.stat().st_size, default=created[0])
        stage('resign_check')

        def readable(path):                     # a damaged copy from GarlicSaves: the fallback decrypts it (1.52.0)
            problem = damaged(probe.name, Path(path)) if SLOT_RE.fullmatch(probe.name) else None
            if problem:
                raise DamagedCopy(problem, path)
        try:
            G.line_lane = 'quick'               # the Save Garage line: a short check never waits behind big jobs
            try:
                top = Path(W.decrypt(str(probe), str(work / 'check'), on_status=lambda s: log('check %s: %s' % (probe.name, s)),
                                     **crypto_kw(probe.name, 'decrypt', check=readable)))
            finally:
                G.line_lane = 'normal'
                crypto_end(probe.name)
        except DamagedCopy as e:
            log('check %s: the decrypted copy is damaged (%s)' % (probe.name, e))
            raise Fail('resign_failed', "the copy couldn't be checked: its decrypted copy is damaged")
        got = sfo_fields(top / 'sce_sys' / 'param.sfo').get('_account')
        if got != account:
            raise Fail('resign_failed', 'the copy is still signed for another account')
        resign_allocation_check(top, probe)
    for src, cachefile in fresh:
        try:
            slotreuse.private_dir(cachefile.parent)
            with tempfile.TemporaryDirectory(dir=cachefile.parent) as tmp:
                staged = Path(tmp) / 'image'
                shutil.copyfile(src, staged)
                checksum = Path(tmp) / 'hash'
                checksum.write_text(slotreuse.digest(staged), 'ascii')
                os.replace(staged, cachefile)
                os.replace(checksum, cachefile.with_suffix('.sha256'))
            slotreuse.prune_cache(console_dir() / 'resigned-cache' / 'v2')
        except OSError:
            log('Could not cache a re-signed slot.')
    new_id = register_copy(lib, entry_id, entry, target, title, out)
    marker.write_text(json.dumps({'source': digests, 'account': account, 'entry': new_id, 'size': sum(f.stat().st_size for f in out)}), 'utf-8')
    log('copy for %s: %d files re-signed and checked, entry %d' % (users[target]['name'], len(out), new_id))
    return new_id, dict(users[target])


def register_copy(lib, entry_id, entry, target, title, files):
    """Add the re-signed files as a library entry of user target: payloads under Saves/<target>/<title>/, the entry in
    both manifests (as dt_metadata.persist_manifest_entry writes them) and its row in the transfer data. Returns its ID."""
    lib = Path(lib)
    meta = lib / 'Transfer-Metadata' / 'metadata.db'
    root_manifest = lib / 'Transfer-Metadata' / 'manifest.json'
    doc = json.loads(root_manifest.read_text('utf-8'))
    db = sqlite3.connect(str(meta))
    try:
        used = {int(k) for k in doc if k.isdigit()} | {r[0] for r in db.execute('SELECT id FROM dir_entry_info_tbl')}
        new_id = max(used | {99999}) + 1       # above any ID a console browse gives
        dest = lib / 'Saves' / target / title
        dest.mkdir(parents=True, exist_ok=True)
        items, total = [], 0
        for it, f in zip(entry['files'], files):
            data = f.read_bytes()
            (dest / it['file']).write_bytes(data)
            path = '/user/home/%s/savedata_prospero/%s/%s' % (target, title, it['file'])
            header = bytearray.fromhex(it['header'])
            if len(header) != 1304 or header[276:1300].split(b'\0', 1)[0].decode() != it['path']:
                raise Fail('resign_failed', 'unexpected transfer header for ' + it['file'])
            struct.pack_into('<I', header, 4, new_id)
            header[276:1300] = bytes(1024)
            header[276:276 + len(path)] = path.encode()
            struct.pack_into('<Q', header, 0x20, len(data))
            struct.pack_into('<Q', header, 0xF0, len(data))
            items.append({'path': path, 'file': it['file'], 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                          'header': header.hex()})
            total += len(data)
        final = bytearray.fromhex(entry['final_header'])
        struct.pack_into('<I', final, 4, new_id)
        new_entry = {'files': items, 'final_header': final.hex()}
        doc[str(new_id)] = new_entry
        tmp = root_manifest.with_name(root_manifest.name + '.copy.tmp')
        tmp.write_text(json.dumps(doc, indent=2) + '\n', 'utf-8')
        os.replace(tmp, root_manifest)
        em = lib / 'Transfer-Metadata' / str(new_id)
        em.mkdir(parents=True, exist_ok=True)
        (em / 'manifest.json').write_text(json.dumps({'entry_id': new_id, 'files': items, str(new_id): new_entry}, indent=2) + '\n', 'utf-8')
    finally:
        db.close()
    entry_row(meta, new_id, target, title, total)
    return new_id


def entry_row(meta, new_id, target, title, total):
    """Make the transfer data hold exactly one row for the target user's save folder of this title: dt_metadata's upload
    builder matches the copy to that row and sends it under the PS5's own entry ID. When the PS5 already listed the folder
    (the account had a save of this title when the saves were downloaded), its row is the one, and a row of ours for the
    same folder is taken out again; otherwise the copy gets a row of its own."""
    path = '/user/home/%s/savedata_prospero/%s/' % (target, title)
    db = sqlite3.connect(str(meta))
    try:
        rows = [r[0] for r in db.execute('SELECT id FROM dir_entry_info_tbl WHERE target_type = 3 AND lower(path) = lower(?)', (path,))]
        console = [r for r in rows if r != new_id]
        if console:
            db.execute('DELETE FROM dir_entry_info_tbl WHERE id = ?', (new_id,))
        elif not rows:
            db.execute('INSERT INTO dir_entry_info_tbl (id, path, partition, target_type, target_subtype, title_id, content_id, actual_size, '
                       'transfer_size, required_size, required_zone_size) VALUES (?, ?, 1, 3, 0, \'\', \'\', ?, ?, ?, 0)',
                       (new_id, path, total, total, total))
        db.commit()
    finally:
        db.close()


# sce_sdmemory is the game's autosave (what Continue loads); its memory.dat has the same format as manual saves
SLOT_RE = re.compile(r'sdimg_(SAVEDATASARC\d+|sce_sdmemory)')


def read_slot(name, top, standalone=False):
    """Read a save slot's balances from its decrypted folder, and when the PS5 last wrote it (savedAt, from its param.sfo:
    savetimes.py; None for a file on its own, which has none)."""
    inner = inner_name(name)
    f = top / inner
    if not f.is_file():
        raise Fail('unexpected_save_layout', name)
    sfo = {'_account': None, 'SUBTITLE': inner} if standalone else sfo_fields(top / 'sce_sys' / 'param.sfo')
    data = f.read_bytes()
    info = money.scan(data)
    try:                                        # ammo each protagonist carries
        ammo = savedit.ammo(savedit.section(data, money.SEC_INV))
    except Exception:
        ammo = []
    return {'file': name, 'inner': inner, 'subtitle': sfo.get('SUBTITLE', ''), 'revision': sfo.get('SAVEDATA_REVISION', b'').hex() if isinstance(sfo.get('SAVEDATA_REVISION'), bytes) else '',
            'dir': str(top), 'account': sfo['_account'], 'items': info['items'], 'ledger': info['ledger'], 'ammo': ammo,
            'size': len(data), 'sizeLimit': savedit.AUTOSAVE_MAX if name == savedit.AUTOSAVE_FILE else None,
            'savedAt': savetimes.from_params(sfo.get('PARAMS')), 'modified': False, 'changes': [], 'applied': None,
            'draftKey': drafts.key_for(name, data)}     # which save the page's unsaved edits belong to (drafts.py)


def draft_store():
    """The unsaved edits the page keeps here across a restart (drafts.py), in the data folder."""
    return drafts.Store(DATA / 'drafts')


def build_preset_store():
    """The Garage's build presets (buildpreset.py, 1.60.0), kept in the data folder, never in a save."""
    import buildpreset
    return buildpreset.Store(DATA)


def build_presets_list():
    """GET /api/garage/buildpresets: {presets (newest first), kinds, experimental, tested, note}."""
    import buildpreset
    return {'presets': build_preset_store().all(), 'kinds': list(buildpreset.KINDS), 'experimental': True,
            'tested': False, 'note': buildpreset.NOTE}


def build_presets_post(path, body):
    """BUILD PRESETS (buildpreset.py, 1.60.0). /api/garage/buildpresets: {"action": "save", "file", "key", "name",
    "pending"} keeps a new preset taken from a car of that save; {"action": "delete" | "rename", "id", "name"}. Answers
    build_presets_list() (with "saved" and "left" after a save). /api/garage/buildpreset-preview: {"file", "id" (a kept
    preset), "keys", "kinds"}: buildpreset.plan with its trial run on the save (nothing written). A refusal is
    {"refused": code, "detail"}, as the share codes have it."""
    import buildpreset
    import featurelib as _fl
    if not isinstance(body, dict):
        raise Fail('bad_request')
    store = build_preset_store()
    try:
        if path == '/api/garage/buildpreset-preview':
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            p = store.get(body.get('id'))
            if p is None:
                raise _fl.FeatureError('preset_gone')
            return buildpreset.plan(slot_bytes(slot), p, body.get('keys'), body.get('kinds'))
        act = body.get('action')
        if act == 'save':
            slot = slot_by_file(body.get('file') or '') if STATE['session'] else None
            if not slot:
                raise Fail('bad_slot')
            got = buildpreset.take(slot_bytes(slot), body.get('key'), body.get('name'), body.get('pending'))
            try:
                store.put(got['preset'])
            except OSError as e:                 # the data folder can't be written
                raise _fl.FeatureError('preset_not_kept', repr(e)[:200])
            return dict(build_presets_list(), saved=got['preset'], left=got['left'])
        if act in ('delete', 'rename'):
            pid = body.get('id')
            if not isinstance(pid, str) or not buildpreset.ID.fullmatch(pid):
                raise _fl.FeatureError('bad_request')
            try:
                store.drop(pid) if act == 'delete' else store.rename(pid, body.get('name'))
            except OSError as e:
                raise _fl.FeatureError('preset_not_kept', repr(e)[:200])
            return build_presets_list()
        raise _fl.FeatureError('bad_request')
    except _fl.FeatureError as e:
        return {'refused': str(e), 'detail': getattr(e, 'detail', None)}


_NOTE_STORES = {}


def note_store():
    """A save slot's own name and note (slotnotes.py, GitHub #306), kept in the data folder, never in the save."""
    with LOCK:
        return _NOTE_STORES.setdefault(str(DATA), slotnotes.Store(DATA))


def download_owner(sess):
    """The PS5 user whose saves a download holds: its lib/Saves/<user> folder with a GTA VI title in it, or the one its
    download-entry.txt names when there are several. None when it can't tell."""
    saves = sess / 'lib' / 'Saves'
    try:
        owners = sorted({p.parent.name for p in saves.glob('*/*') if p.name in GTA_TITLES and p.is_dir()})
    except OSError:
        return None
    if len(owners) < 2:
        return owners[0] if owners else None
    try:
        entry = int((sess / 'download-entry.txt').read_text('utf-8').strip())
        db = sqlite3.connect((sess / 'lib' / 'Transfer-Metadata' / 'metadata.db').as_uri() + '?mode=ro', uri=True)
        try:
            row = db.execute('SELECT path FROM dir_entry_info_tbl WHERE id = ?', (entry,)).fetchone()
        finally:
            db.close()
    except (OSError, ValueError, sqlite3.Error):
        return None
    parts = str(row[0]).strip('/').split('/') if row and row[0] else []
    return parts[2] if len(parts) > 2 and parts[2] in owners else None


def download_note_key(sess, slot, owner=None):
    """A save of a download: its note's key (slotnotes.py) from the PS5 it came from (the download's consoles/<hostId>
    folder), its user and the slot; a download whose user can't be told keys its notes to itself."""
    orig = source_snapshot(Path(sess))
    host = orig.parent.parent.name if orig.parent.name == 'sessions' else ''
    if not re.fullmatch(r'[0-9a-fA-F]{12}', host):
        host = (STATE.get('console') or {}).get('hostId') or ''
    owner = owner or download_owner(orig)
    if host and owner:
        return slotnotes.key_for('ps5', host + '/' + owner, slot)
    return slotnotes.key_for('ps5-download', (host + '/' if host else '') + str(orig.resolve() if not host else orig.name), slot)


def file_note_key(folder, slot):
    """A file opened on its own (decrypted-edits/<id>): the key it keeps (the download save it came from), else its own."""
    return slotnotes.read_key_file(folder) or slotnotes.key_for('file', Path(folder).name, slot)


def slot_note_key(slot):
    """The note key of a save open now (state.slots[].noteKey). Called with LOCK held."""
    if slot.get('noteKey'):                     # set where the save was read (the Xbox cloud transfer's)
        return slot['noteKey']
    sess = STATE.get('session')
    if not sess:
        return None
    if STATE.get('localEdit'):
        return file_note_key(sess, slot.get('inner') or slot.get('file'))
    # 1.60.0 (uilag-160): the same download, PS5, user and save always give the same key, and /api/state asks for every
    # save's key each second with LOCK held. download_note_key reads the download's library folders (and its transfer
    # database when it holds two users' saves) each time, which a slow disk or an antivirus that checks each file opened
    # makes slow, holding up every other request the page makes meanwhile. Kept here once worked out.
    name, owner = slot.get('inner') or slot.get('file'), (STATE.get('user') or {}).get('id')
    k = (str(sess), name, owner, (STATE.get('console') or {}).get('hostId'))
    if k not in _NOTE_KEYS:
        if len(_NOTE_KEYS) > 512:
            _NOTE_KEYS.clear()
        _NOTE_KEYS[k] = download_note_key(sess, name, owner)
    return _NOTE_KEYS[k]


_NOTE_KEYS = {}                                 # slot_note_key's keys of saves of downloads, worked out once


def set_slot_note(body):
    """POST /api/slot-note: keep a save's own name and note ({key, name, note}; both empty remove them), for a save open
    now only (its state.slots[].noteKey), so a note never lands on a save the page doesn't show. Kept on this computer,
    never written into the save. {'ok', 'key', 'note': {'name', 'note'} or None}."""
    if not isinstance(body, dict) or not isinstance(body.get('key'), str):
        raise Fail('bad_request')
    with LOCK:
        open_now = set()
        for sl in STATE.get('slots') or []:
            try:
                open_now.add(slot_note_key(sl))
            except (OSError, ValueError):
                pass
    if body['key'] not in open_now:
        raise Fail('selection_changed')
    try:
        kept = note_store().put(body['key'], body.get('name'), body.get('note'))
    except slotnotes.NoteError as e:
        raise Fail('bad_request', str(e))
    except OSError as e:
        raise os_fail(e) or Fail('internal', repr(e))
    return {'ok': True, 'key': body['key'], 'note': kept}


def draft_keys():
    """The draftKeys of the saves open now: the only drafts the page may read or write."""
    with LOCK:
        return {s.get('draftKey') for s in STATE.get('slots') or [] if s.get('draftKey')}
