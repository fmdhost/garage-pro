# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Decrypt on demand: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_decrypt')), so its names are app.<name> and it uses app's globals.

# ---------------- decrypt on demand (1.56.0) ----------------
# A save of the open download that isn't decrypted yet (state.slots[].decrypt) is decrypted in the background when the
# player opens it (POST /api/decrypt-slot) or, for one save right after a download, when they are likely to (prefetch).
# Not a job: the page goes on working, and saves already decrypted can be edited and saved meanwhile. At most
# DECRYPT_AT_ONCE at a time, so a player clicking through the list never has more than that waiting at GarlicSaves; a
# save the player opened goes before a prefetch.
DECRYPT_AT_ONCE = 2
# queue: decrypt items waiting, running: those at work. moved: {download: the recovery copy made of it} (job_recover,
# 1.57.0, GitHub #279), so a decrypt asked for the download ends in the copy.
DECRYPTS = {'queue': [], 'workers': 0, 'running': [], 'moved': {}}
DECRYPT_STALE = 25 * 60                 # seconds a save may wait or run before Try again (past a save job's 20 minutes)


def decrypt_error(e, t0=None):
    """{'code', 'detail'} for a background decrypt that failed, the codes a job ends with for the same error (start_job),
    and 'until' for a GarlicSaves rate limit."""
    info = {}
    if not isinstance(e, Fail) and os_fail(e) is not None:     # a full drive, the data folder refused (os_fail)
        e = os_fail(e)
    elif not isinstance(e, (Fail, garlic.GarlicError, garlic.Cancelled)) and path_fail(e) is not None:
        e = path_fail(e)                                        # a folder that isn't there, a path too long (path_fail)
    if isinstance(e, Fail):
        code, detail, info = e.code, e.detail, e.info
    elif isinstance(e, garlic.NotSignedIn):
        code, detail = 'not_signed_in', ''
    elif isinstance(e, garlic.Cancelled):
        code, detail = 'cancelled', ''
    elif isinstance(e, garlic.GarlicRefused):
        code, detail = GARLIC_REFUSED.get(e.reason, 'internal'), str(e)
    elif isinstance(e, garlic.ResultPending):
        code, detail = 'garlic_result_pending', str(e)
    elif isinstance(e, garlic.FrontDown):
        code, detail = 'backup_unreachable', str(e)
    elif isinstance(e, garlic.QueueWaitOver):
        code, detail = 'garlic_queue_cap', str(e)
    elif isinstance(e, (garlic.Unavailable, garlic.JobTimedOut)):
        code, detail = 'garlic_unavailable', str(e)
    elif isinstance(e, garlic.Redirected):
        code, detail = 'garlic_redirected', str(e)
    elif isinstance(e, garlic.NetworkError):
        code, detail = 'tls_revocation_check' if garlic.revocation_error(e) else 'garlic_unreachable', str(e)
    elif isinstance(e, garlic.JobFailed):
        code, detail = job_failed_code(e) or 'internal', str(e)
    else:
        code, detail = 'internal', repr(e)
    if t0 is not None and code not in CLOCK_KEEPS and garlic.clock_refused_since(t0) is not None:
        code, detail = 'backup_clock', str(garlic.clock_refused_since(t0))
    out = {'code': code, 'detail': scrub(str(detail))[:300]}
    if code in KEPT_CODES and kept_info(e):     # 1.59.1: GarlicSaves still has the job; Try again checks it first
        out['kept'] = True
    if code == 'disk_full':
        out.update({k: info[k] for k in ('free', 'need') if k in info})
    if code == 'data_path_missing':
        out.update({k: info[k] for k in PATH_INFO if k in info})
    if code in LIMIT_CODES and G.limited():
        out['until'] = round(time.time() + G.limit_left())
    return out


