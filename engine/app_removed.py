# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Saves taken out of a send-back: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_removed')), so its names are app.<name> and it uses app's globals.

# ---------------- a save taken out of the send-back (1.60.1, engine/removedsaves.py) ----------------
# Discord #support (flexstore., macOS, 12-13 Dec 2026): one save of seven crashed the game after a car edit, and every
# send-back, and every older download opened again, carried it back to the PS5. The PS5 takes a send-back only once its
# GTA VI save is deleted, so it then holds exactly the saves sent: a save left out here is gone from the PS5 after the
# send. Nothing of the download is changed (removedsaves.py says why); state.removedSaves lists what is out.
def split_removed(sess, slots, skipped):
    """(slots, skipped, removed) for a download being opened: the saves the player took out of its send-back
    (removedsaves.records) moved out of slots and skipped into removed, [{'file', 'removedAt', 'slot' or 'skip': the
    entry it came from}]. A record whose save isn't in the download is left alone."""
    recs = {r['file']: r for r in removedsaves.records(sess)}
    if not recs:
        return slots, skipped, []
    removed = []
    for kind, rows in (('slot', slots), ('skip', skipped)):
        for x in rows:
            if x.get('file') in recs:
                removed.append({'file': x['file'], 'removedAt': recs[x['file']].get('removedAt'), kind: x})
    out = {r['file'] for r in removed}
    removed.sort(key=lambda r: r['file'])
    return [x for x in slots if x.get('file') not in out], [x for x in skipped if x.get('file') not in out], removed


def removed_public(removed):
    """state.removedSaves for the page: [{'file', 'inner', 'subtitle', 'savedAt', 'removedAt', 'skipped'}]."""
    out = []
    for r in removed or []:
        x = r.get('slot') or r.get('skip') or {}
        out.append({'file': r['file'], 'inner': x.get('inner') or inner_name(r['file']), 'subtitle': x.get('subtitle') or '',
                    'savedAt': x.get('savedAt'), 'removedAt': r.get('removedAt'), 'skipped': 'skip' in r})
    return out


def _removal_open(selection_id):
    """The open download, for a removal or a put back: refused while a job runs, for a file opened on its own (no
    download), and for a page that shows something else (selection_changed). Call with LOCK held."""
    if JOB['status'] == 'running':
        raise Fail('busy')
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('user'):
        raise Fail('no_session')
    if selection_id != STATE.get('selectionId'):
        raise Fail('selection_changed')
    return Path(STATE['session'])


def remove_save(name, selection_id):
    """Take the manual save name out of the open download's send-back (POST /api/remove-save). Refused: the Autosave
    (remove_autosave), the last story save (remove_last_save), a name that isn't a save of the download (bad_slot)."""
    with LOCK:
        sess = _removal_open(selection_id)
        story = [x['file'] for x in STATE['slots']] + [x['file'] for x in STATE.get('skipped') or []]
        entry = any_slot(name) if isinstance(name, str) else None
        kind = 'slot' if entry else 'skip'
        entry = entry or next((x for x in STATE.get('skipped') or [] if x.get('file') == name), None)
        try:
            rec = removedsaves.remove(sess, name, story if entry else [],
                                      {'inner': (entry or {}).get('inner'), 'title': (entry or {}).get('subtitle'),
                                       'savedAt': (entry or {}).get('savedAt')})
        except removedsaves.Refused as e:
            raise Fail(e.code, e.detail)
        if kind == 'slot':
            STATE['slots'] = [x for x in STATE['slots'] if x is not entry]
            if entry.get('decrypt'):            # a decrypt of it ends unseen now: it comes back waiting to be decrypted
                entry = dict(waiting_slot(name), savedAt=entry.get('savedAt'))
        else:
            STATE['skipped'] = [x for x in STATE['skipped'] if x is not entry]
        STATE['removedSaves'] = sorted((STATE.get('removedSaves') or []) + [{'file': name, 'removedAt': rec['removedAt'],
                                                                              kind: entry}], key=lambda r: r['file'])
        STATE['readyToUpload'] = True           # the send-back now differs from what the PS5 has
        CACHE.clear()
    log('%s taken out of the send-back of this download (kept on this computer; Put it back undoes it).' % name)


def put_back_save(name, selection_id):
    """Put a save taken out of the open download's send-back back in (POST /api/put-back-save)."""
    with LOCK:
        sess = _removal_open(selection_id)
        r = next((x for x in STATE.get('removedSaves') or [] if x['file'] == name), None) if isinstance(name, str) else None
        if r is None:
            raise Fail('bad_slot')
        try:
            removedsaves.put_back(sess, name)
        except removedsaves.Refused as e:
            raise Fail(e.code, e.detail)
        STATE['removedSaves'] = [x for x in STATE['removedSaves'] if x is not r]
        if r.get('slot'):
            STATE['slots'] = sorted(STATE['slots'] + [r['slot']], key=lambda x: x['file'])
        elif r.get('skip'):
            STATE['skipped'] = sorted((STATE.get('skipped') or []) + [r['skip']], key=lambda x: x['file'])
        CACHE.clear()
    log('%s put back in the send-back of this download.' % name)


def send_assets(sess, lib, entry_id, up):
    """The transfer library job_upload sends from: lib, or without the saves taken out of the send-back
    (removedsaves.send_library, a copy at upload/send-lib)."""
    out = removedsaves.names(sess)
    if not out:
        return lib
    try:
        assets, left = removedsaves.send_library(lib, entry_id, out, Path(up) / 'send-lib')
    except removedsaves.Refused as e:
        raise Fail(e.code, e.detail)
    if left:
        log('Left out of this send-back, as you chose: %s. The PS5 gets the other saves; delete the GTA VI save on the '
            'PS5 first, as always, so the save left out isn\'t kept there.' % ', '.join(left))
    return assets


