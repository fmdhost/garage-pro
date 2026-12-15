# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. GarlicSaves sign-in: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_signin')), so its names are app.<name> and it uses app's globals.

# ---------------- GarlicSaves sign-in (docs/API.md, "Signing in to GarlicSaves")
# One sign-in at a time, in a thread: status idle, starting (asking for a code), waiting (the code is shown until the
# user approves it on GarlicSaves), done or error (with the reason and HTTP status). Each run has a number, so a run that
# was cancelled or replaced changes nothing when it ends.
# detail: for an unreachable GarlicSaves, what curl did (garlic.Garlic.diagnose, scrubbed), for Show details (GitHub #190).
# 1.59.0: status cooling while a 429 to the code request is waited out (garlic.Garlic.sign_in: once, a Retry-After of at
# most garlic.SIGNIN_RETRY_MAX s), until: then when that wait ends. retryAt: after a sign-in GarlicSaves rate-limited,
# the time.monotonic() before which Sign in asks GarlicSaves for nothing (its Retry-After, else SIGNIN_RATE_GUARD): a
# press GarlicSaves turns away counts against this network's allowance, and can keep the limit on.
# cause: for not_saved, why config.json couldn't be saved (config_write_cause: the card's steps follow it, GitHub #374).
SIGNIN = {'run': 0, 'status': 'idle', 'code': None, 'link': None, 'until': None, 'error': None, 'http': None, 'detail': None,
          'stop': None, 'retryAt': None, 'cause': None}
SIGNIN_RATE_GUARD = 60
# the jobs that go through GarlicSaves (the key relay, decrypt, encrypt): refused with not_signed_in without a key
NEEDS_SIGNIN = ('/api/pair', '/api/download', '/api/retry-decrypt', '/api/patch', '/api/patch-many', '/api/upload', '/api/cloud-fix',
                '/api/decrypt-slot', '/api/send-prep')


def signin_start():
    """Start signing in to GarlicSaves, unless a sign-in is already under way, or GarlicSaves rate-limited the last one
    and its wait isn't over (retryAt): then nothing is asked of GarlicSaves, and the page keeps its card and countdown.
    Only the user's own press of Sign in comes here (POST /api/signin): no timer, retry or page load asks for a code."""
    with LOCK:
        if SIGNIN['status'] in ('starting', 'waiting', 'cooling'):
            return
        if SIGNIN['status'] == 'error' and SIGNIN['retryAt'] and time.monotonic() < SIGNIN['retryAt']:
            return
        stop = threading.Event()
        SIGNIN.update(run=SIGNIN['run'] + 1, status='starting', code=None, link=None, until=None, error=None, http=None, detail=None,
                      stop=stop, retryAt=None)
        run = SIGNIN['run']
    threading.Thread(target=signin_run, args=(run, stop), daemon=True).start()


def signin_end(run, status, error=None, http=None, detail=None, wait=None, cause=None):
    with LOCK:
        if SIGNIN['run'] == run:
            SIGNIN.update(status=status, code=None, link=None, until=None, error=error, http=http, cause=cause,
                          detail=scrub(detail)[:1200] if detail else None,
                          retryAt=time.monotonic() + (SIGNIN_RATE_GUARD if wait is None else wait) if error == 'rate_limited' else None)