def _moved_to(session):
    """The session a decrypt asked for `session` now belongs to: the recovery copy job_recover made of it (DECRYPTS'
    'moved', 1.57.0, GitHub #279), and so on, else the session itself. Under LOCK."""
    seen = set()
    while session in DECRYPTS['moved'] and session not in seen:
        seen.add(session)
        session = DECRYPTS['moved'][session]
    return session


def _item_slot(item):
    """The save of the open download that the decrypt item is for, or None: another download is open now, or the save
    was asked for again since (its decryptRun is another item's). Under LOCK."""
    if not STATE.get('session') or STATE.get('localEdit') or _moved_to(item['session']) != STATE['session']:
        return None
    slot = any_slot(item['file'])
    return slot if slot is not None and slot.get('decryptRun') == item['id'] else None


def _decrypt_live(slot):
    """A queued or running save has a decrypt item waiting or at work for it (1.57.0, GitHub #279). Under LOCK."""
    run = slot.get('decryptRun')
    return any(it['id'] == run and _moved_to(it['session']) == STATE.get('session')
               for it in DECRYPTS['queue'] + DECRYPTS['running'])


def decrypt_stale(slot):
    """A save shown as being decrypted that has made no progress for a long time (1.57.0, GitHub #279): nothing is
    waiting or at work for it, or it has waited or run for DECRYPT_STALE. The page offers Try again for it. Under LOCK."""
    if slot.get('decrypt') not in ('queued', 'running'):
        return False
    return not _decrypt_live(slot) or time.monotonic() - slot.get('decryptSince', time.monotonic()) > DECRYPT_STALE


# 1.59.0: what a save shown as being decrypted is at, in plain words on the page (state.slots[].decryptInfo, docs/API.md),
# instead of "Decrypting this save…" alone. slot['decryptInfo'] (internal) is what the decrypt last said (decrypt_note),
# slot['decryptAsked'] since when the page has shown it decrypting; decrypt_info makes the page's view of both.
def decrypt_note(info, news):
    """Fold one piece of news from a decrypt in the background into its slot's decryptInfo (under LOCK): a try starting
    ({'try', 'tries'}: load_slot, a damaged copy asked for again), the copy being read ({'stage': 'opening'}), or which
    service has it and how far it got (crypto_kw's entry: service, by, status, position). Its stage is one of
    'sending' (to GarlicSaves), 'queue' (in GarlicSaves' queue, position when it gives one), 'limited' (the sign-in's
    rate limit), 'working' (a GarlicSaves worker has it), 'both' (the backup service tries too, alongside GarlicSaves),
    'fallback' (the backup service, after GarlicSaves had it and couldn't), 'backup' (the backup service alone,
    GarlicSaves never had it), 'back' (1.59.1: the backup service was busy, so GarlicSaves has it again, the backup
    still trying; 1.60.0: 'backPrio' when that was for the account's Priority, 'backWorkers' for its workers online), 'worker' / 'bothWorker' (the user's own PS5, alone or alongside GarlicSaves), 'opening', and (1.59.4) 'waitClosed' / 'waitLimited':
    waiting for GarlicSaves' free queue to reopen (waiting: how many wait in it, when its stats say) or its limit to pass,
    with the backup service busy too, both tried. 'garlic' is True once GarlicSaves itself had the save (the first 'sending' is Save Garage's own)."""
    if 'try' in news:
        info.update(attempt=news['try'], tries=news.get('tries'), stage=None, position=None, pool=False,
                    garlic=False if news['try'] == 1 else info.get('garlic', False), said=False)
        return
    if news.get('stage') == 'opening':
        info.update(stage='opening', position=None)
        return
    service, status = news.get('service') or 'garlic', news.get('status')
    if service in ('both', 'bothWorker') or (service == 'garlic' and info.get('said')):
        info['garlic'] = True
    info['said'] = True                         # crypto_kw's first word ('sending') is Save Garage's, not GarlicSaves'
    if service == 'garlic' and status is None:  # no word from GarlicSaves yet (the race's first look): as it was
        stage = info.get('stage') if info.get('stage') in ('sending', 'queue', 'limited', 'working') else 'sending'
    elif service == 'garlic':
        stage = ('sending' if status == 'sending' else 'limited' if status == 'limited'
                 else 'queue' if status in ('queued', 'pending') else 'working')
    elif service == 'backup':
        stage = 'fallback' if info.get('garlic') else 'backup'
    else:
        stage = service if service in ('both', 'worker', 'bothWorker') else 'working'
    if news.get('back') and service in ('garlic', 'both'):
        # 1.60.0: 'backPrio' when it was for the account's Priority, 'backWorkers' for GarlicSaves' workers being online
        stage = {'priority': 'backPrio', 'workers': 'backWorkers'}.get(news.get('backWhy'), 'back')
    wait = news.get('wait') if isinstance(news.get('wait'), dict) else None
    if wait is not None and wait.get('why') in ('closed', 'limited'):
        # 1.59.4: waiting for GarlicSaves' free queue to reopen (or its limit to pass), the backup service busy too
        stage = 'waitClosed' if wait['why'] == 'closed' else 'waitLimited'
    pos = info.get('position') if service == 'garlic' and status is None else news.get('position')
    info.update(stage=stage, position=pos if stage == 'queue' and isinstance(pos, int) and pos > 0 else None,
                pool=bool(news.get('by')) and 'pool' in str(news.get('by')),
                waiting=wait.get('waiting') if wait is not None and isinstance(wait.get('waiting'), int) else None)