def restore_session(selected_session=None):
    """After a restart, pick up the latest download so the power button doesn't have to be pressed again, or the recovery
    made from one that was in use (active-recovery.txt). Reads local files only. That automatic restore skips what
    restorable() rules out: the player may have saved new progress since; a recovery's window starts when it was made.
    selected_session: a download ("YYYYMMDD-HHMMSS") or a recovery ("YYYYMMDD-HHMMSS/<id>") the player picked, opened
    whatever its age (the page warns about older and already sent downloads). True once a session is restored."""
    # statespeed-161: the folder names only; each one is looked into (is_dir, orig/) from the newest down, only until
    # one will do. Reading every download's folder here, under LOCK when a PS5 is chosen (_select_console), held up every
    # other request for seconds on a slow disk.
    sessions = sorted(p for p in (console_dir() / 'sessions').glob('*') if re.fullmatch(r'[0-9]{8}-[0-9]{6}', p.name))
    recovery = None
    automatic = not selected_session
    if selected_session and '/' in selected_session:
        recovery = resolve_recovery(selected_session, history_entry(selected_session))
        if not recovery:
            return
        selected_session = source_snapshot(recovery).name
    elif not selected_session:
        key = active_recovery()
        recovery = resolve_recovery(key, history_entry(key))
        if recovery and not restorable(recovery_made(recovery), source_snapshot(recovery)):
            recovery = None                     # too old, sent back or from a reused download: the latest download decides
        if recovery:
            selected_session = source_snapshot(recovery).name
    if selected_session:
        sessions = [s for s in sessions if s.name == selected_session]
    # 1.60.0 (nostory-160): the automatic restore takes only a download kept whole with a story save in it. A download
    # tried after the PS5's save was deleted (no GTA VI save there: no orig/, or no story save in it) was the newest
    # folder, so the restore after a restart picked it, found nothing, and the download with the player's edits stayed
    # closed.
    sess = next((p for p in reversed(sessions)
                 if (kept_download(p) and has_story_saves(p) if automatic else p.is_dir())), None)
    if sess is None:
        return
    try:
        made = time.mktime(time.strptime(sess.name, '%Y%m%d-%H%M%S'))
    except ValueError:
        return
    if automatic and not recovery and not restorable(made, sess):
        return
    if recovery:
        sess = recovery
    lib = sess / 'lib'
    db = sqlite3.connect((lib / 'Transfer-Metadata' / 'metadata.db').as_uri() + '?mode=ro', uri=True)
    try:
        rows = db.execute('SELECT id, path FROM dir_entry_info_tbl ORDER BY id').fetchall()
        names = {'%08x' % u: n or l or o for u, n, l, o in db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl')}
        titles = gtatitles.read(db)['titles']
    finally:
        db.close()
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in titles and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
            candidates.append((entry_id, parts[2], parts[-1]))
    selected = sess / 'download-entry.txt'
    if selected.is_file():
        picked = selected.read_text('utf-8').strip()
        candidates = [c for c in candidates if str(c[0]) == picked]
    elif len(candidates) > 1:
        return                                  # several accounts or GTA VI copies without download-entry.txt: never guess
    if not candidates:
        return
    entry_id, owner, title = candidates[0]
    slots, skipped = [], []
    for f in sorted((lib / 'Saves' / owner / title).glob('sdimg_*')):
        top = sess / 'dec' / f.name
        if SLOT_RE.fullmatch(f.name) and (not top.is_dir() or extracting(top)):
            slots.append(waiting_slot(f.name))  # not decrypted yet (or cut short, 1.57.0): when it is opened (1.56.0)
            continue
        if SLOT_RE.fullmatch(f.name) and top.is_dir():
            why = 'damaged' if damaged(f.name, top) else 'empty' if empty_copy(f.name, top) else None
            if not why:
                try:
                    s = read_slot(f.name, top)
                except Exception:
                    why = 'layout'
            if why:                             # left out when it was downloaded, as job_download does
                skipped.append(skipped_slot(sess, f.name, why))
                continue
            orig = sess / 'orig' / f.name
            pending = encrypt_pending_path(sess, f.name).is_file()     # edits saved, encrypted at the send-back (1.56.0)
            s['modified'] = pending or orig.is_file() and orig.read_bytes() != f.read_bytes()   # the transfer library already holds an edited save
            s['recovered'] = (sess / 'before-recovery' / f.name).is_file()
            s['modified'] |= s['recovered']
            if s['modified']:                   # the page's CE-100028-1 warning, after a restart too
                made_from = sess / 'mod' / f.name
                s['cloudRisk'] = False if pending else cloud_risk(f, made_from if made_from.is_dir() else top)
            if s['modified']:                   # edits saved before a restart, and what they changed
                s['applied'], s['changes'] = saved_edits(sess, f.name)
                s['editedAt'] = saved_edit_date(sess, f.name)
            slots.append(s)
    if not slots and not skipped and not automatic:
        # 1.60.0 (nostory-160): a download with no story save (one tried after the PS5's save was deleted) is not opened:
        # its Edit step said only "No story saves were found in this download", and Send back had nothing to send
        raise Fail('no_story_slot')
    if automatic and not any(not s.get('decrypt') for s in slots):
        return                                  # nothing decrypted: the Download step offers to decrypt it (_pending_decrypt)
    # 1.57.0: one the player picked from the list opens even with nothing decrypted yet (a download GarlicSaves couldn't
    # decrypt in an outage, listed since): its saves wait, and each is decrypted when it is opened, as after a download
    try:                                        # as job_download: a time param.sfo couldn't give, from the PS5's headers
        savetimes.fill_from_headers(slots + skipped, lib, entry_id)
    except Exception as exc:
        log('Could not read when the saves were written: %r' % exc)
    slots, skipped, removed = split_removed(sess, slots, skipped)     # 1.60.1: the saves the player took out of the send
    with LOCK:
        STATE.update(selectionId=secrets.token_hex(12), session=str(sess), user={'id': owner, 'name': names.get(owner.lower(), 'user')}, entryId=entry_id, title=title,
                     slots=slots, skipped=skipped, users=ps5_users(lib),
                     readyToUpload=any(s['modified'] for s in slots) or bool(removed),
                     fileCount=len(list((lib / 'Saves' / owner / title).glob('sdimg_*'))), reuseSummary=None,
                     titleCopy=title_copy(lib, title), removedSaves=removed)
    if selected_session:
        remember_recovery(recovery)
    log('restored session ' + sess.name)
    return True


# The transfer code waits 30 s for each set of keys from the relay (derive_with_oracle in vendor/poc/dt_ppr_client.py),
# so a derivation that hasn't answered by then has failed it. How long the PS5 itself waits in that handshake isn't
# known, so these waits stay as they are.
KEY_WAIT = 30
KEY_RETRY_WAIT = 5                      # seconds before the one automatic second try when the key service was too slow
# GitHub #253: while Save Garage waits in GarlicSaves' queue (G.holds()), the transfer code of a download or a pairing
# waits up to KEY_HOLD seconds for each set of keys (DT_ORACLE_WAIT), and a download stops waiting at once when the PS5
# closes its connection meanwhile. How long a PS5 keeps its side of the handshake open isn't known, so each try is held
# at most this long; when the PS5 gave up, the download tries again by itself (QUEUE_RETRY_WAITS apart, the last one on
# and on, or once GarlicSaves' rate limit is over) for as long as the queue-wait setting allows. Each new try is one new
# key job at GarlicSaves (a new handshake has new values), so they are spaced out.
KEY_HOLD = 120
QUEUE_RETRY_WAITS = (5, 15, 30, 60)


def key_wait():
    """Seconds the transfer code waits for one set of keys: KEY_HOLD while waiting in GarlicSaves' queue (at most the
    queue-wait limit), else KEY_WAIT. The key relay's `wait`, so keys that come within it aren't called late."""
    if not G.holds():
        return KEY_WAIT
    return max(KEY_WAIT, min(KEY_HOLD, G.hold_limit()))


def oracle_env():
    """The transfer code's environment for its key wait (vendor/poc/dt_ppr_client.py oracle_wait): set only while
    waiting in GarlicSaves' queue, so the send-back's transfer code, which the PS5 drives, waits as before."""
    return {'DT_ORACLE_WAIT': str(int(key_wait()))} if G.holds() else {}
# ... and when GarlicSaves rate limited a key request: until its Retry-After is over (60 s when it gave none), at most 75 s
KEY_LIMIT_WAIT, KEY_LIMIT_MAX = garlic.RATE_WINDOW, 75
# A key request GarlicSaves refused ends the download with the code for its reason. A refused invalid request has none:
# the transfer code's own error gives the code then.
KEY_REFUSED = {'key_disabled': 'key_disabled', 'rate_limited': 'key_rate_limited'}
LIMIT_CODES = ('key_rate_limited', 'garlic_rate_limited')     # the error codes of a rate limit GarlicSaves announced


def download_try(opts):
    """Run the download worker once. Returns what it reported, with the last stage it reached."""
    p = spawn(['dl_worker', json.dumps(opts)], env=oracle_env())
    r = {'entries': [], 'users': [], 'nosave': False, 'err': None, 'files': 0, 'chosen': None, 'stage': None}

    def at(s, **kw):
        r['stage'] = s; stage(s, **kw)
    at('connecting')
    for line in p.stdout:
        line = line.rstrip()
        if line.startswith('[file] saved'):
            r['files'] += 1
            with LOCK:
                JOB['progress'] = {'files': r['files']}
            log('saved file %d' % r['files']); continue
        try:
            ev = json.loads(line)
        except ValueError:
            if line and not line.startswith(('[ddp]', 'host-', 'device-', 'system-', '[file]')):   # [file] paths hold the PS5 user ID
                log(line)
            continue
        t = ev.get('type')
        if t == 'powerRequired':
            at('need_power', needPower=True)
        elif t == 'status' and ev.get('step') == 3:
            at('reading_list', needPower=False)
        elif t == 'status' and ev.get('step') == 4:
            at('downloading', needPower=False)
        elif t == 'entries':
            r['entries'], r['users'] = ev['entries'], ev.get('users') or []
        elif t == 'accounts':                   # several PS5 accounts or GTA VI copies have a save: ask which, then tell the worker
            CHOICE['owner'] = CHOICE['title'] = None; CHOICE['event'].clear()
            at('choose_account', accounts=ev.get('accounts') or [])
            while not CHOICE['event'].wait(0.5):
                if p.poll() is not None:        # cancelled or the worker died
                    break
            if p.poll() is not None or not CHOICE['owner']:
                raise Fail('download_failed', 'cancelled while choosing the account')
            p.stdin.write(json.dumps({'owner': CHOICE['owner'], 'title': CHOICE['title']}) + '\n'); p.stdin.flush()
            at('downloading', accounts=None)
        elif t == 'reused':
            r.setdefault('reusedEntries', []).append(ev['entryId'])
            r.setdefault('reuseDates', {})[ev['entryId']] = ev.get('sourceDate')
        elif t == 'owner':
            r['chosen'], r['chosenTitle'] = ev.get('owner'), ev.get('title')
        elif t == 'nosave':
            r['nosave'] = True
        elif t == 'error':
            r['err'] = ev.get('message')
        elif t == 'log':
            msg = ev.get('message') or ''
            log('Encrypted channel: open' if msg.startswith('Encrypted channel:') else msg)    # not the PS5's address: details get shared in bug reports
    p.wait()
    return r


def queue_retry(tries, held, code, refused, detail):
    """GitHub #253: a download try before the power prompt ended because GarlicSaves' key service kept it waiting (code
    key_timeout or key_rate_limited) while Save Garage waits in GarlicSaves' queue. The seconds until the next try
    (QUEUE_RETRY_WAITS by try, or until GarlicSaves' rate limit is over), with the page's waiting state set; Fail
    key_queue_cap once the next try would come after the queue-wait limit, counted from `held` (a time.monotonic())."""
    if code == 'key_rate_limited' and refused is not None:
        wait = refused.limit_left(KEY_LIMIT_WAIT) or KEY_LIMIT_WAIT
    else:
        wait = QUEUE_RETRY_WAITS[min(tries, len(QUEUE_RETRY_WAITS)) - 1]
    limit = G.hold_limit()
    waited = time.monotonic() - held
    if waited + wait > limit:
        log('Stopped waiting in GarlicSaves\' queue after %d min (the queue-wait setting)' % max(1, round(waited / 60)))
        raise Fail('key_queue_cap', "%s; waited %d min in GarlicSaves' queue, the most Save Garage is set to wait"
                   % (detail, max(1, round(limit / 60))))
    log('GarlicSaves is very busy: still waiting in its queue (%d min %d s so far), trying again in %d s'
        % (waited // 60, waited % 60, math.ceil(wait)))
    with LOCK:
        JOB['queueWait'] = {'since': held, 'tries': tries}
    stage('key_queue_wait')
    return wait


def download_error(err, reached, late, refused=None):
    """The error code for a failed download try. A key request GarlicSaves refused decides it (refused: that derivation's
    reason, see KEY_REFUSED): the transfer code can't go on without those keys. The PS5's own refusal of the power request
    is console_rejected, whatever its name says (1.56.0: result 0x12 is AUTH_TIMEOUT, the PS5's wait for its button; the
    page names each result from the detail). The PS5 closing the connection while the power prompt is up is power_closed
    (1.56.0: "EOFError: connection closed after 0/24 bytes", lllsicxzerlll): it went into rest mode or turned off, so a
    try straight away can't reach it and none is made. Otherwise a timeout while the power prompt is up is the power
    button's; any other timeout is the key service's when a derivation of this try gave the transfer code no keys in time
    (late), else the PS5's, which didn't answer."""
    if refused in KEY_REFUSED:
        return KEY_REFUSED[refused]
    m = err.lower()
    if 'rejected' in m:
        return 'console_rejected'
    if reached == 'need_power' and (m.startswith(('eoferror', 'connectionreseterror', 'connectionabortederror', 'brokenpipeerror'))
                                    or 'connection closed' in m):
        return 'power_closed'
    if 'timed out' not in m and 'timeout' not in m:
        return 'download_failed'
    if reached == 'need_power':
        return 'power_timeout'
    return 'key_timeout' if late else 'console_timeout'


def pause(seconds):
    """Wait before the automatic second try, with the seconds left in job.wait for the page. True when Cancel ended it."""
    end = time.monotonic() + seconds
    try:
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return False
            with LOCK:
                JOB['wait'] = math.ceil(left)
            if CANCEL.wait(min(1.0, left)):
                return True
    finally:
        with LOCK:
            JOB['wait'] = None


def chosen_entry(entries, owner, title):
    """The downloaded entry of the account and GTA VI copy the worker downloaded (issue #159: an account can have a save
    under two title IDs, and the first one isn't the one picked). Without a choice, only an unambiguous single entry."""
    if owner:
        found = [x for x in entries if x['owner'].lower() == owner.lower() and (not title or x['title'] == title)]
    else:
        found = list(entries)
    if len(found) != 1:
        raise Fail('download_failed', 'the chosen save is not in the download')
    return found[0]


def keep_originals(sess, imgs):
    """The download's backup, sess/orig: the files the PS5 sent, their hashes and sizes. Made whole in orig.part, then
    renamed (1.57.0): a download is listed and kept as a backup by its orig/ (kept_download), so a full drive must
    never leave one with half of a file in it."""
    part = sess / 'orig.part'
    if part.exists():
        shutil.rmtree(part)
    try:
        part.mkdir()
        for f in imgs:
            shutil.copyfile(f, part / f.name)
        (part / 'hashes.json').write_text(json.dumps({f.name: backup_digest(part / f.name) for f in imgs}), 'utf-8')
        (part / 'sizes.json').write_text(json.dumps({f.name: f.stat().st_size for f in imgs}), 'utf-8')
        part.rename(sess / 'orig')
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise


def job_download(reuse=False):
    c = STATE['console']
    if not STATE['paired']:
        raise Fail('not_paired')
    if not backend_reachable():
        raise Fail(unreachable_code())
    need_room('a download')
    timestamp = time.time()
    while True:
        sess = (console_dir() / 'sessions') / time.strftime('%Y%m%d-%H%M%S', time.localtime(timestamp))
        try:
            sess.mkdir(parents=True)
            break
        except FileExistsError:
            timestamp += 1
    lib = sess / 'lib'
    lib.mkdir()
    keys = relay()
    line_reserve('download')                   # the Save Garage line (off by default): a transfer turn first
    opts = {'oracleHost': '127.0.0.1', 'oraclePort': keys.port, 'clientHost': c['host'], 'output': str(lib), 'interface': '',
            'hostId': c['hostId'], 'systemVersion': c['firmware'], 'hardware': 0, 'approvalPrefixPath': str(prefix_path()),
            'waitForSelection': True, 'reuseDownloads': reuse, 'titles': GTA_TITLES}
    tries = 0
    held = TURN.get('since') if TURN.get('p') is not None else None   # GitHub #253: when this download first waited in
    while True:                                 # GarlicSaves' queue, or in the Save Garage line (the line's wait counts)
        first = tries == 0
        tries += 1
        t0 = time.monotonic()
        r = download_try(opts)
        if not r['err']:
            break
        coded = tool_os_fail(r['err'])          # the worker's drive filled up, or the data folder refused it (1.57.0)
        if coded is not None:
            raise coded
        tried = keys.derivations.since(t0)
        late = [d for d in tried if d.late(key_wait())]
        for d in late:                          # the worker stopped waiting for these: say so in the details
            line = d.report_unanswered()
            if line:
                log(line)
        refused = why = None; detail = r['err']
        for d in tried:                         # a key request GarlicSaves refused: the detail says why, not the closed connection it led to
            w = d.reason()
            if w in KEY_REFUSED:
                refused, why, detail = d, w, d.summary()
                break
        code = download_error(r['err'], r['stage'], late, why)
        # before the power prompt with nothing downloaded yet, one more try: 5 s later when the key service was too slow,
        # once the rate limit is over when GarlicSaves limited the requests. While waiting in GarlicSaves' queue (#253):
        # more tries, spaced out, until the queue-wait limit (queue_retry).
        early = r['stage'] == 'connecting' and not (r['files'] or r['entries'])
        again = first and early
        if G.holds() and early and code in ('key_timeout', 'key_rate_limited'):
            held = t0 if held is None else held
            wait = queue_retry(tries, held, code, refused, detail)
        elif again and code == 'key_timeout':
            log('The key service was slow, trying again')
            stage('key_retry')
            wait = KEY_RETRY_WAIT
        elif again and code == 'key_rate_limited' and (refused.limit_left(KEY_LIMIT_WAIT) or 0) <= KEY_LIMIT_MAX:
            left = refused.limit_left(KEY_LIMIT_WAIT)      # a longer limit (GarlicSaves can ask for an hour) ends the job at once
            wait = min(KEY_LIMIT_WAIT if left is None else left, KEY_LIMIT_MAX)
            log('GarlicSaves is limiting this sign-in (its own per-sign-in limit), trying again in %d s' % math.ceil(wait))
            stage('key_rate_wait')
        else:
            raise Fail(code, detail)
        if pause(wait):
            raise Fail('cancelled' if held is not None else code, detail)
    entries, users, chosen = r['entries'], r['users'], r['chosen']
    if r['nosave'] or not entries:
        raise Fail('no_gta_save')
    e = chosen_entry(entries, chosen, r.get('chosenTitle')); owner = e['owner']
    uname = next((u['name'] for u in users if u['id'].lower() == owner.lower()), 'user')
    save_dir = lib / 'Saves' / owner / e['title']
    imgs = transfer_files(save_dir) if save_dir.is_dir() else []        # no folder: the PS5 sent no file of the save
    if not imgs:
        raise Fail('download_failed', 'no files')
    keep_originals(sess, imgs)
    (sess / 'download-entry.txt').write_text(str(e['id']), 'utf-8')
    try:
        if e['id'] not in r.get('reusedEntries', []):
            slotreuse.remember_download(sess, e['id'], owner, e['title'])
        else:
            (sess / 'reused-from.txt').write_text(r['reuseDates'][e['id']], 'ascii')
    except (OSError, ValueError, KeyError, sqlite3.Error):
        log('This download has no reusable metadata snapshot.')
    _decrypt_download(sess, lib, e['id'], owner, uname, e['title'], imgs,
                      reuse_source=r.get('reuseDates', {}).get(e['id']),
                      local_group=e['id'] in r.get('reusedEntries', []))


def choose_account(owner, title=None):
    """Called when the user picks a PS5 account, and the GTA VI copy (title ID) when it has saves under several, during
    a download; unblocks job_download. title may be left out only when the account has one copy in job.accounts."""
    with LOCK:
        if JOB['status'] != 'running' or JOB['stage'] != 'choose_account':
            raise Fail('bad_request')
        if title is not None and not isinstance(title, str):
            raise Fail('bad_request')
        found = [a for a in JOB['accounts'] or [] if str(a.get('id')).lower() == str(owner or '').lower()
                 and (title is None or a.get('title') == title)]
        if len(found) != 1:
            raise Fail('bad_request')
        CHOICE['owner'], CHOICE['title'] = str(found[0]['id']), found[0].get('title')
    CHOICE['event'].set()


def patch_edits(body):
    """The edits of a /api/patch body (or one item of /api/patch-many) in the form savedit.apply takes; ValueError for a
    malformed one."""
    if not isinstance(body, dict):
        raise ValueError('edits must be an object')
    edits = {'money': body.get('money', body.get('changes')) or [], 'ammo': body.get('ammo') or [], 'stats': body.get('stats') or []}
    if not all(isinstance(v, list) for v in edits.values()):
        raise ValueError('edits must be lists')
    if any(isinstance(c, dict) and not isinstance(c.get('stacks', False), bool) for c in edits['money']):
        raise ValueError('stacks must be true or false')    # the bank's opt-in to its extra 85,000 stacks
    if any(isinstance(c, dict) and not isinstance(c.get('repair', False), bool) for c in edits['money']):
        raise ValueError('repair must be true or false')    # the BuckMe limit fix (issue #19)
    if body.get('completion'):
        c = body['completion']
        if not isinstance(c, dict):
            raise ValueError('completion must be an object')
        edits['completion'] = {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}
    if body.get('guns'):
        if not isinstance(body['guns'], dict):
            raise ValueError('guns must be an object')
        edits['guns'] = body['guns']
    if body.get('items'):
        if not isinstance(body['items'], dict):
            raise ValueError('items must be an object')
        edits['items'] = body['items']
    if body.get('removeItems'):                 # take out the shop cosmetics that break the hair/make-up/tattoo shops (items.remove)
        if not isinstance(body['removeItems'], dict):
            raise ValueError('removeItems must be an object')
        edits['removeItems'] = body['removeItems']
    if body.get('gunGear'):                     # items taken out from under a gun, or a gun reset (gungear.py, GitHub #199)
        if not isinstance(body['gunGear'], dict):
            raise ValueError('gunGear must be an object')
        edits['gunGear'] = body['gunGear']
    if body.get('removeClothing'):              # take owned garments back out of the wardrobe (removeclothes.py, issue #129)
        if not isinstance(body['removeClothing'], dict):
            raise ValueError('removeClothing must be an object')
        edits['removeClothing'] = body['removeClothing']
    if body.get('slotsCleanup'):                # bank rows the game never uses, taken out (invslots.py, 1.57.1, experimental)
        if not isinstance(body['slotsCleanup'], dict):
            raise ValueError('slotsCleanup must be an object')
        edits['slotsCleanup'] = body['slotsCleanup']
    if body.get('fixVariants') is not None:     # owned weapon variants made equippable (weaponunlocks.py)
        if body['fixVariants'] is not True and body['fixVariants'] is not False:
            raise ValueError('fixVariants must be true or false')
        if body['fixVariants']:
            edits['fixVariants'] = True
    if body.get('consumables'):                 # the Ammo tab's consumables, to the most a character carries (consumables.py)
        if not isinstance(body['consumables'], dict):
            raise ValueError('consumables must be an object')
        edits['consumables'] = body['consumables']
    if body.get('missingAmmo'):                 # missing ordinary ammo types, at a full load (ammo.py, experimental)
        if not isinstance(body['missingAmmo'], dict):
            raise ValueError('missingAmmo must be an object')
        edits['missingAmmo'] = body['missingAmmo']
    if body.get('outfits'):                     # the Wardrobe's saved outfits, into empty outfit slots (outfits.py, experimental)
        if not isinstance(body['outfits'], dict):
            raise ValueError('outfits must be an object')
        edits['outfits'] = body['outfits']
    if body.get('outfitEditor'):                # the Custom Outfit Editor's saved-outfit slots (outfiteditor.py, experimental)
        if not isinstance(body['outfitEditor'], dict):
            raise ValueError('outfitEditor must be an object')
        edits['outfitEditor'] = body['outfitEditor']
    if body.get('equip'):                       # equip/unequip an item by hash (equip.py, experimental)
        if not isinstance(body['equip'], dict):
            raise ValueError('equip must be an object')
        edits['equip'] = body['equip']
    if body.get('fixInventory'):                # a character's inventory repaired (invrepair.py, experimental)
        if not isinstance(body['fixInventory'], dict):
            raise ValueError('fixInventory must be an object')
        edits['fixInventory'] = body['fixInventory']
    if body.get('storyHair'):                   # Lucia's story hairstyle and colour (storyhair.py)
        if not isinstance(body['storyHair'], dict):
            raise ValueError('storyHair must be an object')
        edits['storyHair'] = body['storyHair']
    if body.get('tattoos'):                     # the parlours' tattoos, added or taken off (tattoos.py, 1.55.0)
        if not isinstance(body['tattoos'], dict):
            raise ValueError('tattoos must be an object')
        edits['tattoos'] = body['tattoos']
    if body.get('barber'):                      # the Barber: hair, colours, beards, brows and lashes (barber.py, experimental)
        if not isinstance(body['barber'], dict):
            raise ValueError('barber must be an object')
        edits['barber'] = body['barber']
    if body.get('charLooks'):                   # Character looks: another character's face, hair and body (charlooks.py, experimental)
        if not isinstance(body['charLooks'], dict):
            raise ValueError('charLooks must be an object')
        edits['charLooks'] = body['charLooks']
    if body.get('lookPiercings'):               # 1.62.0 (piercebuy, GitHub #400): every piercing out of the look records
        if not isinstance(body['lookPiercings'], dict):   # (lookrepair.apply_piercings, experimental)
            raise ValueError('lookPiercings must be an object')
        edits['lookPiercings'] = body['lookPiercings']
    if body.get('npcDress'):                    # clothes worn now over an NPC look (npcdress.py, 1.60.0, experimental)
        if not isinstance(body['npcDress'], dict):
            raise ValueError('npcDress must be an object')
        edits['npcDress'] = body['npcDress']
    if body.get('nails'):                       # the nail salon: keep one manicure/pedicure, or take them off (nails.py, experimental)
        if not isinstance(body['nails'], dict):
            raise ValueError('nails must be an object')
        edits['nails'] = body['nails']
    if body.get('mmChar'):                      # Character glitches (mmchar.py, expcodes' fork, experimental)
        if not isinstance(body['mmChar'], dict):
            raise ValueError('mmChar must be an object')
        edits['mmChar'] = body['mmChar']
    if body.get('garage'):                      # the Garage section's cars and properties (garage.py)
        if not isinstance(body['garage'], dict):
            raise ValueError('garage must be an object')
        edits['garage'] = body['garage']
    if body.get('raw'):
        if not isinstance(body['raw'], list):
            raise ValueError('raw must be a list')
        edits['raw'] = body['raw']
    if body.get('world'):
        if not isinstance(body['world'], dict):
            raise ValueError('world must be an object')
        edits['world'] = {k: body['world'][k] for k in WORLD_KEYS if body['world'].get(k) is not None}
    return edits


# Saves encrypted at the same time at the send-back (encrypt_pending). Each encrypt waits in GarlicSaves' queue, so one
# after the other several saves waited for the queue once per save; two at a time they wait about half as long. The
# backup service still gets one request at a time (garlic.FailoverGarlic's gate). The saves are still imported, and their
# outcome decided, in order. (1.51.0 to 1.55: "Save edits to all saves" encrypted them; 1.56.0: the send-back does.)
ENCRYPT_AT_ONCE = 2


def job_patch_many(items):
    """Several saves' edits in one job (issue #27). A save whose edits change nothing is passed over. An Autosave that
    would get too big (save_autosave_too_big) is passed over too: the other saves are still saved (1.51.0: a manual
    save's edits copied to the Autosave by Copy to other saves stopped "Save edits to all saves" before the manual save
    was saved). Any other refusal stops the job there, and the saves before it stay saved. 1.56.0: the edits are applied
    and kept, and each save's checks run (patch_finish); the saves are encrypted once, when they are sent back
    (encrypt_pending).

    1.57.0 (autosavebig-157; rkebk23, Discord, 1.56.0 on PS5: "2382144 bytes, at most 2080000 (save 2 of 2)"): when
    another save was saved, an Autosave passed over for its size no longer fails the job. It ends done, ready to send,
    with the Autosave in JOB['skipped'] ({'file', 'code', 'detail', 'size', 'limit'}) and the saves saved in
    JOB['saved']: nothing was written for the Autosave, its edits stay a draft on the page, and it is sent as it was
    (unedited, or with the edits saved to it before). The job's log says which saves were saved, which were passed over
    and why (the page's Show details). With no other save saved, the job still ends with the Autosave's refusal."""
    if len(items) == 1:                          # one save: as Save edits does it
        return _patch_one_of_many(items)
    done, local, too_big, failure = [], False, None, None

    def where(e, n, slot_file):
        return Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save %d of %d: %s)' % (n, len(items), slot_file),
                    e.part, e.field, slot_file, e.info)
    for n, (slot_file, edits) in enumerate(items, 1):
        stage('patching', slotFile=slot_file, slotIndex=n, slotCount=len(items))
        try:
            ready = patch_prepare(slot_file, edits)
            if ready is None:                    # kept on this computer (an encrypted-file session): saved already
                local = True
            else:
                patch_finish(ready)
        except Fail as e:
            if e.code == 'no_change':
                continue
            f = where(e, n, slot_file)
            if e.code == 'save_autosave_too_big':
                log('The Autosave would get too big, so its edits were not saved; the other saves go on.')
                too_big = f
                continue
            failure = f
            break
        done.append(slot_file)
    if local:
        xbox_sync()                              # Xbox cloud saves: the ones saved go into the download, once (1.53.0)
    if failure is not None:
        raise failure
    if too_big and not done:                     # slotCount stays: the page says the Autosave's part of several saves didn't fit
        stage('patching', slotFile=None, slotIndex=None)
        raise too_big
    if not done:
        raise Fail('no_change')
    if too_big:                                  # the others saved: done, the Autosave passed over (1.57.0)
        skipped = {'file': too_big.slot, 'code': too_big.code, 'detail': scrub(too_big.detail)[:300],
                   'size': too_big.info.get('size'), 'limit': too_big.info.get('limit', savedit.AUTOSAVE_MAX),
                   'before': too_big.info.get('before')}
        for f in done:
            log('Saved: %s' % f)
        log('Not saved: %s, %s (%s); its edits stay unsaved on the page, and it is sent without them'
            % (too_big.slot, too_big.code, too_big.detail))
        with LOCK:
            JOB.update(skipped=[skipped], saved=list(done))
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def _patch_one_of_many(items):
    """job_patch_many for one save: its edits applied and kept as Save edits does it."""
    (slot_file, edits), = items
    stage('patching', slotFile=slot_file, slotIndex=1, slotCount=1)
    try:
        ready = patch_prepare(slot_file, edits)
    except Fail as e:
        if e.code == 'no_change':
            raise Fail('no_change')
        raise Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save 1 of 1: %s)' % slot_file, e.part, e.field, slot_file, e.info)
    if ready is None:
        xbox_sync()
    else:
        try:
            patch_finish(ready)
        except Fail as e:
            raise Fail(e.code, (e.detail + ' ' if e.detail else '') + '(save 1 of 1: %s)' % slot_file, e.part, e.field, slot_file, e.info)
    stage('ready_to_upload', slotFile=None, slotIndex=None, slotCount=None)


