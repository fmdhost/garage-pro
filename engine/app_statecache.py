# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Folder scans kept for /api/state: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_statecache')), so its names are app.<name> and it uses app's globals.

# ---------------- statespeed-161: the folder scans /api/state needs, kept for a few seconds ----------------
# 1.60.1, Windows (Discord, 13 Dec 2026): GET /api/state took 10 to 18 s and the page said "Error code: internal".
# Each poll (every second) read every download's folder (snapshot_history, kept_send's has_story_saves, offline_backups)
# and the page's own files (pagecheck), most of it under LOCK, so on a slow disk (an antivirus scanning, a OneDrive
# folder, a hard drive, many downloads) the polls queued up behind each other. Now /api/state reuses what it read for
# SCAN_TTL seconds, reads outside LOCK, and once that time is up answers with the last list while a thread reads the
# folder again. A change Save Garage makes (a job ending, a POST that opens, deletes or sends) starts over at once
# (scans_changed); so does a change to the sessions folder itself (a download added or removed, folder_stamp).
SCAN_TTL = 15.0
SCANS = {'gen': 0, 'entries': {}, 'busy': set()}
SCAN_GATE = threading.Lock()                    # never held while a folder is read
_SCAN_ONE = {}                                  # name -> Lock: one synchronous read of a kind at a time


def scans_changed():
    """What /api/state read from the folders may be out of date now: the next answer reads them again."""
    with SCAN_GATE:
        SCANS['gen'] += 1


def folder_stamp(path):
    """The folder's own change time (a file or folder added, removed or renamed in it), or None."""
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def scan_cached(name, ident, version, compute, wait=True):
    """compute()'s value, reused while what it is about (ident: the folder), its version (what is cheap to see of the
    folder: its change time, the downloads in it) and the generation (scans_changed) are all the same: for SCAN_TTL
    seconds as it is, after that once more while a thread computes it again. wait=False (a poll): the last value for
    the same ident even when the version or the generation changed since, while a thread computes it again, so a poll
    never waits for a folder to be read once there is a value; the answer to the POST that changed something
    (wait=True) has the new one. Never call it holding LOCK."""
    now = time.monotonic()
    with SCAN_GATE:
        gen = SCANS['gen']
        e = SCANS['entries'].get(name)
        mine = e is not None and e['ident'] == ident
        same = mine and e['version'] == version and e['gen'] == gen
        if same and now - e['at'] < SCAN_TTL:
            return e['value']
        if same or (mine and not wait):         # this answer has the last value; a thread reads the folder again
            if name not in SCANS['busy']:
                SCANS['busy'].add(name)
                threading.Thread(target=_scan_again, args=(name, ident, version, gen, compute), name='scan-' + name,
                                 daemon=True).start()
            return e['value']
        one = _SCAN_ONE.setdefault(name, threading.Lock())
    with one:                                   # answers that arrive together read the folder once
        with SCAN_GATE:
            e, gen = SCANS['entries'].get(name), SCANS['gen']
            if (e is not None and (e['ident'], e['version'], e['gen']) == (ident, version, gen)
                    and time.monotonic() - e['at'] < SCAN_TTL):
                return e['value']
        value = compute()
        _scan_keep(name, ident, version, gen, value)
    return value


def _scan_keep(name, ident, version, gen, value):
    with SCAN_GATE:
        if SCANS['gen'] == gen:                 # changed while it was read: not kept, the next answer reads again
            SCANS['entries'][name] = {'ident': ident, 'version': version, 'gen': gen, 'at': time.monotonic(), 'value': value}


def _scan_again(name, ident, version, gen, compute):
    try:
        _scan_keep(name, ident, version, gen, compute())
    except Exception as e:                      # the next answer reads it itself
        print('scan %s failed: %r' % (name, e), flush=True)
    finally:
        with SCAN_GATE:
            SCANS['busy'].discard(name)


def recovery_copies(original):
    """A download's recovery copies, the newest first, by when each was made."""
    root = original / 'recoveries'
    if root.is_symlink() or not root.is_dir():
        return []
    return sorted((p for p in root.iterdir() if re.fullmatch('[0-9a-f]{24}', p.name)
                   and not p.is_symlink() and p.resolve().parent == root.resolve()
                   and (p / 'before-recovery').is_dir() and (p / 'lib').is_dir()),
                  key=recovery_made, reverse=True)


def recovery_made(path):
    """When a recovery copy was made (Unix time): "created" in its recovery-source.json. A copy without one, from a build
    of pull request #34 before its merge, falls back to when its folder last changed (which a send-back changes too)."""
    try:
        made = json.loads((path / 'recovery-source.json').read_text('utf-8'))['created']
        if isinstance(made, (int, float)) and not isinstance(made, bool) and math.isfinite(made):
            return float(made)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return path.stat().st_mtime


def recovery_key(path):
    return source_snapshot(path).name + '/' + path.name


def active_recovery():
    try:
        return (console_dir() / 'active-recovery.txt').read_text('ascii').strip()
    except (OSError, UnicodeError):
        return ''


def remember_recovery(path):
    pointer = console_dir() / 'active-recovery.txt'
    if path is None:
        pointer.unlink(missing_ok=True)
        return
    pointer.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=pointer.parent, delete=False) as tmp:
        tmp.write(recovery_key(path))
    os.replace(tmp.name, pointer)


def resolve_recovery(key, history):
    if not isinstance(key, str) or not re.fullmatch(r'[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', key):
        return None
    date, name = key.split('/')
    original = history.get(date)
    return next((p for p in recovery_copies(original) if p.name == name), None) if original else None


def source_snapshot(session):
    return session.parent.parent if session.parent.name == 'recoveries' else session


BACKUP_MIGRATION = threading.Lock()