def decrypt_info(slot, now=None):
    """The page's view of a save being decrypted in the background (state.slots[].decryptInfo, 1.59.0), or None when it
    isn't: {stage, position, pool, try, tries, waited, garlic}, and (1.59.4) in a free wait 'waiting', the free queue's
    count. stage: 'turn' (queued behind the saves being decrypted, at most DECRYPT_AT_ONCE at a time), 'hold' (queued
    while a recovery copies the download), else decrypt_note's, or None when the decrypt hasn't said yet. waited: whole seconds since the page has shown it decrypting. Under LOCK."""
    state = slot.get('decrypt')
    if state not in ('queued', 'running'):
        return None
    info = slot.get('decryptInfo') or {}
    now = time.monotonic() if now is None else now
    asked = slot.get('decryptAsked')
    if state == 'queued':
        hold = JOB.get('kind') == 'recover' and JOB.get('status') == 'running'
        stage, pos, pool = ('hold' if hold else 'turn'), None, False
    else:
        stage, pos, pool = info.get('stage'), info.get('position'), bool(info.get('pool'))
    return {'stage': stage, 'position': pos, 'pool': pool, 'try': info.get('attempt') or 1,
            'tries': info.get('tries') or DECRYPT_TRIES, 'garlic': bool(info.get('garlic')),
            'waited': max(0, int(now - asked)) if asked is not None else None,
            **({'waiting': info.get('waiting')} if state == 'running' and stage in ('waitClosed', 'waitLimited') else {})}


def _decrypt_done(slot):
    """A save no longer being decrypted (failed): its decrypt's news goes. Under LOCK."""
    slot.pop('decryptInfo', None)
    slot.pop('decryptAsked', None)


def _queue_decrypt(slot, prefetch, front=None):
    """Put a decrypt item for the save `slot` of the open download in the queue and mark the save queued. Under LOCK."""
    user = STATE.get('user') or {}
    item = {'id': secrets.token_hex(8), 'session': STATE['session'], 'file': slot['file'], 'owner': user.get('id'),
            'title': STATE.get('title'), 'console': str(console_dir()), 'entry': STATE.get('entryId'), 'prefetch': prefetch}
    if slot.get('decrypt') not in ('queued', 'running') or 'decryptAsked' not in slot:
        slot['decryptAsked'] = time.monotonic()     # since when the page has shown it decrypting (decrypt_info)
    slot.update(decrypt='queued', decryptRun=item['id'], decryptSince=time.monotonic(), decryptInfo={})
    slot.pop('decryptError', None)
    if prefetch and not front:
        DECRYPTS['queue'].append(item)
    else:
        DECRYPTS['queue'].insert(0, item)
    return item