def job_patch(slot_file, edits):
    """edits: what savedit.apply takes (money, ammo, stats, guns, items, consumables, outfits, garage, completion, world, raw), always applied
    to the original slot. An Autosave whose memory.dat would pass savedit.AUTOSAVE_MAX is refused (save_autosave_too_big),
    whatever the edits are."""
    ready = patch_prepare(slot_file, edits)
    if ready is None:
        xbox_sync()                              # an Xbox cloud save's edits: into its download now (1.53.0)
        return
    patch_finish(ready)
    stage('ready_to_upload')


def item_limit_groups(b, detail):
    """1.61.0 (qol_161 item 7; Discord, hvll: "my inv is full cause I added all weapon mods"): item_limit's detail
    (money.item_detail, 'lucia: 5492 in use, 400 to add, at most 5792') with the two groups that take most of a
    character's slots in the save as it was, '; clothing 3200, weapons 950' (invslots.status: weapons are the guns, their
    kits and parts), so the page names them and points to both ways out, not only to Remove owned clothing. The detail
    as it was when the inventory can't be read that way. Read only."""
    m = re.match(r'(lucia|jason): ', detail or '')
    if not m:
        return detail
    try:
        import invslots
        groups = (invslots.status(b).get(m.group(1)) or {}).get('groups')
    except Exception:                           # the refusal is said all the same, without the groups
        return detail
    if not groups:
        return detail
    return '%s; clothing %d, weapons %d' % (detail, groups.get('clothing', 0), groups.get('weapons', 0))