def transfer_file(name):
    return isinstance(name, str) and re.fullmatch(r'(?:sdimg_[A-Za-z0-9_]+|sce_bu_[A-Za-z0-9_.-]+\.bin)', name) is not None


def transfer_files(folder):
    return sorted(p for p in folder.iterdir() if transfer_file(p.name) and p.is_file())


def original_hashes(orig, live, rows, sizes):
    path = orig / 'hashes.json'
    with BACKUP_MIGRATION:
        existing = path.exists()
        hashes = json.loads(path.read_text('utf-8')) if existing else {}
        missing = {row['file'] for row in rows} - hashes.keys()
        if existing and (not missing or any(not name.startswith('sce_bu_') for name in missing)):
            return hashes
        # Older versions recorded only sdimg files. Preserve every existing baseline.
        # For a pre-hash backup, capture orig even when the working image has been edited.
        for row in rows:
            name = row['file']
            if name in hashes:
                continue
            source = orig / name
            if not source.exists() and name.startswith('sce_bu_'):
                # Older builds only copied sdimg files. Backfill an untouched sidecar after verification.
                if backup_digest(live / name) != row['sha256']:
                    raise ValueError('unverified backup sidecar')
                with tempfile.NamedTemporaryFile(dir=orig, delete=False) as tmp:
                    with (live / name).open('rb') as stream:
                        shutil.copyfileobj(stream, tmp)
                os.replace(tmp.name, source)
            if source.stat().st_size <= 0 or (name in sizes and source.stat().st_size != int(sizes[name])):
                raise ValueError('unexpected original image size')
            hashes[name] = backup_digest(source)
            if name.startswith('sce_bu_') and hashes[name] != row['sha256']:
                raise ValueError('unverified backup sidecar')
        with tempfile.NamedTemporaryFile(mode='w', dir=orig, delete=False) as tmp:
            json.dump(hashes, tmp)
        os.replace(tmp.name, path)
        return hashes


def backup_ready(sess, user, title, entry_id, polling=False, originals_only=False):
    try:
        manifest = json.loads((sess / 'lib/Transfer-Metadata/manifest.json').read_text('utf-8'))
        rows = manifest[str(entry_id)]['files']
        names = {r['file'] for r in rows}
        if not rows or len(names) != len(rows) or not all(transfer_file(n) for n in names):
            return False
        live, orig = sess / 'lib/Saves' / user / title, sess / 'orig'
        sizes_file = orig / 'sizes.json'
        sizes = json.loads(sizes_file.read_text('utf-8')) if sizes_file.is_file() else {}
        hashes = original_hashes(orig, live, rows, sizes)
        if set(hashes) != names or {p.name for p in transfer_files(orig)} != names:
            return False
        if not originals_only and {p.name for p in transfer_files(live)} != names:
            return False
        digest = poll_digest if polling else backup_digest
        for row in rows:
            name = row['file']
            if (orig / name).stat().st_size <= 0 or digest(orig / name) != hashes[name]:
                return False
            if not originals_only and ((live / name).stat().st_size != int(row['size']) or digest(live / name) != row['sha256']):
                return False
        return True
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return False


def validate_recovery(data, template=None):
    try:
        header = template[:8] if template is not None else struct.pack('<4sI', b'JSAV', 3)
        if not 16 <= len(data) <= MAX_RECOVERY or data[:4] != b'JSAV' or data[:8] != header:
            raise ValueError
        count = sum(struct.unpack_from('<II', data, 8))
        end = 16 + count * 20
        if not 0 < count <= 4096 or end > len(data):
            raise ValueError
        ids = set()
        for section, _, _, start, size in struct.iter_unpack('<IIIII', data[16:end]):
            if section in ids or start < end or not size or start + size > len(data):
                raise ValueError
            ids.add(section)
            end = start + size
            json.loads(data[start:end])
        tail = money._load(template)[4] if template is not None else b']\r\n}'
        # after the JSON only zero bytes: the game writes 2 to 17 there (money.jsav_padding), the GarlicSaves website's
        # decrypts thousands more; any number is taken (within MAX_RECOVERY), and the save goes on with the game's own
        if not {money.SEC_INV, money.SEC_LEDGER, money.SEC_STAT} <= ids or data[end:end+len(tail)] != tail or any(data[end+len(tail):]):
            raise ValueError
        money.scan(data)
    except (ValueError, KeyError, IndexError, TypeError, RecursionError, money.SaveError) as exc:
        raise Fail('invalid_recovery_file') from exc


def sweep_recoveries(sessions):
    """Take out the working copies (.recovery-*, about 230 MB each) that recoveries cut short left in a console's sessions
    folder, when Save Garage was closed mid-job. Call it only while no other job runs: one job at a time uses one."""
    for leftover in sessions.glob('.recovery-*'):
        if leftover.is_dir() and not leftover.is_symlink():
            try:
                shutil.rmtree(leftover)
            except OSError as e:
                log('Could not remove what a recovery cut short left: %s' % e)


def copy_whole_dec(src, dst):
    """A download's decrypted folders (dec/) copied for a recovery (job_recover), while a decrypt may write in it: one
    being written (extracting()), the markers, and the staging folders of a copy being taken in (slotreuse.cached_dec,
    take_decrypted) are left out, and so is one that changes under the copy (an error copying it). job_recover then
    makes sure each save's folder in the copy is whole (1.57.0, GitHub #279)."""
    dst.mkdir()
    for child in src.iterdir():
        if child.name.startswith(('.', 'tmp')) or (child.is_dir() and extracting(child)):
            continue
        target = dst / child.name
        try:
            if child.is_dir():
                shutil.copytree(child, target)
            else:
                shutil.copyfile(child, target)
        except (OSError, shutil.Error) as e:
            log('%s changed while it was copied for the recovery; left out (%s)' % (child.name, e))
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            else:
                target.unlink(missing_ok=True)