def request_decrypt(name, prefetch=False, retry=False):
    """Decrypt the waiting save `name` of the open download in the background: the player opened it, or prefetch, they
    are likely to. It reads decrypt 'queued', then 'running', and becomes a save like any other once it is decrypted;
    one that can't be read moves to state.skipped like any save left out of a download; any other problem (GarlicSaves
    down or limiting, the sign-in) leaves it 'failed' with decryptError, to be asked for again. A save already queued
    that the player opens goes to the front. True when it is queued (or was already), False when there is nothing to
    decrypt (no such save waiting in the open download).
    1.57.0 (GitHub #279): a save shown as queued or running that nothing is waiting or at work for any more is queued
    again; retry (the page's Try again) also queues again one stuck for DECRYPT_STALE (decrypt_stale), beside the
    decrypt that hangs, whose outcome is then dropped."""
    with LOCK:
        slot = any_slot(name) if STATE.get('session') and not STATE.get('localEdit') else None
        state = slot.get('decrypt') if slot else None
        extra = False
        if state in ('queued', 'running') and _decrypt_live(slot):
            if not (retry and decrypt_stale(slot)):
                if state == 'queued' and not prefetch:
                    q = DECRYPTS['queue']
                    i = next((k for k, it in enumerate(q) if it['id'] == slot.get('decryptRun')), None)
                    if i:
                        q.insert(0, q.pop(i))
                return True
            extra = True                        # the workers may all hang: one more for this save
        elif state not in ('waiting', 'failed', 'queued', 'running'):
            return False
        _queue_decrypt(slot, prefetch, front=extra)
        start = extra or DECRYPTS['workers'] < DECRYPT_AT_ONCE
        if start:
            DECRYPTS['workers'] += 1
    if start:
        threading.Thread(target=_decrypt_worker, daemon=True).start()
    return True


def requeue_lost_decrypts():
    """Queue again each save of the open download shown as queued or running that nothing is waiting or at work for
    (1.57.0, GitHub #279: it read 'Decrypting this save…' for good). public_state calls it, so it takes a second."""
    with LOCK:
        if not STATE.get('session') or STATE.get('localEdit'):
            return
        lost = [s['file'] for s in STATE.get('slots') or []
                if s.get('decrypt') in ('queued', 'running') and not _decrypt_live(s)]
    for name in lost:
        log('%s: shown as being decrypted with nothing at work for it; asking for it again' % name)
        request_decrypt(name)


def decrypts_idle(timeout=None):
    """Wait until no save is being decrypted in the background (tests, and a send-back that must not race one). True
    when none is."""
    end = None if timeout is None else time.monotonic() + timeout
    while True:
        with LOCK:
            if not DECRYPTS['workers'] and not DECRYPTS['queue']:
                return True
        if end is not None and time.monotonic() >= end:
            return False
        time.sleep(0.02)


def _decrypt_worker():
    with AWAKE.keep():                          # awake-161: awake while saves wait or are decrypted in the background
        _decrypt_worker_loop()