def patch_prepare(slot_file, edits):
    """A save's edits applied in its mod/ copy, ready to encrypt: {'slot', 'mod', 'edits', 'plog'}; None when the session
    keeps edits on this computer (an encrypted-file session: saved already, stage local_saved)."""
    sess = Path(STATE['session'])
    slot = slot_by_file(slot_file)
    if not slot:
        raise Fail('bad_slot')
    if (edits.get('completion') or {}).get('sidemissions') and not is_ps5_session():
        raise Fail('save_ps5_only', 'recording optional tasks is offered on PS5 saves only')
    need_room('saving the edits', EDIT_MIN_FREE)
    stage('patching')
    src = Path(slot['dir']) / slot['inner']
    orig = src.read_bytes()
    try:
        data, plog = savedit.apply(orig, edits)
    except money.SaveError as e:                     # its detail, when it has one, names the item it was about; a
        # bad_request's names the part of the edit and the field (savedit.named), its part goes to the page too
        detail = str(getattr(e, 'detail', '') or '')
        if str(e) == 'item_limit':
            detail = item_limit_groups(orig, detail)
        raise Fail('save_' + str(e), detail, getattr(e, 'part', None), getattr(e, 'field', None))
    for x in plog:                                   # picks left out (a saved outfit no longer offered): in the job's log too
        if x.get('skippedPicks'):
            log('Skipped: %s' % x['label'])
        if x.get('what') == 'charlooks' and x.get('note'):   # a look written without its render cache (1.58.0, looksfix)
            log_lines(str(x['note']))
    if not plog:
        raise Fail('no_change')
    if slot['file'] == savedit.AUTOSAVE_FILE and len(data) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB chives.dat; past this it may not fit a re-pack without compression.
        # 1.60.0: the zero bytes an edit that made it smaller kept from the original's length don't count, and aren't
        # written (savedit.autosave_trim); 'before' is the Autosave's own size, which may be over the limit already
        data = savedit.autosave_trim(data)
        if len(data) > savedit.AUTOSAVE_MAX:
            before = savedit.autosave_size(orig)
            raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(data), savedit.AUTOSAVE_MAX)
                       + (' (already %d before the edits)' % before if before > savedit.AUTOSAVE_MAX else ''),
                       slot=slot['file'], info={'size': len(data), 'limit': savedit.AUTOSAVE_MAX, 'before': before})
        log('The Autosave is written %d bytes long: it ends where its data does, without the zero bytes kept from its '
            'original length.' % len(data))
    if STATE.get('localEdit'):
        folder = sess / 'edited'
        folder.mkdir(exist_ok=True)
        tmp = folder / 'pending.tmp'
        # The editor can shrink a JSON section while preserving the old file length.
        # Export the meaningful bytes, then the zero bytes the game writes after them (money.jsav_padding; padding
        # only to 16 bytes left none when the JSON ended on a 16-byte boundary). The size guard above has measured
        # at least this much.
        data = money.repad(data)
        try:
            tmp.write_bytes(data)
            os.replace(tmp, folder / slot['inner'])
        except BaseException:                   # a full drive: the earlier edited file stays, never half of one
            tmp.unlink(missing_ok=True)
            raise
        with LOCK:
            slot.update(modified=True, applied=edits, changes=summarize(plog))
            enc_refresh()                       # an encrypted export made before this is out of date now
        stage('local_saved')
        return None
    mod = sess / 'mod' / Path(slot['dir']).name

    def fill(work):                              # the edited save in the copy, dated now, with the encrypt's checks
        (work / slot['inner']).write_bytes(data)
        when = date_edited(work, slot['file'])
        fresh_revision(work, slot['file'], when)
        prepare_encrypt(work, slot)
        return when
    # 1.57.0: made whole beside it (stage_folder), checks and all, and put in place with what the edits were only by
    # patch_finish (swap_in): a full drive or a check that fails leaves the earlier edits, their mark and the page's
    # list of changes as they were (issue #276)
    dated = stage_folder(slot['dir'], mod, fill)
    if slot['file'] == savedit.AUTOSAVE_FILE:            # 1.52.0: the one edit players lost; the page says it too
        log('This is the Autosave: start the game with Continue and load nothing else first, or the game autosaves over '
            'these edits. A manual save keeps them for sure.')
    return {'slot': slot, 'mod': mod, 'edits': edits, 'plog': plog, 'dated': dated}