def job_recover(name, selection_id, data):
    with LOCK:
        slot = slot_by_file(name)
        if not STATE['session']:
            raise Fail('no_session')
        if selection_id != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not slot:
            raise Fail('bad_slot')
        sess = Path(STATE['session'])
        owner, title, entry_id = STATE['user']['id'], STATE['title'], STATE['entryId']
    stage('recover_check')
    need_room('putting the file into the save', EDIT_MIN_FREE)
    if len(data) > (sess / 'orig' / name).stat().st_size:
        raise Fail('invalid_recovery_file')
    validate_recovery(data, slot_bytes(slot))
    # The save goes in with the zero bytes the game writes after its JSON (money.jsav_padding) in place of the file's
    # own, which may be none: a file saved on this computer had none when its JSON ended on a 16-byte boundary.
    data = money.repad(data)
    if slot['file'] == savedit.AUTOSAVE_FILE and len(data) > savedit.AUTOSAVE_MAX:
        # as job_patch: the Autosave goes back into a fixed 2 MiB chives.dat (a save from another platform can be bigger)
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX), slot=slot['file'])
    if not backup_ready(sess, owner, title, entry_id):
        raise Fail('incomplete_backup')
    if not slot.get('modified') and data == slot_bytes(slot):
        # The template already contains exactly the requested content.
        with LOCK:
            STATE['readyToUpload'] = True
        log('The selected slot already contains this file; reusing its local image.')
        stage('ready_to_upload')
        return
    sweep_recoveries(source_snapshot(sess).parent)
    with LOCK:                                  # the saves not decrypted yet as the copy starts (1.57.0, GitHub #279)
        pending = {s['file'] for s in STATE['slots'] if s.get('decrypt')}
    with tempfile.TemporaryDirectory(prefix='.recovery-', dir=source_snapshot(sess).parent) as scratch:
        dest = Path(scratch) / 'session'
        dest.mkdir()
        for folder in ('lib', 'orig', 'before-recovery', removedsaves.FOLDER):   # removed/: the saves left out (1.60.1)
            if (sess / folder).exists():
                shutil.copytree(sess / folder, dest / folder)
        if (sess / 'dec').exists():
            copy_whole_dec(sess / 'dec', dest / 'dec')
        for meta in ('download-entry.txt',):
            if (sess / meta).exists():
                shutil.copyfile(sess / meta, dest / meta)
        (dest / 'mod').mkdir()
        for suffix in (*SAVED_EDITS, SAVED_EDIT_DATE, ENCRYPT_PENDING):  # retain metadata for the other saves
            for meta in (sess / 'mod').glob('*' + suffix):
                if meta.name != name + suffix:
                    shutil.copyfile(meta, dest / 'mod' / meta.name)
                    other = sess / 'mod' / meta.name[:-len(suffix)]
                    if suffix == ENCRYPT_PENDING and other.is_dir():    # its edits, still to be encrypted (1.56.0)
                        shutil.copytree(other, dest / 'mod' / other.name)
        folder = dest / 'dec' / name
        before = dest / 'before-recovery' / name
        before.parent.mkdir(exist_ok=True)
        if not before.exists():
            shutil.copyfile(folder / slot['inner'], before)
        (folder / slot['inner']).write_bytes(data)
        recovered = read_slot(name, folder)
        # 1.56.0: encrypted at the send-back, as an edit is (encrypt_pending), from its own mod/ copy; the checks the
        # encrypt needs run now. The encrypted image may be larger than the one downloaded: GarlicSaves packs a
        # GarlicSaves-made 8 MiB manual save into a ~10.2 MiB PFS image (pull request #87, NexusRisen, Windows and PS5),
        # so encrypt_pending keeps the sanity limit for a recovered save, MAX_RECOVERY (32 MiB).
        mod = dest / 'mod' / name
        shutil.copytree(folder, mod)
        prepare_encrypt(mod, recovered)
        mark_encrypt(dest, recovered)
        if not backup_ready(dest, owner, title, entry_id):
            raise Fail('recovery_import_failed')
        with LOCK:
            if CANCEL.is_set() or selection_id != STATE.get('selectionId'):
                raise Fail('recovery_interrupted')
            recovery_root = source_snapshot(sess) / 'recoveries'
            recovery_root.mkdir(mode=0o700, exist_ok=True)
            final = recovery_root / secrets.token_hex(12)
            slots = [dict(recovered, modified=True, recovered=True, cloudRisk=False) if s['file'] == name else dict(s)
                     for s in STATE['slots']]
            # 1.57.0 (GitHub #279): the decrypts of the other saves go on, into this copy. A save not decrypted yet keeps
            # no folder here (one being written as it was copied would be half there); one decrypted while the job ran
            # is copied again, whole now. A decrypt queued or running for the download ends in the copy (DECRYPTS'
            # moved; _decrypt_item queues one that ran into the download again for the copy).
            for s in slots:
                there = dest / 'dec' / s['file']
                if s['file'] == name:
                    continue
                if s.get('decrypt'):
                    if there.exists():
                        shutil.rmtree(there)
                elif (s['file'] in pending or not there.is_dir()) and s.get('dir') and Path(s['dir']).is_dir():
                    if there.exists():
                        shutil.rmtree(there)
                    shutil.copytree(s['dir'], there)
            for s in slots:
                if not s.get('decrypt'):        # a save not decrypted yet has no folder (1.56.0)
                    s['dir'] = str(final / 'dec' / s['file'])
            for r in STATE.get('removedSaves') or []:   # 1.60.1: a save taken out of the send, its folder in the copy
                s = r.get('slot')
                if s and not s.get('decrypt') and (dest / 'dec' / s['file']).is_dir():
                    s['dir'] = str(final / 'dec' / s['file'])
            (dest / 'recovery-source.json').write_text(json.dumps({     # created: when, for the restore window and the order
                'from': hashlib.sha256(str(sess).encode()).hexdigest()[:24], 'slot': name, 'created': round(time.time(), 3)}),
                encoding='utf-8')
            dest.rename(final)
            DECRYPTS['moved'][str(sess)] = str(final)
            remember_recovery(final)
            CACHE.clear()
            STATE.update(session=str(final), slots=slots, selectionId=secrets.token_hex(12), readyToUpload=True)
        # Keep the selected copy and the two most recent alternatives of this download.
        try:
            for old in [p for p in recovery_copies(source_snapshot(final)) if p != final][2:]:
                shutil.rmtree(old)
        except OSError as exc:
            log('Could not remove an older recovery: %s' % exc)
    stage('ready_to_upload')