def _decrypt_worker_loop():
    while True:
        with LOCK:
            if not DECRYPTS['queue']:
                DECRYPTS['workers'] -= 1
                return
            # 1.57.0 (GitHub #279): none starts while a recovery copies the download (job_recover); they go on after
            hold = JOB.get('kind') == 'recover' and JOB.get('status') == 'running'
            if not hold:
                item = DECRYPTS['queue'].pop(0)
                slot = _item_slot(item)
                if not slot or slot.get('decrypt') != 'queued':
                    continue                    # another download is open now, it is decrypted already, or asked again
                item['session'] = STATE['session']      # the recovery copy made of its download since it was queued
                slot.update(decrypt='running', decryptSince=time.monotonic())
                DECRYPTS['running'].append(item)
                if JOB['status'] != 'running':
                    CANCEL.clear()              # a Cancel is for a running job: one left set by an earlier job would stop this at once
        if hold:
            time.sleep(0.1)
            continue
        try:
            _decrypt_item(item)
        except Exception as e:                  # never a worker gone with saves left in the queue, nor a save left running
            with LOCK:
                slot = _item_slot(item)
                if slot is not None and slot.get('decrypt') == 'running':
                    slot.update(decrypt='failed', decryptError=decrypt_error(e))
                    _decrypt_done(slot)
        finally:
            with LOCK:
                DECRYPTS['running'] = [it for it in DECRYPTS['running'] if it is not item]


def _decrypt_item(item):
    """Decrypt one save for request_decrypt and put the outcome in STATE, while the same download is still open, or the
    recovery copy job_recover made of it meanwhile (1.57.0, GitHub #279). A save decrypted into the download the
    recovery was made from is queued again for the copy, with the folder it got (copyFrom): read there at no cost."""
    sess, name = Path(item['session']), item['file']
    f = sess / 'lib' / 'Saves' / str(item['owner']) / str(item['title']) / name
    log('Decrypting %s (%s)' % (name, 'likely to be opened next' if item['prefetch'] else 'opened on the page'))
    t0 = time.monotonic()
    got = why = error = None

    def report(news):                           # what the decrypt is at, for the page (decrypt_note, 1.59.0)
        with LOCK:
            slot = _item_slot(item)
            if slot is not None and slot.get('decrypt') == 'running':
                decrypt_note(slot.setdefault('decryptInfo', {}), news)
    try:
        cache = slotreuse.scope(Path(item['console']), item['owner'], item['title'], name)
        if item.get('copyFrom'):
            take_decrypted(Path(item['copyFrom']), sess / 'dec' / name)
        got = reuse_slot(sess, f, cache)
        if got is None:
            got = decrypt_now(sess, f, cache, progress=False, report=report)
    except Unreadable as u:
        _left_out(name, u)
        why = u.why
    except Exception as e:                      # GarlicSaves, the sign-in, the connection: asked for again from the page
        error = decrypt_error(e, t0)
        if error['code'] == 'internal':
            log_traceback(e)
        log('Decrypting %s failed: %s %s' % (name, error['code'], error['detail']))
    with LOCK:
        slot = _item_slot(item)
        if not slot or slot.get('decrypt') != 'running':
            return
        if STATE['session'] != item['session'] and why is None:
            # the download was copied for a recovery while this ran: again for the copy, not dropped (GitHub #279)
            again = _queue_decrypt(slot, item['prefetch'])
            if got is not None:
                again['copyFrom'] = str(sess / 'dec' / name)
            log('%s: a recovery was made meanwhile; again for the recovery copy' % name)
            return
        if got is not None:
            if got.get('savedAt') is None:
                got['savedAt'] = slot.get('savedAt')    # the PS5's header time, as the download gave it
            STATE['slots'] = [got if s is slot else s for s in STATE['slots']]
        elif why is not None:
            left = skipped_slot(sess, name, why)
            if left.get('savedAt') is None:
                left['savedAt'] = slot.get('savedAt')
            STATE['slots'] = [s for s in STATE['slots'] if s is not slot]
            STATE['skipped'] = sorted((STATE.get('skipped') or []) + [left], key=lambda x: x['file'])
        else:
            slot.update(decrypt='failed', decryptError=error)
            _decrypt_done(slot)
    if got is not None:
        log('%s is decrypted' % name)