def date_edited(mod, name):
    """1.52.0: an edited save sent back to the PS5 dated now (encsave.newer_chives on mod/chives.dat, the template whose
    header the encrypt copies: title, slot, time). Until 1.52.0 a send-back kept the time of the save it was made from, so
    the game took the edited save as older than any save it wrote after it: Continue loaded a newer, unedited save, and
    the game's next autosave went over an edited Autosave (presidentsdaughter, scaryie and others on 1.51.0: "changes
    aren't appearing", outfits and piercing removal). The encrypted-file export (encsave.build_workspace) and the
    VIctory export (platforms.newest) date an edited save the same way. Only the container's time and header checksum
    change; a chives.dat without a container that checks out is left as it is, and said in the log. Returns the new
    time, or None."""
    path = mod / 'chives.dat'
    try:
        out, when = encsave.newer_chives(path.read_bytes())
    except (OSError, encsave.EncSaveError) as e:
        log('Could not date the edited save %s now (%s); it keeps the time of the save it came from.'
            % (name, getattr(e, 'detail', None) or type(e).__name__))
        return None
    write_whole(path, out)
    log('Edited save %s dated %s, so the game lists it as the newest save.' % (name, savetimes.iso(when) or when))
    return when


def fresh_revision(mod, name, when):
    """1.58.0, Experimental, off unless SAVEGARAGE_FRESH_REVISION=1 (research cloudsize-158, GitHub #218 and #319): the
    edited save's param.sfo given a new SAVEDATA_REVISION, its PARAMS time when (date_edited's, else now) and its commit
    count one more, as a game save gives it (encsave.refresh_revision). Without it a send-back keeps the revision of the
    save it was made from with other contents, which may be why a PS Plus cloud copy made after it won't download back
    (CE-107174-0). Logged while it is on; nothing else changes. Returns refresh_revision's info, or None."""
    if not encsave.fresh_revision_on():
        return None
    try:
        info = encsave.refresh_revision(str(mod), when)
    except (OSError, encsave.EncSaveError) as e:
        log('Save revision of %s: kept as it was (%s).' % (name, getattr(e, 'detail', None) or type(e).__name__))
        return None
    log(encsave.revision_line(name, info))
    return info


ENCRYPT_PENDING = '.encrypt-pending'           # in a download's mod/: that save's edits wait to be encrypted (1.56.0)


def encrypt_pending_path(sess, name):
    """The mark of a save whose edited folder (mod/<file>) waits to be encrypted at the send-back (encrypt_pending)."""
    return sess / 'mod' / (name + ENCRYPT_PENDING)


def prepare_encrypt(mod, slot):
    """The checks and fixes an edited save's folder gets on this computer before it is encrypted, run as the edits are
    saved (1.56.0), so a folder the encrypt would refuse is said then and not at the send-back: room for the save packed
    (make_room) and its param.sfo declaring the image (normalize_allocation, which also checks the encrypt worker can
    rebuild it: encsave.check_cow, enc_cow_layout and enc_cow_size). This is before the Send back step says to delete
    the PS5 save. encrypt_slot does both again; a second time changes nothing. 1.57.0: run on the copy stage_folder
    makes, before it takes the earlier folder's place (issue #276)."""
    make_room(mod, slot['inner'], slot['file'])
    normalize_allocation(mod, slot['file'])


def saved_edit_files(sess, slot, edits, changes, edited_at):
    """What swap_in writes next to an edited save's folder: {path: text, or None for one to remove}."""
    mod = sess / 'mod'
    return {mod / (slot['file'] + SAVED_EDITS[0]): json.dumps(edits), mod / (slot['file'] + SAVED_EDITS[1]): json.dumps(changes),
            mod / (slot['file'] + SAVED_EDIT_DATE): edited_at or None}


def mark_encrypt(sess, slot):
    """Mark the save's edited folder as waiting to be encrypted at the send-back."""
    path = encrypt_pending_path(sess, slot['file'])
    path.parent.mkdir(exist_ok=True)
    write_whole(path, '1')


def patch_finish(ready):
    """Keep an edited save's edits and mark the save saved, its folder waiting to be encrypted when it is sent back
    (1.56.0: encrypt once, at send time; until then every Save edits encrypted the save there and then, a GarlicSaves job
    each time, however often the player saved while trying things out). The checks the encrypt needs ran on the folder
    patch_prepare staged (prepare_encrypt); 1.57.0: the folder, what the edits were and the mark go in together or not
    at all (swap_in, issue #276), and the page's list of changes follows only once they have."""
    sess, slot, edits = Path(STATE['session']), ready['slot'], ready['edits']
    changes = summarize(ready['plog'])
    edited_at = savetimes.iso(ready.get('dated'))
    swap_in(ready['mod'], saved_edit_files(sess, slot, edits, changes, edited_at), encrypt_pending_path(sess, slot['file']))
    with LOCK:
        slot['modified'] = True; slot['applied'] = edits; slot['changes'] = changes
        # the time the edited save now carries (date_edited), as the game's Load Game lists it: the Done screen names it
        slot['editedAt'] = edited_at
        slot['cloudRisk'] = False               # known once it is encrypted, at the send-back
        STATE['readyToUpload'] = True


LOCAL_PREVIOUS = {}
SAVED_AT = 'saved-at.txt'                       # in a decrypted-edits folder: when the PS5 wrote the save (open_decrypted)
# sendloop-162 (GitHub #444): in a decrypted-edits folder, the download on this computer the save came from, as
# "<console>/<date>" or "<console>/<date>/<recovery id>" (the keys of offline_backups and _resolve_offline_recovery)
FROM_DOWNLOAD = 'from-download.txt'
FROM_DOWNLOAD_RE = re.compile(r'([0-9a-fA-F]{12})/([0-9]{8}-[0-9]{6}(?:/[0-9a-f]{24})?)')
SESSION_FIELDS = ('session', 'slots', 'user', 'users', 'title', 'fileCount', 'selectionId',
                  'entryId', 'readyToUpload', 'skipped', 'reuseSummary', 'platform', 'encrypted', 'titleCopy', 'removedSaves',
                  'localFrom')


def local_from(key):
    """sendloop-162 (GitHub #444): state.localFrom for a file open on its own that is a save of a download kept on this
    computer: {'host': the PS5 it came from, 'session': what POST /api/open-history takes}, else None. With it the page
    sends the edited file back in that download (the Data Transfer copy, account and save folders a send-back needs are
    all kept in it), so a player whose PS5 save is deleted needn't download again, which would find nothing."""
    m = FROM_DOWNLOAD_RE.fullmatch(key) if isinstance(key, str) else None
    return {'host': m.group(1).upper(), 'session': m.group(2)} if m else None


def read_from_download(folder):
    """The download a file edited here came from (FROM_DOWNLOAD in its decrypted-edits folder), or None."""
    try:
        key = (Path(folder) / FROM_DOWNLOAD).read_text('ascii').strip()
    except (OSError, UnicodeError):
        return None
    return key if local_from(key) else None


def open_decrypted(filename, data, subtitle='', platform=None, saved_at=None, encrypted=None, in_job=False, note_key=None,
                   from_download=None):
    """Open a decrypted save on its own (localEdit). platform, for a save that came from another platform or with its
    container (docs/API.md, "Saves from other platforms"): {'info': what state.platform shows, 'container': the ASAV it
    came in or None, 'base': the profile zip it came from or None}; kept in the session's platform/ folder, so the
    edited save can go back the way it came. saved_at: when the PS5 wrote the save (savedAt), for one from a download
    on this computer; kept in saved-at.txt, so the list of saves edited here and opening one again have it too.
    encrypted: for a save opened from an encrypted PS5 image (docs/API.md, "Encrypted PS5 saves"), the folder that keeps
    what its export needs (enc_keep lays it out: the image, its whole decrypted folder and info.json); copied into the
    session's encrypted/ folder, and state.encrypted says what it is. in_job: called from the job that decrypted it, which
    is the job running then. note_key: the key of the save's own name and note (slotnotes.py) when the file is a save of
    a download, or a file edited here opened again, so its note follows it; else the file has a key of its own.
    from_download (sendloop-162): the download on this computer the save is from (FROM_DOWNLOAD's key), kept in the
    folder so opening the edited file again knows it too, and given to the page as state.localFrom."""
    if not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', filename):
        raise Fail('invalid_recovery_file')
    validate_recovery(data)
    opened = data
    if len(data) - len(data.rstrip(b'\0')) > 17:
        # more zero bytes after the JSON than the game writes (a GarlicSaves website decrypt): it goes on with the game's
        # own (money.repad); one the game wrote stays byte for byte as it is
        data = money.repad(data)
    name = 'sdimg_sce_sdmemory' if filename == 'memory.dat' else 'sdimg_SAVEDATA' + filename
    with LOCK:
        if (JOB['status'] == 'running' and not in_job) or STATE.get('localEdit'):
            raise Fail('busy')
        dest = DATA / 'decrypted-edits' / secrets.token_hex(12)
        folder = dest / 'dec' / name
        folder.mkdir(parents=True)
        (folder / filename).write_bytes(data)
        slotnotes.write_key_file(dest, note_key)
        came_from = local_from(from_download)
        if came_from:
            try:
                (dest / FROM_DOWNLOAD).write_text(from_download, 'ascii')
            except OSError:                     # the file is still sent the usual way, with one download first
                came_from = None
        slot = read_slot(name, folder, standalone=True)
        if subtitle:
            slot['subtitle'] = subtitle
        slot['savedAt'] = savetimes.checked(saved_at)
        if slot['savedAt']:
            try:
                (dest / SAVED_AT).write_text(slot['savedAt'], 'ascii')
            except OSError:                     # the list of edited saves goes without it
                pass
        public = platform_keep(dest, filename, opened, platform) if platform else None
        enc = None
        if encrypted is not None:
            shutil.copytree(encrypted, dest / ENC_DIR, ignore=shutil.ignore_patterns(*ENC_TRANSIENT))
            enc = enc_public(dest)
        LOCAL_PREVIOUS.update({key: STATE.get(key) for key in SESSION_FIELDS})
        STATE.update(localEdit=True, session=str(dest), slots=[slot], user=None, users=[], title=None, fileCount=1,
                     selectionId=secrets.token_hex(12), entryId=None, readyToUpload=False, skipped=[], reuseSummary=None,
                     platform=public, encrypted=enc, titleCopy=None, removedSaves=[], localFrom=came_from)
        CACHE.clear()