def job_restore(slot_file=None):
    """Put the original saves back into the transfer library (then send as usual to restore). slot_file: only that
    save's original, and only its edits forgotten; the other saves keep theirs (job.slotFile names it)."""
    sess = Path(STATE['session']); stage('importing', slotFile=slot_file)
    owner, title, entry = STATE['user']['id'], STATE['title'], STATE['entryId']
    if not backup_ready(sess, owner, title, entry, originals_only=True):
        raise Fail('incomplete_backup')
    targets = [s for s in STATE['slots'] if slot_file is None or s['file'] == slot_file]
    if not targets:
        raise Fail('bad_slot')
    if slot_file is None:                       # 1.60.1: a save taken out of the send forgets its edits too, as it comes back
        targets += [r['slot'] for r in STATE.get('removedSaves') or [] if r.get('slot') and not r['slot'].get('decrypt')]
    for s in targets:
        if s['modified']:
            run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), s['file'], str(sess / 'orig' / s['file'])])
            for suffix in (*SAVED_EDITS, SAVED_EDIT_DATE, ENCRYPT_PENDING):
                (sess / 'mod' / (s['file'] + suffix)).unlink(missing_ok=True)
            before = sess / 'before-recovery' / s['file']
            if before.is_file():
                shutil.copyfile(before, Path(s['dir']) / s['inner'])
                original = read_slot(s['file'], Path(s['dir']))
                with LOCK:
                    s.update(original, recovered=False)
                    STATE['selectionId'] = secrets.token_hex(12)
                    CACHE.clear()
                before.unlink()
            with LOCK:
                s.update(modified=False, changes=[], applied=None, editedAt=None)
    for original in transfer_files(sess / 'orig'):
        if slot_file is not None and original.name != slot_file:
            continue                            # one save put back: the other files stay as they are
        live = sess / 'lib/Saves' / owner / title / original.name
        if not live.is_file() or not filecmp.cmp(live, original, shallow=False):
            run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(entry), original.name, str(original)])
    if not backup_ready(sess, owner, title, entry):
        raise Fail('incomplete_backup')
    with LOCK:
        STATE['readyToUpload'] = True
    stage('ready_to_upload')


def upload_network_hint(line):
    """job.hint for a [network] line of the transfer code: a PS5 asked for IPv6 data (issue #7) and the adapter carrying
    its connection has no link-local IPv6 address. The upload keeps waiting, so the player can turn IPv6 on and pick Save
    Garage on the PS5 again; the next connection clears the hint."""
    if not line.startswith('[network] '):
        return None
    try:
        event = json.loads(line[len('[network] '):])
    except ValueError:
        return None
    if not isinstance(event, dict) or event.get('issue') != 'local_ipv6':
        return None
    adapter = event.get('adapter')
    return {'code': 'local_ipv6', 'adapter': adapter if isinstance(adapter, str) else '',
            'platform': sys.platform}


def connection_note(line):
    """The transfer tool's "[data] connection from ('fe80::…', 51234, 0, 2)" as a Show details line: which connection
    (data or control) and over IPv4 or IPv6, without the address, which can identify the PS5. A send-back without a
    data line never got the PS5's data connection: network, firewall or VPN (issue #31)."""
    m = re.search(r"\[(data|tcp)\] connection from \('([^']*)'", line)
    if not m:
        return '[%s] connection from the PS5' % ('data' if '[data]' in line.lower() else 'tcp')
    host = m[2].lower()
    return '[%s] connection from the PS5 over %s' % (m[1], 'IPv6' if ':' in host and not host.startswith('::ffff:') else 'IPv4')


SEARCH_LINE = re.compile(r'\[ddp\] \S+: srch\b')       # dt_source's "[ddp] <address>: SRCH", lower-cased


def transfer_path_note(line):
    """The transfer tool's line for the answer the PS5 got to its console-info request, as a Show details line (issue
    #48): whether its data was to come over IPv6 (the newer answer, which some PS5s ask for) or IPv4. With the PS5
    searched line and connection_note's lines, a report shows how far the PS5 got. None for any other line."""
    low = line.lower()
    if low.startswith('[compat] the ps5 asked for the newer console info'):
        return 'The PS5 asked for the newer kind of answer: its data comes over IPv6.'
    if low.startswith('[compat] ipv4 fallback'):
        return 'The PS5 asked for the newer kind of answer and got the older one (the IPv4 fallback): its data comes over IPv4.'
    if low.startswith('[compat] ipv4 send-back'):
        return 'The PS5 asked for the newer kind of answer and got the older one (IPv4 send-back): its data comes over IPv4.'
    if low.startswith('[compat] legacy console info'):
        return 'The PS5 got the older kind of answer: its data comes over IPv4.'
    # 1.61.0 (sendv4-161): Send over IPv4 on, and the PS5 asked over IPv6 (dt_source ipv4_switch_holds)
    if low.startswith(IPV4_SWITCH_IGNORED):
        return ('Send over IPv4 is on, but this PS5 asked over IPv6, so Save Garage answered over IPv6 as it would with '
                'the switch off (IPv4 answers are turned down by PS5s like this).')
    if low.startswith(IPV4_SWITCH_NO_IPV6):
        # "newer kind of answer" and "no global IPv6 address": the page's v6Need reads these (pairhints-161)
        return ('Send over IPv4 is on and this PS5 asked over IPv6 (the newer kind of answer), but this computer has no '
                'IPv6 address on the network it uses for the PS5 (no global IPv6 address, and no link-local one), so it '
                'gets the IPv4 answer. PS5s like this usually turn it down (NW-102265-6).')
    if low.startswith(IPV4_SWITCH_UNREAD):
        return ('Send over IPv4 is on and this PS5 asked over IPv6, but this computer\'s network adapters couldn\'t be '
                'read, so it gets the IPv4 answer.')
    return None