def signin_run(run, stop):
    def mine():
        return SIGNIN['run'] == run and not stop.is_set()

    def on_code(code, link, seconds):
        with LOCK:
            if mine():
                SIGNIN.update(status='waiting', code=code, link=link, until=time.monotonic() + seconds)

    def on_wait(seconds):                       # a 429 to the code request, waited out once (garlic.SIGNIN_RETRY_MAX)
        with LOCK:
            if mine():
                SIGNIN.update(status='cooling', code=None, link=None, until=time.monotonic() + seconds)
    try:
        got = G.sign_in(on_code, stop, on_wait=on_wait)
    except garlic.SignInError as e:             # the reason and the HTTP status only, never GarlicSaves' words
        if e.code == 'cancelled':
            signin_end(run, 'idle')
        else:
            signin_end(run, 'error', e.code, e.status, e.detail, e.wait)
            if e.detail:                        # in the terminal too: before 1.56.0 nothing showed there (GitHub #190)
                print('GarlicSaves sign-in: %s\n%s' % (e.code, scrub(e.detail)), file=sys.stderr, flush=True)
        return
    except Exception:
        signin_end(run, 'error', 'internal')
        return
    with LOCK:
        if not mine():
            return                              # cancelled while the last answer came: its key isn't kept
        try:
            keep_signin(got)
        except (Fail, OSError) as e:            # config.json couldn't be written: nothing is kept
            why = config_write_cause(e) if isinstance(e, OSError) else {'cause': 'other', 'line': None}
            if why['line']:                     # GitHub #374: why, for Show details and the card's steps
                log(why['line'])
                print(why['line'], file=sys.stderr, flush=True)
            signin_end(run, 'error', 'not_saved', detail=why['line'], cause=why['cause'])
            return
        SIGNIN.update(status='done', code=None, link=None, until=None, error=None, http=None, detail=None)
    account_check()                             # the account's name and Priority, for the Sign in step


def keep_signin(got):
    """Store a new sign-in in config.json (mode 600) and use its key from now on. 1.60.0: what the sign-in's answer said
    of the account's Priority, when it said (garlic.account_priority), is what is known of it until the account check
    answers; nothing of an account signed in before is kept. 1.59.3: what it said is kept with the sign-in too
    (PRIORITY_KEPT), and replaces whatever was kept for the sign-in before."""
    with LOCK:
        prio = got.get('priority')
        entry = {'workerKey': got['worker_key'], 'installationId': got['installation_id'], 'username': got['username']}
        kept = priority_entry(prio, got.get('until'), got['username']) if not DEV_KEY else None
        if kept:
            entry[PRIORITY_KEPT] = kept
        save_config(**{SIGNED_IN: entry})
        ACCOUNT['signin'] = {'key': got['worker_key'], 'installation': got['installation_id'], 'username': got['username'],
                             'kept': kept_priority(kept)}
        G.set_signin(DEV_KEY or got['worker_key'], None if DEV_KEY else got['installation_id'])
        ACCOUNT_INFO.update(info={'username': got['username'], 'priority': prio} if isinstance(prio, bool) else None,
                            ok=False, check=('GarlicSaves sign-in: its answer says %s' % ACCOUNT_SAYS[prio])
                            if isinstance(prio, bool) else None)


def signin_cancel():
    with LOCK:
        if SIGNIN['status'] in ('starting', 'waiting', 'cooling'):
            SIGNIN['stop'].set()
            SIGNIN.update(run=SIGNIN['run'] + 1, status='idle', code=None, link=None, until=None, error=None, http=None, detail=None)


def key_in_use():
    """Whether something running needs the GarlicSaves sign-in right now: a task, or a save decrypting in the background."""
    return JOB['status'] == 'running' or bool(DECRYPTS['workers'] or DECRYPTS['queue'])


def sign_out():
    """Sign out of GarlicSaves on this computer (POST /api/signout, this computer only): forget the sign-in's entry in
    config.json (the worker key, the installation ID GarlicSaves gave with it, the username) and what Save Garage knows
    of that account (ACCOUNT_INFO), so the next sign-in can be another account. GarlicSaves documents no way to end an
    installation's key from the app (garlicsaves.com/api/docs, 11 Dec 2026), so nothing is sent: the key is only
    forgotten here. Save Garage's own install ID (installtoken.py, install-token.json) is not the account's and stays.
    Refused with busy while a task or a background decrypt runs (key_in_use), which may still need the key."""
    with LOCK:
        if key_in_use():
            raise Fail('busy')
        signin_cancel()
        save_config(remove=(SIGNED_IN,))
        ACCOUNT['signin'] = None
        G.set_signin(DEV_KEY, None)
        SIGNIN.update(status='idle', error=None, http=None, detail=None)
        ACCOUNT_INFO.update(run=ACCOUNT_INFO['run'] + 1, info=None, at=None, busy=False, ok=False, check=None)