def kept_download(path):
    """Whether path is a download kept on this computer: a session folder (YYYYMMDD-HHMMSS) with its original saves
    (orig/, copied as soon as the PS5 sent them, before any decrypt). 1.57.0: its decrypted copies (dec/) are no longer
    needed to list it. Until then a download GarlicSaves couldn't decrypt (the GarlicSaves outage of December 2026) had
    its original on disk but was left out of every list, so players thought their saves were gone."""
    try:
        return (re.fullmatch(r'[0-9]{8}-[0-9]{6}', path.name) is not None and not path.is_symlink() and path.is_dir()
                and (path / 'orig').is_dir())
    except OSError:
        return False


def has_decrypted(path):
    """Whether a download has a decrypted copy of any of its saves (dec/sdimg_*), so its saves open as files."""
    try:
        return any(p.is_dir() for p in (path / 'dec').glob('sdimg_*'))
    except OSError:
        return False


def offline_backups():
    """Every download on this computer, from every PS5 and whichever pairing made it: {"<console>/<date>": folder},
    read across all of DATA/consoles/<hostId>/sessions. Needs no PS5 chosen, so it lists them before pairing and after a
    restart too."""
    sessions = {}
    for path in (DATA / 'consoles').glob('*/sessions/*'):
        device = path.parent.parent.name
        if re.fullmatch(r'[0-9a-fA-F]{12}', device) and kept_download(path):
            sessions[device + '/' + path.name] = path
    return sessions


def console_names():
    """{hostId in capitals: the PS5's name} for each console folder with a console.json (remember_console), so the
    lists can say which PS5 a download came from."""
    names = {}
    for path in (DATA / 'consoles').glob('*/console.json'):
        try:
            name = json.loads(path.read_text('utf-8')).get('name')
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(name, str) and name.strip() and re.fullmatch(r'[0-9a-fA-F]{12}', path.parent.name):
            names[path.parent.name.upper()] = name.strip()[:64]
    return names


def remember_console(c):
    """Keep the chosen PS5's name next to its downloads (DATA/consoles/<hostId>/console.json): only adds or updates that
    small file, never moves or removes anything."""
    try:
        folder = DATA / 'consoles' / c['hostId']
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'console.json').write_text(json.dumps({'hostId': c['hostId'], 'name': c.get('name') or ''}), 'utf-8')
    except (OSError, KeyError, TypeError):
        pass


def saves_folder():
    """Where the downloads are kept: DATA/consoles (on the Windows desktop app LOCALAPPDATA\\SaveGarage\\consoles), or
    the data folder itself before the first download."""
    root = DATA / 'consoles'
    return root if root.is_dir() else DATA


def downloads_listing(exclude=None):
    """The downloads offline_backups() finds, for the page: their ids, the ones sent back, the ones not decrypted yet,
    the copies recovered into them and each console's name. exclude: a hostId whose downloads are left out (the chosen
    PS5's, which /api/local-history lists by date)."""
    backups = offline_backups()
    if exclude:
        backups = {k: v for k, v in backups.items() if k.split('/')[0].upper() != exclude.upper()}
    ordered = sorted(backups, key=lambda key: (key.split('/')[1], key), reverse=True)
    recoveries = [{'id': key + '/' + copy.name, 'date': key.split('/')[1], 'created': int(recovery_made(copy))}
                  for key in ordered for copy in recovery_copies(backups[key])]
    return {'backups': ordered, 'recoveries': recoveries,
            'sent': [key.split('/')[1] for key in ordered if (backups[key] / 'uploaded').exists()],
            'sentIds': [key for key in ordered if (backups[key] / 'uploaded').exists()],
            'notDecrypted': [key for key in ordered if not has_decrypted(backups[key])],
            'consoles': console_names()}


def kept_folder(item):
    """The folder POST /api/local-open-folder opens: none given, where every download is kept (saves_folder); 'open',
    the download open now; else a download or recovered copy the lists offer ("<date>" or "<date>/<copy>" of the chosen
    PS5, "<console>/<date>" or "<console>/<date>/<copy>" of any); 'data', the data folder itself (1.57.0: the disk_full
    and data_folder_denied cards). bad_slot for anything else."""
    if item is None or item == '':
        return saves_folder()
    if item == 'data':
        return DATA
    if not isinstance(item, str):
        raise Fail('bad_slot')
    if item == 'open':
        if not STATE.get('session') or STATE.get('localEdit'):
            raise Fail('no_session')
        return source_snapshot(Path(STATE['session']))
    found = None
    if STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}', item):
        found = snapshot_history().get(item)
    elif STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', item):
        found = resolve_recovery(item, snapshot_history())
    elif re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}(?:/[0-9a-f]{24})?', item):
        found = _resolve_offline_session(item)
    if found is None:
        raise Fail('bad_slot')
    return found


# A host app that shows folders its own way (Save Garage for Android and for iPhone share them): a function taking the path, set by the
# host after import. None: the computer's file manager, below.
SHELL_OPEN = None


def open_folder(path):
    """Show a folder in the computer's file manager (Explorer, Finder, the desktop's own). On Linux the packaged app's
    opener gets the library path the app was started with, as open_browser does. open_folder_failed, with the folder as
    the detail so the page can say where it is, when it can't."""
    path = str(path)
    try:
        if SHELL_OPEN is not None:
            SHELL_OPEN(path)
            return
        opener = getattr(os, 'startfile', None)
        if opener is not None:
            opener(path)
            return
        env = dict(os.environ)
        if sys.platform.startswith('linux') and FROZEN:
            orig = env.get('LD_LIBRARY_PATH_ORIG')
            if orig:
                env['LD_LIBRARY_PATH'] = orig
            else:
                env.pop('LD_LIBRARY_PATH', None)
        subprocess.run(['open', path] if MAC else ['xdg-open', path], check=True, timeout=30, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        raise Fail('open_folder_failed', path) from e


def _resolve_offline_recovery(key):
    if not isinstance(key, str) or not re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', key):
        return None
    device, date, rec_id = key.split('/')
    base = offline_backups().get(device + '/' + date)
    return next((p for p in recovery_copies(base) if p.name == rec_id), None) if base else None


def _resolve_offline_session(key):
    if not isinstance(key, str):
        return None
    return offline_backups().get(key) or _resolve_offline_recovery(key)


def backup_saves(session):
    """A download's decrypted story saves: {file name (SARC0001, memory.dat): {'title', 'savedAt'}}, savedAt as
    job_download gives it (the save's param.sfo, else the download's headers), or None."""
    saves = {}
    for folder in sorted((session / 'dec').glob('sdimg_*')):
        if not re.fullmatch(r'sdimg_(?:SAVEDATASARC[0-9]{4}|sce_sdmemory)', folder.name):
            continue
        name = inner_name(folder.name)
        if not (folder / name).is_file():
            continue
        try:
            sfo = sfo_fields(folder / 'sce_sys/param.sfo')
        except (OSError, ValueError, IndexError, struct.error):
            sfo = {}
        title = sfo.get('SUBTITLE', '')
        saves[name] = {'file': folder.name, 'title': title if isinstance(title, str) else '',
                       'savedAt': savetimes.from_params(sfo.get('PARAMS'))}
    try:
        savetimes.fill_from_headers(list(saves.values()), session / 'lib', (session / 'download-entry.txt').read_text('utf-8').strip())
    except (OSError, ValueError):                # a download from before 1.37.0 names no entry: param.sfo's time only
        pass
    return {name: {'title': s['title'], 'savedAt': s['savedAt']} for name, s in saves.items()}


def kept_waiting(key, session):
    """retrydec-161: the story saves of the download key ("<console>/<date>", never a recovered copy) that aren't
    decrypted yet, {name (SARC0003, memory.dat): when the PS5 wrote it, from the download's headers, or None}; Open a
    save on this computer decrypts one there (POST /api/retry-decrypt with backup and name). {} when there are none."""
    if not isinstance(key, str) or not re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}', key):
        return {}
    p = _decrypt_left(session)
    if not p or not p['waiting']:
        return {}
    rows = [{'file': f.name, 'savedAt': None} for f in p['waiting']]
    try:
        savetimes.fill_from_headers(rows, session / 'lib', p['entryId'])
    except Exception as exc:                    # the names go without their times
        log('Could not read when the saves were written: %r' % exc)
    return {inner_name(r['file']): r['savedAt'] for r in rows}


def backup_slots(session):
    """A download's decrypted story saves: {file name: mission title}."""
    return {name: s['title'] for name, s in backup_saves(session).items()}


def local_edit_files():
    """The files edited on their own: {'id', 'name', 'modified', 'platform', 'savedAt', 'encrypted'}, platform being where
    a save opened from another platform came from (its platform/info.json), else None, savedAt when the PS5 wrote the
    save it was opened from (its saved-at.txt), else None, and encrypted whether it was opened from an encrypted PS5
    image, so it can be exported encrypted again (its encrypted/info.json). noteKey and note: the save's own name and
    note (slotnotes.py, 1.58.0)."""
    entries = []
    for f in (DATA / 'decrypted-edits').glob('*/edited/*'):
        if re.fullmatch(r'SARC[0-9]{4}|memory\.dat', f.name) and re.fullmatch('[0-9a-f]{24}', f.parents[1].name):
            try:
                source = json.loads((f.parents[1] / 'platform' / 'info.json').read_text('utf-8')).get('source')
            except (OSError, ValueError, AttributeError):
                source = None
            try:
                saved = savetimes.checked((f.parents[1] / SAVED_AT).read_text('ascii').strip())
            except (OSError, ValueError):
                saved = None
            key = file_note_key(f.parents[1], f.name)
            entries.append({'id': f.parents[1].name, 'name': f.name, 'modified': int(f.stat().st_mtime),
                            'platform': source if source in ('ps5', 'xbox', 'victory', 'whiplash', 'pcport', 'vodka') else None, 'savedAt': saved,
                            'encrypted': (f.parents[1] / ENC_DIR / 'info.json').is_file(),
                            'noteKey': key, 'note': note_store().get(key)})      # 1.58.0 (#306): its own name and note
    return sorted(entries, key=lambda e: e['modified'], reverse=True)