IPV4_SWITCH_IGNORED = '[compat] send over ipv4 is on, but the ps5 asked over ipv6'
IPV4_SWITCH_NO_IPV6 = '[compat] send over ipv4 is on and the ps5 asked over ipv6, but this computer has no ipv6 address'
IPV4_SWITCH_UNREAD = '[compat] send over ipv4 is on and the ps5 asked over ipv6, and this computer\'s network adapters'


def ps5_answer(low):
    """1.58.0 (GitHub #305): the answer the PS5 got to its console-info request, from the transfer tool's line (lower
    case), for the page's "PS5 connected" checklist (state.job.ps5Answer): 'newer' (it asked for the newer answer and got
    it, its data over IPv6), 'older' (it asked for the newer answer and got the older one: Send over IPv4, the automatic
    IPv4 fallback or a pinned IPv4 address), 'legacy' (it asked for the older answer). None for any other line. Only what
    the page says changes with it."""
    if not low.startswith('[compat] '):
        return None
    if low.startswith('[compat] the ps5 asked for the newer console info'):
        return 'newer'
    if low.startswith(('[compat] ipv4 fallback', '[compat] ipv4 send-back', '[compat] pinned ipv4 data address')):
        return 'older'
    if low.startswith('[compat] legacy console info'):
        return 'legacy'
    return None


def data_address_note(line):
    """The transfer tool's lines for the data address a console-info answer gives the PS5, and for its data connections,
    as Show details lines (issue #158): which kind of address (IPv4, link-local or global IPv6, never the address
    itself), why, which one a data connection reached, and when none came after an answer. On 14.40 a send-back takes a
    second answer and a second data connection for the files, so a report that stops there shows what that answer said.
    None for any other line."""
    low = line.lower()
    m = re.match(r'\[compat\] console info advertises data address (ipv6 link-local|ipv6 local-only|ipv6|ipv4) \S+ '
                 r'port (\d+)$', low)
    if m:
        # 1.57.0 (#291): a unique local fd... address is local-only, not global (dt_source address_kind)
        kind = {'ipv6 link-local': 'link-local IPv6', 'ipv6 local-only': 'local-only IPv6 (fd..)', 'ipv6': 'global IPv6',
                'ipv4': 'IPv4'}[m[1]]
        return 'The answer points the PS5 at this computer\'s %s address, port %s.' % (kind, m[2])
    m = re.match(r"\[compat\] advertising the ipv6 data address the ps5's last data connection reached \(([\w-]+)\)", low)
    if m:
        return 'The PS5 gets the same %s IPv6 address its last data connection reached.' % m[1]
    m = re.match(r'\[compat\] advertising a global ipv6 data address \((.*)\)$', low)
    if m:
        why = m[1].replace('the console', 'the PS5')
        if why == 'dt_advertise=global':
            why = 'Send over global IPv6 is on'
        return 'The PS5 gets this computer\'s global IPv6 address (%s).' % why
    if low.startswith('[compat] wanted a global ipv6 data address but found none'):
        return 'This computer has no global IPv6 address, so the PS5 gets its link-local one.'
    if low.startswith('[compat] this computer has no global ipv6 address'):
        return 'This computer has no global IPv6 address on the network the PS5 uses, only a link-local one.'
    m = re.match(r"\[compat\] the data connection reached this pc's ([\w-]+) ipv6 address", low)
    if m:
        return 'The data connection reached this computer\'s %s IPv6 address.' % m[1]
    if low.startswith('[compat] no data connection ') and 'after the ipv6 answer' not in low:     # the fallback's: said already
        return 'No data connection ' + line[len('[compat] no data connection '):].replace(' PC', ' computer') + '.'
    return None


def registry_note(line):
    """The transfer tool's line for an account registry value the PS5 asked for (0xB5) as a Show details line, without
    the PS5 user's ID: the key, its type and whether it went from the download or empty (issue #43). None for others."""
    m = re.match(r'\[data\] (no )?registry value for user=\S+ key=(0x[0-9a-f]+) type=(\d+)', line)
    if not m:
        return None
    return 'The PS5 asked for account registry value %s (type %s): %s' % (
        m[2], m[3], 'the download has none, sent empty' if m[1] else 'sent the one from the download')