# 1.59.0: the signed-in account as GarlicSaves gives it (garlic.Garlic.account, GET /api/v1/account): its username and
# whether it has Priority now, for the Sign in step. Asked by the engine, never by the page (no route of its own: the
# demo answers the page from fixtures): at start-up (main, which sets live), after a sign-in, and when state.garlic is
# read once what is known is ACCOUNT_EVERY old (ACCOUNT_RETRY after a check that got nothing). One check at a time; a
# sign-out drops it.
# 1.60.0 (GitHub #342): a check that gets no answer, or one that doesn't say, keeps what was known of the account (an
# earlier check's answer, the sign-in's) and is asked again ACCOUNT_RETRY later, as before; 'ok' is True after an answer
# that said whether it has Priority. 'check' is the last check's line for Show details (garlic.account_report), also
# put in the job log when it comes, and again when a save job goes to the backup service or back to GarlicSaves.
ACCOUNT_INFO = {'run': 0, 'info': None, 'at': None, 'busy': False, 'live': False, 'ok': False, 'check': None}
ACCOUNT_EVERY, ACCOUNT_RETRY = 6 * 3600, 15 * 60
ACCOUNT_SAYS = {True: 'Priority found', False: 'no Priority', None: 'Priority not known'}


def priority_status(now=None):
    """What is known of the signed-in account's GarlicSaves Priority, and where from: (value, source, at). value True,
    False or None; source 'check' (GarlicSaves said so since Save Garage started: the account check, or the sign-in's
    answer), 'kept' (1.59.3, GitHub #348: remembered from an earlier answer, at: its Unix time, see PRIORITY_KEPT),
    'unknown' (neither), or None with no stored sign-in, a development key or a refused key (value None)."""
    with LOCK:
        a, info = ACCOUNT['signin'], ACCOUNT_INFO['info']
    if not a or DEV_KEY or G.refused():
        return None, None, None
    p = (info or {}).get('priority')
    if isinstance(p, bool):
        return p, 'check', None
    k = remembered_priority(a, now)
    if k:
        return k['supporter'], 'kept', k['at']
    return None, 'unknown', None


def account_priority():
    """Whether the signed-in account has GarlicSaves Priority, as GarlicSaves last said (the account check, or the
    sign-in's answer; 1.59.3: or remembered from an earlier answer while it stands, priority_status): True, False, or
    None when it hasn't said (no check answered yet, no sign-in, a development key, a refused key). FailoverGarlic and
    garlic_route ask it (1.60.0, GitHub #344)."""
    return priority_status()[0]


def remember_priority(prio, until):
    """Keep what GarlicSaves just said of the stored sign-in's Priority with it in config.json (PRIORITY_KEPT), in place
    of what was kept before. Call with LOCK held. A config.json that can't be written keeps nothing (logged)."""
    a = ACCOUNT['signin']
    entry = CFG.get(SIGNED_IN)
    kept = priority_entry(prio, until, (a or {}).get('username'))
    if not a or DEV_KEY or not kept or not isinstance(entry, dict) or entry.get('workerKey') != a['key']:
        return
    try:
        save_config(**{SIGNED_IN: dict(entry, **{PRIORITY_KEPT: kept})})
    except (Fail, OSError) as e:
        log('GarlicSaves account: what it said of Priority could not be kept in config.json (%s)' % type(e).__name__)
        return
    a['kept'] = kept_priority(kept)


def forget_priority():
    """Drop the stored sign-in's remembered Priority (PRIORITY_KEPT). Call with LOCK held."""
    a, entry = ACCOUNT['signin'], CFG.get(SIGNED_IN)
    if a:
        a['kept'] = None
    if isinstance(entry, dict) and PRIORITY_KEPT in entry:
        try:
            save_config(**{SIGNED_IN: {k: v for k, v in entry.items() if k != PRIORITY_KEPT}})
        except (Fail, OSError):
            pass


def priority_from(source, at):
    """Where what is known of Priority came from, for the job log: 'this check', 'remembered from <UTC time>', 'unknown'."""
    if source == 'kept' and at:
        return 'remembered from %s' % time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(at))
    return 'this check' if source == 'check' else 'unknown'