def take_decrypted(src, dest):
    """A whole decrypted folder (src, not damaged()) copied to dest when dest has none: staged beside it, then renamed in,
    so dest is never half there. Nothing when it can't be (src gone, a full drive): the caller decrypts again."""
    try:
        if dest.exists() or not src.is_dir() or damaged(dest.name, src):
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.take-') as tmp:
            staged = Path(tmp) / 'dec'
            shutil.copytree(src, staged)
            staged.rename(dest)
    except (OSError, shutil.Error) as e:
        log('Could not take the decrypted copy over: %s' % e)


def kept_decrypt_target(backup, name=None):
    """retrydec-161: a download Open a save on this computer lists, to decrypt there (POST /api/retry-decrypt with
    backup): _decrypt_left's answer for "<console>/<date>" (offline_backups; never a recovered copy), with 'console'
    its PS5's folder and 'want' the image of the story save name (SARC0003, memory.dat) asked for, or None. bad_slot
    for a download that isn't there, the download open now (its saves are decrypted as they are opened), or a name
    that isn't one of its story saves; no_pending_download when nothing is left to decrypt in it (or name has a copy)."""
    if not isinstance(backup, str) or not re.fullmatch(r'[0-9a-fA-F]{12}/[0-9]{8}-[0-9]{6}', backup):
        raise Fail('bad_slot')
    sess = offline_backups().get(backup)
    with LOCK:
        active = STATE.get('session') if not STATE.get('localEdit') else None
    if sess is None or (active and source_snapshot(Path(active)) == sess):
        raise Fail('bad_slot')
    p = _decrypt_left(sess)
    if p is None:
        raise Fail('no_pending_download')
    want = None
    if name is not None:
        if not isinstance(name, str) or not re.fullmatch(r'SARC[0-9]{4}|memory\.dat', name):
            raise Fail('bad_slot')
        want = next((f for f in p['slotImgs'] if inner_name(f.name) == name), None)
        if want is None:
            raise Fail('bad_slot')
        if want not in p['waiting']:
            raise Fail('no_pending_download')
    elif not p['waiting']:
        raise Fail('no_pending_download')
    return dict(p, console=sess.parent.parent, want=want)


def job_retry_decrypt(backup=None, name=None):
    """Retry GarlicSaves decryption on the latest already-downloaded session without reconnecting to the PS5.
    retrydec-161 (GitHub #411): backup, a download Open a save on this computer lists ("<console>/<date>", any PS5's,
    none chosen needed), is decrypted the same way where it is kept, without being opened: the save the page opens
    first, or the story save name asked for (kept_decrypt_target). Its saves then open as files from that list."""
    if not backend_reachable():
        raise Fail(unreachable_code())
    p = _pending_decrypt() if backup is None else kept_decrypt_target(backup, name)
    if not p:
        raise Fail('no_pending_download')
    sess, lib, imgs = p['session'], p['session'] / 'lib', p['imgs']
    need_room('decrypting the download')
    log('Retrying decryption of the downloaded save')
    orig = sess / 'orig'
    orig.mkdir(exist_ok=True)
    for f in imgs:                              # the backup's files, each whole or not there (1.57.0: copy_whole)
        dst = orig / f.name
        if not dst.is_file():
            copy_whole(f, dst)
    if not (orig / 'hashes.json').is_file():
        write_whole(orig / 'hashes.json', json.dumps({f.name: backup_digest(orig / f.name) for f in imgs}))
    if not (orig / 'sizes.json').is_file():
        write_whole(orig / 'sizes.json', json.dumps({f.name: f.stat().st_size for f in imgs}))
    if not (sess / 'download-entry.txt').is_file():
        (sess / 'download-entry.txt').write_text(str(p['entryId']), 'utf-8')
    if backup is None:
        _decrypt_download(sess, lib, p['entryId'], p['owner'], p['userName'], p['title'], imgs)
        return
    want = p['want'].name if p['want'] is not None else None
    _, ready, _, _ = _decrypt_first(sess, imgs, p['owner'], p['title'], p['console'], want=want)
    log('%s decrypted; its saves open from the list on this computer' % ', '.join(sorted(ready)))
    stage('decrypted')