UPLOAD_RECEIPT_WAIT = 120
# The stall watchdog (GitHub #189, 1.56.0): once the PS5 has started on the data connection (the transfer catalogue, the
# Echo), the send-back stops with upload_stalled when nothing more comes from it for this long. #189 sat 297 minutes
# after "echo done": the PS5 never asked for the save, and Save Garage waited. Before the first file it leaves room for a
# player who reads the PS5's Start Transfer screen (the catalogue and the Echo come before it, the files after); while
# files stream it allows for 14.40's slowest send-backs (#126: about 10 KB/s, a chunk line every 2 MiB).
UPLOAD_STALL = 900
UPLOAD_STALL_FILES = 1800
# portleft-160: once every file has arrived whole, how long the send waits at most for the PS5's finish and close
UPLOAD_SETTLE = 120
# 1.57.0 (Discord, a Mac on 1.56.0: the send waited on with its switches greyed out): a send-back that has heard nothing
# from the PS5 for this long while it waits for one (no control or data connection, nothing on either; its searches
# don't count) ends with upload_no_ps5, so a forgotten or stuck send never keeps every other task waiting.
UPLOAD_IDLE = 1200
# the stages where only the PS5 moves a send-back on: Cancel is offered there, and the stale-job check watches them
UPLOAD_WAITS = ('waiting_console', 'console_connected')
# dt_source's lines for the data channel's 0x92 (Echo), which the PS5 on system software 14.40 asks for with 4,000,000
# bytes and then sends nothing (issue #126): what was asked and how far it got go in the details as they are (sizes,
# flags and timings only). Each record's own line ("echo record") stays out.
ECHO_LINES = ('[data] echo request:', '[data] echo stopped:', '[data] echo done:')
# the transfer code's lines for a request from the PS5 it had no answer for (pull request #40, GitHub issue #43): a
# control or data request it doesn't support, or a user registry key it has no value for. They name the request without
# its payload or the PS5 user's ID, and go in the details as they are.
UNSUPPORTED_REQUEST = ('[compat] unsupported control request ', '[compat] unsupported data request ',
                       '[compat] no registry value ')


def receipt_name(path):
    """A transfer path's file name alone, for a detail people paste into bug reports: never its folders, which hold the
    PS5 user's ID."""
    return re.split(r'[\\/]', str(path).strip())[-1]


def receipt_mismatch(path, got, want):
    """upload_incomplete's detail for a file the PS5 confirmed with another size than the upload's, or that isn't one of
    its files."""
    if want is None:
        return '%s: %d bytes arrived, not one of the files sent' % (receipt_name(path), got)
    return '%s: %d bytes arrived, %d expected' % (receipt_name(path), got, want)


def receipts_short(files, total, missing):
    """upload_incomplete's detail when the PS5 stopped short: the files confirmed, and the names of those it wasn't."""
    names = sorted(receipt_name(p) for p in missing)
    if not names:
        return '%d of %d files arrived; the PS5 didn\'t finish the transfer' % (files, total)
    more = ' and %d more' % (len(names) - 4) if len(names) > 4 else ''
    return '%d of %d files arrived; missing %s%s' % (files, total, ', '.join(names[:4]), more)


# Linux (linuxsend-160, Discord 1.59.5: the PS5 found Save Garage for the download, never for the send-back, on two
# Linux PCs, while Windows sent back): dt_source's report on its search listener (dt_source.REPORT_TAG lines: the
# addresses UDP 1006 listens on, the route toward the PS5, other sockets on that port, the firewall service, and
# nothing from the PS5 after 30 s and 120 s) goes into the job's details, so the next report says whether the PS5's
# search reached the computer at all. The PS5's own address is never written there (connection_note): "the PS5".
LISTENER_TAG = '[ddp] search port'
_IPV4 = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b')


def listener_note(line, console_ip=''):
    """A Show details line for dt_source's search listener report, or None for any other line: the PS5's address as
    "the PS5", a public address as "a public address" (a computer's own LAN addresses stay, they name no one)."""
    line = DT_PROMPT.sub('', line.strip())
    if not line.startswith(LISTENER_TAG):
        return None

    def address(m):
        ip = m[0]
        if console_ip and ip == console_ip:
            return 'PS5'
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return ip
        return 'a public address' if a.is_global else ip
    text = _IPV4.sub(address, line[len('[ddp] '):])
    return text.replace('the PS5 at PS5', 'the PS5')


def idle_detail(minutes, seen):
    """upload_no_ps5's detail: how long nothing came from the PS5, and how far it had got (seen: None, 'search',
    'control' or 'data')."""
    got = {'search': 'the PS5 searched for Save Garage but never connected',
           'control': 'the PS5 connected, but never opened the data connection',
           'data': 'the PS5 opened the data connection, then stopped'}.get(seen, 'no PS5 connected')
    return 'nothing from the PS5 for %d min; %s' % (minutes, got)


def upload_fallback_event(line):
    """dt_source's "[fallback] {...}" line (the automatic IPv4 fallback, 1.57.0): {'issue': 'ipv6_stall', 'advertised':
    'link-local' | 'global', 'seconds': n, 'to': 'ipv4' | None}, or None for any other line."""
    if not line.startswith('[fallback] '):
        return None
    try:
        event = json.loads(line[len('[fallback] '):])
    except ValueError:
        return None
    return event if isinstance(event, dict) and event.get('issue') == 'ipv6_stall' else None


def upload_settings_refused(line):
    """dt_source's "[refused] {...}" line (consettings-161, GitHub #436): the PS5 asked for a console setting, so Console
    Settings is ticked in Data Transfer, and the source sent nothing for it and ended the transfer: {'issue':
    'console_settings_ticked', 'channel': 'data' | 'control', 'cmd': '0xb4', 'files': n}, or None for any other line."""
    if not line.startswith('[refused] '):
        return None
    try:
        event = json.loads(line[len('[refused] '):])
    except ValueError:
        return None
    return event if isinstance(event, dict) and event.get('issue') == 'console_settings_ticked' else None


# The PS5s that send back over IPv4 (config.json "sendIpv4": {hostId: {"at": epoch seconds, "worked": bool}}): set when
# the automatic IPv4 fallback was needed for that PS5, so its next send-back gives the IPv4 answer from the start.
# "worked": a data connection came over IPv4 since. Send over IPv4 switched off on the Send back step forgets it, and so
# does a send that gave the remembered IPv4 answer and got no data connection while it had never worked.
def ipv4_remembered(c):
    table = CFG.get('sendIpv4')
    rec = table.get((c or {}).get('hostId') or '') if isinstance(table, dict) else None
    return rec if isinstance(rec, dict) else None