def close_decrypted(selection):
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        if not STATE.get('localEdit') or selection != STATE['selectionId']:
            raise Fail('selection_changed')
        if STATE.get('xboxCloudSession'):
            xbox_cloud().leave_editor()
            return
        STATE.update(LOCAL_PREVIOUS, localEdit=False)
        LOCAL_PREVIOUS.clear()
        STATE['selectionId'] = secrets.token_hex(12)
        CACHE.clear()


def _clear_session_fields(target):
    target.update(session=None, slots=[], skipped=[], readyToUpload=False, user=None, entryId=None,
                  title=None, fileCount=0, reuseSummary=None, selectionId=secrets.token_hex(12), titleCopy=None,
                  removedSaves=[])


def _inside(target, root):
    """Whether the folder target is safe to delete as something kept under root (DATA's decrypted-edits or consoles):
    neither it nor any folder between it and root is a symlink (or a Windows junction), and it resolves to a folder
    strictly inside root. A link planted anywhere on that path would otherwise send shutil.rmtree outside the data."""
    try:
        rel = target.relative_to(root)
        p = root
        for part in rel.parts:
            p = p / part
            if p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()):
                return False
        real, top = target.resolve(), root.resolve()
        return real != top and real.is_relative_to(top) and real.is_dir()
    except (OSError, ValueError):
        return False


def delete_local_item(kind, item_id):
    """POST /api/local-delete (pull request #88, NexusRisen; loopback only, as every /api/local- path is): delete from
    this computer a file edited on its own ('edited', its 24-hex id), a download ('download': "<date>" with a PS5
    chosen, "<console>/<date>" before one is) with its backups and the recovered copies in it, or one recovered copy
    ('recovery': "<date>/<copy>", or "<console>/<date>/<copy>"). The id must name an entry the lists offer
    (local_edit_files, snapshot_history, offline_backups, recovery_copies: fixed-pattern names, symlinks left out),
    and the folder must be inside DATA with no link on the way (_inside); else bad_slot. busy while a job runs. What
    was open from it is closed first (the state, the copy a file opened on its own returns to, active-recovery.txt).
    delete_failed when the folder can't be removed (a file in use on Windows): what was removed by then stays removed."""
    if kind not in ('edited', 'download', 'recovery') or not isinstance(item_id, str):
        raise Fail('bad_slot')
    with LOCK:
        if JOB['status'] == 'running':
            raise Fail('busy')
        device_dir = None
        if kind == 'edited':
            if not re.fullmatch(r'[0-9a-f]{24}', item_id) or not any(e['id'] == item_id for e in local_edit_files()):
                raise Fail('bad_slot')
            root = (DATA / 'decrypted-edits').resolve()
            target = DATA / 'decrypted-edits' / item_id
            if target.is_symlink() or not target.is_dir() or target.resolve().parent != root:
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if STATE.get('localEdit') and STATE.get('session') and Path(STATE['session']).resolve() == target_res:
                STATE.update(LOCAL_PREVIOUS, localEdit=False)
                LOCAL_PREVIOUS.clear()
                STATE['selectionId'] = secrets.token_hex(12)
                CACHE.clear()
        elif kind == 'download':
            target = None
            if STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}', item_id):
                target = snapshot_history().get(item_id)
                device_dir = console_dir()
            elif re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}', item_id):
                target = offline_backups().get(item_id)
                device_dir = target.parent.parent if target else None
            if target is None or target.is_symlink() or target.resolve().parent != (device_dir / 'sessions').resolve():
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if not STATE.get('localEdit') and STATE.get('session') and source_snapshot(Path(STATE['session'])).resolve() == target_res:
                _clear_session_fields(STATE)
                JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                           error=None, hint=None, log=[], accountSaid=False, needPower=False, accounts=None, wait=None)
                CACHE.clear()
            elif STATE.get('localEdit') and LOCAL_PREVIOUS.get('session') and source_snapshot(Path(LOCAL_PREVIOUS['session'])).resolve() == target_res:
                _clear_session_fields(LOCAL_PREVIOUS)
            ptr = device_dir / 'active-recovery.txt'
            try:
                if ptr.is_file() and ptr.read_text('ascii').strip().startswith(target.name + '/'):
                    ptr.unlink(missing_ok=True)
            except (OSError, UnicodeError):
                pass
        else:
            target = None
            if STATE.get('console') and re.fullmatch(r'[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', item_id):
                target = resolve_recovery(item_id, snapshot_history())
                device_dir = console_dir()
            elif re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}/[0-9a-f]{24}', item_id):
                target = _resolve_offline_recovery(item_id)
                device_dir = source_snapshot(target).parent.parent if target else None
            if target is None or target.is_symlink() or target.resolve().parent != (source_snapshot(target) / 'recoveries').resolve():
                raise Fail('bad_slot')
            if not _inside(target, DATA / ('decrypted-edits' if kind == 'edited' else 'consoles')):
                raise Fail('bad_slot')
            target_res = target.resolve()
            if not STATE.get('localEdit') and STATE.get('session') and Path(STATE['session']).resolve() == target_res:
                _clear_session_fields(STATE)
                JOB.update(id=JOB['id'] + 1, kind=None, stage=None, status='idle', progress=None,
                           error=None, hint=None, log=[], accountSaid=False, needPower=False, accounts=None, wait=None)
                CACHE.clear()
            elif STATE.get('localEdit') and LOCAL_PREVIOUS.get('session') and Path(LOCAL_PREVIOUS['session']).resolve() == target_res:
                _clear_session_fields(LOCAL_PREVIOUS)
            ptr = device_dir / 'active-recovery.txt'
            try:
                if ptr.is_file() and ptr.read_text('ascii').strip() == recovery_key(target):
                    ptr.unlink(missing_ok=True)
            except (OSError, UnicodeError):
                pass
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise Fail('delete_failed', str(exc)) from exc


def local_result(slot):
    output = Path(STATE['session']) / 'edited' / slot['inner']
    return output if output.exists() else Path(slot['dir']) / slot['inner']


def make_room(mod, inner, name=None):
    """mod/chives.dat with room for the edited save mod/<inner> packed (encsave.roomy_chives), so GarlicSaves packs it
    compressed, as the game does, rather than three times as big (an edited save then won't come back from PS Plus cloud
    storage, CE-100028-1). Done before the slot cache is asked, so its key covers the room. Anything unreadable leaves
    chives.dat as it is."""
    path = mod / 'chives.dat'
    try:
        chives, jsav = path.read_bytes(), (mod / inner).read_bytes()
        out, before, after = encsave.roomy_chives(chives, jsav, inner)
    except (OSError, ValueError, struct.error, xboxsave.XboxSaveError):
        return
    if out != chives:
        write_whole(path, out)
        log('Re-pack room: the save file of %s goes from %d to %d bytes.' % (name or mod.name, before, after))


def image_size_note(sess, name, out):
    """Log it when the encrypted image isn't the size of the one downloaded: that size is what the save's param.sfo
    declares (SAVEDATA_BLOCKS + SYSTEM_BLOCKS, 64 KiB each), and GarlicSaves has given back bigger ones (pull request
    #87). Nothing is refused here; the line is for support and the PS Plus cloud test (gta-main-50)."""
    try:
        want, got = (source_snapshot(sess) / 'orig' / name).stat().st_size, out.stat().st_size
    except OSError:
        return
    if got != want:
        log('Encrypted image size: %s is %d bytes, the downloaded image and its param.sfo say %d.' % (name, got, want))


def resign_allocation_check(top, probe):
    """The one re-signed copy decrypted again (top), against what its param.sfo declares (encsave.check_allocation). A
    re-sign can't change param.sfo, so a mismatch is only logged (the copy loads as the original did); the other copies
    are not decrypted, so they stay unchecked. Fail for a geometry that contradicts itself (enc_bad_layout)."""
    try:
        report = encsave.check_allocation(str(top))
    except encsave.EncSaveError as e:
        log('Image allocation of %s: refused (%s).' % (probe.name, e.detail))
        raise Fail(e.code, e.detail)
    log(encsave.allocation_line(probe.name, report))
    if report['status'] in ('ok', 'repair', 'mismatch'):
        declared = (report['savedata'] + report['system']) * encsave.PFS_BLOCK
        if probe.stat().st_size != declared:
            log('Image allocation of %s: the re-signed copy is %d bytes, its param.sfo declares %d; a PS Plus cloud copy '
                'of it may not download back (CE-100028-1).' % (probe.name, probe.stat().st_size, declared))


def normalize_allocation(mod, name):
    """mod's param.sfo made to declare the image it becomes when the mismatch is the known one (encsave.
    normalize_allocation, someasshole's CE-100028-1 finding): SAVEDATA_BLOCKS + SYSTEM_BLOCKS blocks of 64 KiB, the size
    chives.json gives the image. Done on the copy that is encrypted, before the slot cache is asked, so its key covers
    it. Any other mismatch is left as it is and only logged; Fail('enc_bad_layout') for a geometry that contradicts
    itself. Returns the report for allocation_warning."""
    try:
        report = encsave.normalize_allocation(str(mod))
    except encsave.EncSaveError as e:
        log('Image allocation of %s: refused (%s).' % (name, e.detail))
        raise Fail(e.code, e.detail)
    except (OSError, ValueError) as e:
        raise os_fail(e) or Fail('enc_bad_layout', '%s: %s' % (name, type(e).__name__))
    log(encsave.allocation_line(name, report))
    return report


def allocation_warning(path, report, name=None):
    """encsave.check_allocation_result for the encrypted image at path: None when it is the size its param.sfo declares
    (or the folder was unchecked), else the warning, logged when name is given. Fail('enc_bad_result') for an image that
    contradicts itself."""
    try:
        warning = encsave.check_allocation_result(str(path), report)
    except encsave.EncSaveError as e:
        if name:
            log('Image allocation of %s: the encrypted image is refused (%s).' % (name, e.detail))
        raise Fail(e.code, e.detail)
    if warning and name:
        log('Image allocation of %s: %s; sent as it is, but a PS Plus cloud copy of it may not download back '
            '(CE-100028-1).' % (name, warning))
    return warning