def account_line():
    """The job log's line about the account's Priority when it decides where a save job goes: what is known now (1.59.3:
    and when it is remembered, from when), and the last account check's own line (garlic.account_report). No key, no
    username."""
    with LOCK:
        check = ACCOUNT_INFO.get('check')
    value, source, at = priority_status()
    said = ACCOUNT_SAYS[value] + (', ' + priority_from(source, at) if source == 'kept' else '')
    return 'GarlicSaves account: %s for this sign-in (%s)' % (said, check or 'no account check yet')


def account_check(force=True):
    """Ask GarlicSaves about the signed-in account in the background, unless a check runs, there is no stored sign-in
    (or a development key stands in), or (force False) the last one is recent."""
    with LOCK:
        a = ACCOUNT['signin']
        if ACCOUNT_INFO['busy'] or not a or DEV_KEY or not G.key:
            return
        at = ACCOUNT_INFO['at']
        if not force and at is not None and time.monotonic() - at < (ACCOUNT_EVERY if ACCOUNT_INFO['ok'] else ACCOUNT_RETRY):
            return
        ACCOUNT_INFO.update(busy=True, at=time.monotonic())
        run, key = ACCOUNT_INFO['run'], G.key

    def go():
        lines = []
        try:
            info = G.account(report=lines)
        except Exception as e:
            info = None
            lines.append(garlic.account_report(None, error=type(e).__name__))
        line = lines[-1] if lines else None
        with LOCK:
            if ACCOUNT_INFO['run'] != run:
                return                          # signed out meanwhile: nothing of that account is kept
            if G.key != key:
                ACCOUNT_INFO['busy'] = False
                return                          # another sign-in since: its own answer stands
            said = info is not None and isinstance(info.get('priority'), bool)
            if said:
                ACCOUNT_INFO['info'] = info
            elif info is not None and ACCOUNT_INFO['info'] is None:
                ACCOUNT_INFO['info'] = info     # its name, with nothing said of Priority
            ACCOUNT_INFO.update(ok=said, at=time.monotonic(), check=line)
        try:
            if line:
                log(line)                       # Show details: what GarlicSaves answered, never a value (GitHub #342)
            with LOCK:                          # 1.59.3 (GitHub #348): kept with the sign-in, while it is still this one
                if ACCOUNT_INFO['run'] == run and G.key == key:
                    if said:
                        remember_priority(info['priority'], info.get('until'))   # a fresh answer replaces what was kept
                    elif info is not None and info.get('username') and (a.get('username') or '') not in ('', info['username']):
                        forget_priority()       # the answer names another account: what was kept isn't its
        finally:
            with LOCK:
                if ACCOUNT_INFO['run'] == run:
                    ACCOUNT_INFO['busy'] = False
    threading.Thread(target=go, daemon=True).start()