def remember_ipv4(c, worked=False):
    host = (c or {}).get('hostId')
    if not host:
        return
    with LOCK:
        cur = dict(CFG.get('sendIpv4') or {}) if isinstance(CFG.get('sendIpv4'), dict) else {}
        old = cur.get(host) if isinstance(cur.get(host), dict) else {}
        cur[host] = {'at': old.get('at') or int(time.time()), 'worked': bool(worked or old.get('worked'))}
    try:
        save_config(sendIpv4=cur)
    except (Fail, OSError):
        CFG['sendIpv4'] = cur                  # a config.json that can't be written: remembered until Save Garage closes


def forget_ipv4(c):
    host = (c or {}).get('hostId')
    if not host or ipv4_remembered(c) is None:
        return False
    with LOCK:
        cur = {k: v for k, v in (CFG.get('sendIpv4') or {}).items() if k != host}
    try:
        save_config(sendIpv4=cur) if cur else save_config(remove=('sendIpv4',))
    except (Fail, OSError):
        CFG['sendIpv4'] = cur
    return True


# 1.57.0 (GitHub #286, v6answer-157): the PS5s that asked for the newer kind of answer (their data over IPv6) and what
# happened when the answer gave this computer's link-local IPv6 address (config.json "ipv6Answer": {hostId: {"at": epoch
# seconds, "linkLocal": "stalled" | "reached"}}). "stalled": no data connection came after a link-local answer, "reached":
# one did. A PS5 that stalled on link-local, on a computer with no global IPv6 address on the network it uses for that
# PS5, has no send-back path known to work (the IPv4 answer is turned down by such PS5s, #7: NW-102265-6), so the Send
# back step says so before the delete step (state.console.ipv6Path), while nothing on the PS5 has been deleted yet.
NO_GLOBAL_IPV6 = ('[compat] this computer has no global ipv6 address',
                  '[compat] wanted a global ipv6 data address but found none')


def ipv6_answer(c):
    table = CFG.get('ipv6Answer')
    rec = table.get((c or {}).get('hostId') or '') if isinstance(table, dict) else None
    return rec if isinstance(rec, dict) else None


def remember_ipv6_answer(c, link_local):
    """How this PS5's last link-local answer (the newer answer) went: 'stalled' (no data connection came) or 'reached'.
    A PS5 is written down when it stalls; 'reached' only updates one already there, so a PS5 that just works never adds
    anything to config.json. Written only when something changes."""
    host = (c or {}).get('hostId')
    if not host or link_local not in ('stalled', 'reached'):
        return
    with LOCK:
        cur = dict(CFG.get('ipv6Answer') or {}) if isinstance(CFG.get('ipv6Answer'), dict) else {}
        old = cur.get(host) if isinstance(cur.get(host), dict) else None
        if old is None and link_local == 'reached':
            return
        rec = dict(old or {'at': int(time.time())})
        rec['linkLocal'] = link_local
        if rec == old:
            return
        cur[host] = rec
    try:
        save_config(ipv6Answer=cur)
    except (Fail, OSError):
        CFG['ipv6Answer'] = cur                # a config.json that can't be written: remembered until Save Garage closes


GLOBAL_IPV6 = ipaddress.ip_network('2000::/3')   # global unicast; fc00::/7 (fd...) is local-only (#291)
_IPV6_SEEN = {}                                 # host -> (monotonic time, computer_ipv6's answer), for the state polls


def interface_addresses():
    """{adapter name: [IP address text]} for this computer, from psutil (or getifaddrs() on a phone, NETIFS). None when
    neither can be read: on Windows without psutil the transfer tool asks PowerShell, which is too slow for a state poll."""
    if NETIFS:
        try:
            import netifs
            return {name: [a.address for a in rows] for name, rows in netifs.addresses().items()}
        except (ImportError, OSError, AttributeError):
            pass
    try:
        import psutil
        import socket
        return {name: [a.address for a in rows if a.family in (socket.AF_INET, socket.AF_INET6)]
                for name, rows in psutil.net_if_addrs().items()}
    except (ImportError, OSError):
        return None


def computer_ipv6(host, ttl=15.0):
    """The IPv6 addresses this computer has on the network adapter it uses to reach the PS5 at host (an IPv4 address):
    {'adapter': name, 'global': a global IPv6 address (2000::/3, not a unique local fd... one) there, 'linkLocal': a link-local one there}, the
    same test the transfer tool makes before its answer (local_global_ipv6). None when it can't tell. Kept ttl seconds."""
    now = time.monotonic()
    hit = _IPV6_SEEN.get(host)
    if hit and now - hit[0] < ttl:
        return hit[1]
    out = None
    try:
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as r:
            r.connect((host, 1006))
            mine = ipaddress.ip_address(r.getsockname()[0])
        for name, rows in (interface_addresses() or {}).items():
            ips = []
            for text in rows:
                try:
                    ips.append(ipaddress.ip_address(str(text).split('%')[0]))
                except ValueError:
                    continue
            if mine not in ips:
                continue
            v6 = [a for a in ips if a.version == 6]
            out = {'adapter': str(name),       # global: 2000::/3 only, a unique local fd... address is not (#291)
                   'global': any(a in GLOBAL_IPV6 for a in v6),
                   'linkLocal': any(a.is_link_local for a in v6)}
            break
    except (OSError, ValueError, TypeError):
        out = None
    _IPV6_SEEN[host] = (now, out)
    return out