def cloud_risk(image, folder):
    """Whether the encrypted image (a send-back's) is not the size the param.sfo of the folder it was made from (its mod/
    copy, else dec/) declares: state.slots[].cloudRisk, for the page's warning after a restart too. False when it
    can't be told."""
    try:
        report = encsave.check_allocation(str(folder))
        return bool(encsave.check_allocation_result(str(image), report)) if report['status'] != 'repair' else False
    except (encsave.EncSaveError, OSError, ValueError):
        return False


def encrypt_and_import(sess, slot, mod):
    """Encrypt an edited save's folder (or reuse its cached image) and import it into the transfer; the image's path."""
    return import_slot(sess, slot, encrypt_slot(sess, slot, mod))


def crypto_kw(key, op, check=None, progress=True, report=None):
    """What a save job on W takes for the page (state.job.crypto[key]: which service is working on it, its place in
    GarlicSaves' queue or its ETA when GarlicSaves gives them, and since when) and, with GarlicSaves' backup, the check
    each service's result must pass before it is used (garlic.FailoverGarlic). progress False: nothing in the job's
    state (a decrypt in the background, request_decrypt); report, when given then, hears the same news instead
    (1.59.0: report(entry), entry as state.job.crypto[key] has it, without since), else only the check is passed."""
    since = time.time()
    if not progress and report is None:
        fn = getattr(getattr(W, op, None), '__func__', None)
        own = isinstance(W, garlic.FailoverGarlic) and fn is getattr(garlic.FailoverGarlic, op)
        return {'check': check} if own and check is not None else {}

    def tell(info):
        service = info.get('service') or 'garlic'
        fb = getattr(_garlic_side(), 'fallback', None)   # the save-crypto fallback (own console, backup, or the chain)
        if OWN is not None and service in ('backup', 'both') and fb is OWN:
            service = {'backup': 'worker', 'both': 'bothWorker'}[service]     # the user's own PS5 is GarlicSaves' fallback
        # when a fallback worked (service 'backup' or 'both'), name which off-device one, so the page can say it was
        # a community console in the pool and not the maintainer backup (state.job.crypto[key].by). The chain's
        # SERVICE is the member that worked; the own console isn't off-device (it was remapped to 'worker' above).
        by = getattr(fb, 'SERVICE', None) if service in ('backup', 'both') else None
        entry = {'op': op, 'service': service, 'by': by, 'status': info.get('status'),
                 'position': info.get('position'), 'eta': info.get('eta')}
        if info.get('back') and service in ('garlic', 'both'):
            entry['back'] = True                # 1.59.1: back at GarlicSaves, the backup service being busy
            if info.get('backWhy') in ('priority', 'workers'):
                entry['backWhy'] = info['backWhy']      # 1.60.0: for the account's Priority, or its workers online
        w = info.get('wait')
        if isinstance(w, dict) and w.get('why') in ('closed', 'limited'):
            # 1.59.4: waiting for GarlicSaves (its free queue closed, or its limit) with the backup service busy too
            entry['wait'] = {'why': w['why'], 'waiting': w['waiting'] if isinstance(w.get('waiting'), int) else None}
        again = info.get('backupIn')
        if isinstance(w, dict) and isinstance(again, int) and not isinstance(again, bool) and again >= 0:
            entry['backupIn'] = again           # 1.62.0: the busy backup is asked again in this many seconds
        if not progress:
            try:
                report(entry)
            except Exception:                   # what the page hears must never change the decrypt's outcome
                pass
            return
        with LOCK:
            if JOB.get('status') != 'running':
                return
            JOB.setdefault('crypto', {})[key] = dict(entry, since=since)
    kw = {}
    fn = getattr(getattr(W, op, None), '__func__', None)     # only W's own job methods take these (not a stand-in)
    if isinstance(W, garlic.FailoverGarlic) and fn is getattr(garlic.FailoverGarlic, op):
        kw['on_progress'] = tell
        if check is not None:
            kw['check'] = check
    elif isinstance(W, garlic.Garlic) and fn is getattr(garlic.Garlic, op):
        kw['on_progress'] = lambda info: tell(dict(info, service='garlic'))
    if progress or 'on_progress' in kw:         # a stand-in for W (tests, an older worker) says nothing in the background
        tell({'service': 'garlic', 'status': 'sending'})
    return kw


def crypto_end(key):
    with LOCK:
        (JOB.get('crypto') or {}).pop(key, None)


def encrypt_slot(sess, slot, mod, announce=True):
    """An edited save's folder -> its encrypted image, or the cached one when the same folder was encrypted for the same
    account before (slotreuse). {'path', 'reused', 'alloc', 'cache', 'mod'} for import_slot. announce: set the job's
    stage to encrypting (not while job_patch_many applies the next saves' edits meanwhile)."""
    make_room(mod, slot['inner'])

    alloc = normalize_allocation(mod, slot['file'])
    cache = slotreuse.scope(console_dir(), STATE['user']['id'], STATE['title'], slot['file'])
    try:
        saved = slotreuse.cached_image(cache, mod, slot['account'])
    except (OSError, ValueError):
        saved = None
    if saved:
        try:
            stale = allocation_warning(saved, alloc)
        except Fail:
            stale = True
        if stale:
            log('The packaged slot cached for %s is not the size its param.sfo declares; encrypting it again.' % slot['file'])
            saved = None
    if saved:
        slot['cloudRisk'] = False
        return {'path': Path(saved), 'reused': True, 'alloc': alloc, 'cache': cache, 'mod': mod}
    (sess / 'mod').mkdir(exist_ok=True)
    z = sess / 'mod' / (slot['file'] + '.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, ds, fs in os.walk(mod):
            ds.sort()
            for f in sorted(fs):
                fp = Path(root) / f
                zf.write(fp, fp.relative_to(mod.parent).as_posix())
    if announce:
        stage('encrypting')
    enc = sess / 'enc'; enc.mkdir(exist_ok=True)
    many = (JOB.get('slotCount') or 1) > 1
    try:
        out = W.encrypt(str(z), slot['account'], str(enc / slot['file']),
                        on_status=lambda s: log('encrypt%s: %s' % (' ' + slot['file'] if many else '', s)),
                        **crypto_kw(slot['file'], 'encrypt', check=lambda p: allocation_warning(p, alloc)))
    finally:
        crypto_end(slot['file'])
    image_size_note(sess, slot['file'], Path(out))
    slot['cloudRisk'] = bool(allocation_warning(out, alloc, slot['file']))
    return {'path': Path(out), 'reused': False, 'alloc': alloc, 'cache': cache, 'mod': mod}


def import_slot(sess, slot, enc):
    """Import encrypt_slot's image into the transfer (and remember a new one in the slot cache); its path."""
    stage('importing')
    run_tool(['poc.dt_local_saves', 'import', str(sess / 'lib'), str(STATE['entryId']), slot['file'], str(enc['path'])])
    if enc['reused']:
        log('Reused packaged slot ' + slot['file'])
        return enc['path']
    try:
        slotreuse.remember_pair(enc['cache'], enc['path'], enc['mod'], slot['account'])
    except (OSError, ValueError):
        log('Could not cache the packaged slot.')
    return enc['path']


def pending_encrypts(sess):
    """The saves of the open download whose saved edits wait to be encrypted (mark_encrypt), in file order."""
    return [s for s in ready_slots() if encrypt_pending_path(sess, s['file']).is_file()]


def encrypt_pending(sess):
    """1.56.0: encrypt once, at the send-back. Every save whose edits were saved since it was last encrypted (patch_finish,
    job_repack and job_recover mark it) is encrypted from its edited folder, or its cached image is used when the same
    folder was encrypted for the same account before (slotreuse), and imported into the transfer, as the send-back
    starts. ENCRYPT_AT_ONCE encrypts at a time; the saves are imported in order, and each one's mark goes as it is
    imported, so a send-back tried again after a failure doesn't encrypt those again. The first failure ends the job
    there, naming the save: the saves after it are not imported, and no new encrypt starts. A recovered save's image
    must be at most the bigger of its downloaded image and MAX_RECOVERY (recovery_import_failed), as job_recover checked
    until 1.56.0. Returns how many saves were encrypted."""
    todo = pending_encrypts(sess)
    if not todo:
        return 0
    results = [None] * len(todo)
    ended = [threading.Event() for _ in todo]
    at, lock = {'next': 0, 'stop': False}, threading.Lock()

    def worker():
        while True:
            with lock:
                if at['stop'] or at['next'] >= len(todo):
                    return
                i = at['next']
                at['next'] += 1
            try:
                slot = todo[i]
                results[i] = ('ok', encrypt_slot(sess, slot, sess / 'mod' / Path(slot['dir']).name, announce=False))
            except BaseException as e:          # noqa: B036 - raised in the job's own thread below
                results[i] = ('err', e)
                with lock:
                    at['stop'] = True           # no new encrypt starts after one failed
            finally:
                ended[i].set()

    def step(name, i):
        kw = {'slotFile': todo[i]['file']}
        if len(todo) > 1:
            kw.update(slotIndex=i + 1, slotCount=len(todo))
        stage(name, **kw)
    step('encrypting', 0)
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(min(ENCRYPT_AT_ONCE, len(todo)))]
    for t in threads:
        t.start()
    try:
        for i, slot in enumerate(todo):
            while not ended[i].wait(0.2):
                if not any(t.is_alive() for t in threads):
                    break
            kind, val = results[i] or ('err', None)
            if kind == 'err':
                if isinstance(val, Fail):
                    raise Fail(val.code, (val.detail + ' ' if val.detail else '') + '(%s)' % slot['file'],
                               val.part, val.field, slot['file'])
                raise val if val is not None else Fail('internal', 'the encrypt of %s did not run' % slot['file'])
            step('importing', i)
            if slot.get('recovered'):
                most = max((sess / 'orig' / slot['file']).stat().st_size, MAX_RECOVERY)
                size = Path(val['path']).stat().st_size
                if not 0 < size <= most:
                    log('recovery import rejected: encrypted image size %d out of range (max %d)' % (size, most))
                    raise Fail('recovery_import_failed')
            import_slot(sess, slot, val)
            encrypt_pending_path(sess, slot['file']).unlink(missing_ok=True)
            if i + 1 < len(todo):
                step('encrypting', i + 1)
    finally:
        with lock:
            at['stop'] = True
        for t in threads:                       # an encrypt still running ends (or is cancelled) before the job does
            t.join()
    return len(todo)