def garlic_state():
    """state.garlic for the page (docs/API.md): whether Save Garage is signed in to GarlicSaves, and how a sign-in is
    going. Never the key."""
    with LOCK:
        a, s, info = ACCOUNT['signin'], dict(SIGNIN), ACCOUNT_INFO['info']
        in_use = key_in_use()
    if ACCOUNT_INFO['live'] and a:
        account_check(force=False)              # at most every ACCOUNT_EVERY (ACCOUNT_RETRY after a miss), in the background
    waiting, cooling, now = s['status'] == 'waiting', s['status'] == 'cooling', time.monotonic()
    prio, source, prio_at = priority_status()
    return {'signedIn': bool(G.key), 'username': (a['username'] or (info or {}).get('username') or None) if a and not DEV_KEY else None,
            'stored': bool(a), 'devKey': bool(DEV_KEY), 'refused': G.refused(),
            # 1.59.0: True only when GarlicSaves says the account has Priority now; None when it hasn't said (never guessed).
            # 1.59.3 (GitHub #348): or what it said before, remembered while it stands (priority_status)
            'priority': prio,
            # 1.59.3: where that came from, for Show details: 'check', 'kept' (priorityAt: when GarlicSaves said it, Unix
            # seconds), 'unknown', or None without a stored sign-in of the user's own
            'prioritySource': source, 'priorityAt': int(prio_at) if prio_at else None,
            # 1.60.0: the last account check's line for the Sign in step's Show details (garlic.account_report)
            'accountCheck': ACCOUNT_INFO.get('check') if a and not DEV_KEY else None,
            'inUse': in_use,                    # a task or a background decrypt needs the sign-in: Sign out waits for it
            'here': bool(getattr(REQUEST, 'loopback', False)),   # Sign out works from this computer only
            'signin': {'status': s['status'], 'code': s['code'] if waiting else None, 'link': s['link'] if waiting else None,
                       'expiresIn': max(0, math.ceil(s['until'] - now)) if waiting and s['until'] else None,
                       'waitLeft': max(0, math.ceil(s['until'] - now)) if cooling and s['until'] else None,
                       'retryIn': max(0, math.ceil(s['retryAt'] - now)) or None
                       if s['status'] == 'error' and s['error'] == 'rate_limited' and s['retryAt'] else None,
                       'error': s['error'], 'http': s['http'], 'detail': s['detail'] if s['status'] == 'error' else None,
                       'cause': s.get('cause') if s['status'] == 'error' else None},
            # 1.60.1 (GitHub #374): an unreadable config.json was set aside (set_aside_config), for Show details
            'configNote': CONFIG_NOTE['line']}


def garlic_health():
    """state.garlicHealth for the status pill (docs/API.md): how GarlicSaves has been answering Save Garage's own requests
    lately (garlic.Health: nothing is sent to find out), or the rate limit it has put on this sign-in. Timings only.
    None until there is something to say."""
    if G.limited():
        return {'state': 'limited', 'minutes': max(1, math.ceil(G.limit_left() / 60))}
    h = G.health.state()
    if not h:
        return None
    return {'state': h['state'], 'kind': h['kind'], 'seconds': h['seconds'], 'minutes': h['ago'] // 60}


def failover_state():
    """state.failover for the usage view (private): only present when a local worker is configured. How GarlicSaves is
    answering, and how many key requests the local worker has served because GarlicSaves couldn't. Counts and timings
    only; nothing about a save or an account. With a worker of the user's own (1.56.0): how it is used ('use'), what it
    has done since Save Garage started ('own': keys and save jobs) and the save jobs GarlicSaves' side did in its place
    ('toGarlic', "first" only)."""
    if OWN is not None:
        r = RELAY['r']
        out = {'worker': True, 'kind': 'worker', 'use': OWN_USE, 'localKeys': OWN_STATS['keys'], 'garlic': garlic_health(),
               'host': OWN.host, 'own': dict(OWN_STATS), 'crypto': _CRYPTO_FALLBACK is not None}
        if OWN_USE == 'first' and LOCAL_WORKER is not None:
            out['relayKeys'] = getattr(r, 'local_keys', 0) if r else 0   # Save Garage's relay, behind GarlicSaves
        side = _garlic_side()
        if isinstance(side, garlic.FailoverGarlic) and side.fallback is OWN:
            out['saveJobs'] = dict(side.failovers)         # tries it made because GarlicSaves couldn't
        if isinstance(W, garlic.FailoverGarlic) and W.first:
            out['toGarlic'] = dict(W.failovers)            # jobs GarlicSaves' side did because it couldn't
        return out
    if LOCAL_WORKER is None:
        return None
    r = RELAY['r']
    kind = 'relay' if getattr(LOCAL_WORKER, 'SERVICE', '') == 'the Save Garage relay' else 'worker'
    out = {'worker': True, 'kind': kind, 'localKeys': getattr(r, 'local_keys', 0) if r else 0,
           'garlic': garlic_health(), 'host': (CFG.get('worker') or {}).get('host') if kind == 'worker' else None}
    if isinstance(W, garlic.FailoverGarlic):            # decrypt/encrypt/resign the worker did because GarlicSaves couldn't
        out['saveJobs'] = dict(W.failovers)
    return out