def ipv6_path(c):
    """state.console.ipv6Path: {'adapter': name} when this PS5 asked for the newer answer and stalled on this computer's
    link-local address, and this computer still has no global IPv6 address on the network it uses for the PS5. None
    otherwise, or when that can't be told."""
    rec = ipv6_answer(c)
    if not rec or rec.get('linkLocal') != 'stalled' or not (c or {}).get('host'):
        return None
    net = computer_ipv6(c['host'])
    if not net or net['global']:
        return None
    return {'adapter': net['adapter']}


def stall_detail(minutes, files, total, echo_done, catalogue):
    """upload_stalled's detail (GitHub #189): how long nothing came from the PS5, after what, and the files so far."""
    after = ('file %d of %d' % (files, total) if files else 'the speed check (echo done)' if echo_done
             else 'the transfer catalogue' if catalogue else 'the data connection opened')
    return 'nothing from the PS5 for %d min after %s; %d of %d files arrived' % (minutes, after, files, total)


def upload_lines(stream, deadline):
    """Read independent control/data notifications with a deadline only while draining a closed session."""
    events = queue.SimpleQueue()

    def pump():
        try:
            for line in stream:
                events.put(line)
        finally:
            events.put(None)

    threading.Thread(target=pump, daemon=True).start()
    while True:
        until = deadline()
        timeout = max(0., until - time.monotonic()) if until is not None else None
        try:
            line = events.get(timeout=timeout)
        except queue.Empty:
            return
        if line is None:
            return
        yield line


def b2_request_type(line):
    """If line is dt_source's "[data] body (8 bytes): ..." for a 0xB2 request, return its little-endian u32 file_type
    (1 = transfer catalogue metadata.db, 2 = save files, 3 = save file headers only); else None."""
    m = re.match(r'\[data\] body \(\d+ bytes\): ([0-9a-fA-F]{8,})$', line.strip())
    if not m:
        return None
    try:
        return struct.unpack_from('<I', bytes.fromhex(m[1][:8]), 0)[0]
    except (ValueError, struct.error):
        return None


def prepare_overwrite_upload(meta_db, manifest_path, now=None):
    """Experimental overwrite test: update the temporary upload catalogue and GFP5 file headers so the outgoing save
    carries a non-future timestamp strictly newer than the console's existing save, clears PS Plus cloud auto-sync
    flags, and assigns a fresh source device ID. Leaves the downloaded library's metadata.db and manifests untouched."""
    now_ts = int(time.time() if now is None else now)
    meta_db = Path(meta_db)
    manifest_path = Path(manifest_path)
    doc = json.loads(manifest_path.read_text('utf-8'))

    old_times = []
    db = sqlite3.connect(str(meta_db))
    try:
        for (ts,) in db.execute('SELECT last_modified_time FROM users_savedata_tbl'):
            if isinstance(ts, int) and savetimes.EARLIEST <= ts < savetimes.LATEST:
                old_times.append(ts)
    finally:
        db.close()

    for entry in doc.values():
        if not isinstance(entry, dict):
            continue
        for item in entry.get('files') or ():
            hdr_hex = item.get('header')
            if not isinstance(hdr_hex, str):
                continue
            try:
                hdr = bytes.fromhex(hdr_hex)
            except ValueError:
                continue
            if len(hdr) == savetimes.HEADER_SIZE and struct.unpack_from('<I', hdr, 0)[0] == savetimes.HEADER_MAGIC:
                t = struct.unpack_from('<Q', hdr, savetimes.HEADER_MTIME)[0]
                if savetimes.EARLIEST <= t < savetimes.LATEST:
                    old_times.append(t)

    old_max = max(old_times) if old_times else 0
    # Stay strictly newer than the console's save without jumping into the future (+3600 caused PS5 Data Transfer
    # to reject the catalogue on live hardware). Only step +1s past old_max if the PC clock trails the console's.
    new_ts = now_ts if now_ts > old_max else old_max + 1
    if new_ts >= savetimes.LATEST:
        new_ts = savetimes.LATEST - 1

    db = sqlite3.connect(str(meta_db))
    try:
        db.execute('PRAGMA journal_mode = DELETE')
        db.execute(
            'UPDATE users_savedata_tbl SET last_modified_time = ?, already_exists = 0, upload_setting = 0',
            (new_ts,),
        )
        db.execute('UPDATE user_info_tbl SET savedata_auto_upload = 0, savedata_auto_sync = 0')
        db.execute('UPDATE device_info_tbl SET device_id = ?', (secrets.token_hex(16),))
        db.commit()
    finally:
        db.close()

    updated_headers = 0
    for entry in doc.values():
        if not isinstance(entry, dict):
            continue
        for item in entry.get('files') or ():
            hdr_hex = item.get('header')
            if not isinstance(hdr_hex, str):
                continue
            try:
                hdr = bytearray.fromhex(hdr_hex)
            except ValueError:
                continue
            if len(hdr) != savetimes.HEADER_SIZE or struct.unpack_from('<I', hdr, 0)[0] != savetimes.HEADER_MAGIC:
                continue
            struct.pack_into('<Q', hdr, savetimes.HEADER_MTIME, new_ts)
            # Also advance adjacent stat timestamps (atime at 0xC0, ctime at 0xE0) only when they already hold a Unix time
            for off in (0xC0, 0xE0):
                t = struct.unpack_from('<Q', hdr, off)[0]
                if savetimes.EARLIEST <= t < savetimes.LATEST:
                    struct.pack_into('<Q', hdr, off, new_ts)
            item['header'] = hdr.hex()
            updated_headers += 1

    tmp = manifest_path.with_name(manifest_path.name + '.overwrite.tmp')
    tmp.write_text(json.dumps(doc, indent=2) + '\n', 'utf-8')
    os.replace(tmp, manifest_path)
    return old_max or None, new_ts, updated_headers
