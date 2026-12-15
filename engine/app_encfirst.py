# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. The save ready before the delete step: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_encfirst')), so its names are app.<name> and it uses app's globals.

# ---------------- the save ready before the delete step (1.57.0, branch encfirst-157) ----------------
# 10 Dec 2026, about ten PS5 players on 1.56.0: they deleted the GTA VI save on their PS5 at the Send back step, then the
# send-back failed at its first stage, the encrypt, because GarlicSaves and the backup were busy or down
# (garlic_unavailable, HTTP 503, stage encrypting). The old save was gone from the PS5 and the new one couldn't be sent
# until the services came back. The encrypt needs nothing from the PS5: only the edited folder on this computer, the
# account from the download (slot['account']) and GarlicSaves or its backup. So the Send back step now runs
# job_send_prep first (POST /api/send-prep): every save edited since it was last encrypted is encrypted and imported
# into the transfer library (encrypt_pending, its cached image reused when the folder is the same: slotreuse), and for
# another account on this PS5 the copy is re-signed (copy_to_user). Only once state.sendPrep says nothing is left
# (pending 0, and the copy ready for that account) does the page show the delete step. The send-back then encrypts
# nothing (encrypt_for_send finds no mark) and copy_to_user reuses the copy (copy.json), so what is left after the delete
# is the PS5's own transfer and its keys (key_service_check, before the delete step since 1.56.0).


def encrypt_for_send(sess):
    """The saves edited since they were last encrypted, encrypted and imported into the transfer library (encrypt_pending),
    with the backup checked before (the originals) and after (the whole library). job_send_prep and job_upload."""
    todo = pending_encrypts(sess)
    stage('encrypting' if todo else 'preparing', encrypts=len(todo))
    if todo:
        if not backup_ready(sess, STATE['user']['id'], STATE['title'], STATE['entryId'], originals_only=True):
            raise Fail('incomplete_backup')     # before anything is sent to be encrypted
        encrypt_pending(sess)
        stage('preparing', slotFile=None, slotIndex=None, slotCount=None)
    if not backup_ready(sess, STATE['user']['id'], STATE['title'], STATE['entryId']):
        raise Fail('incomplete_backup')
    return len(todo)


def copy_ready(sess, target):
    """Whether this session holds a copy for user target (copy_to_user's copy.json) made from the library entry as it is
    now and signed for that user's account: from the manifest's hashes, so nothing is read in full (job_upload's
    copy_to_user checks the files themselves before it uses the copy)."""
    try:
        lib = sess / 'lib'
        m = json.loads((sess / 'copies' / target / 'copy.json').read_text('utf-8'))
        doc = json.loads((lib / 'Transfer-Metadata' / 'manifest.json').read_text('utf-8'))
        rows = doc[str(STATE['entryId'])]['files']
        if not rows or m.get('source') != [r['sha256'] for r in rows] or str(m.get('entry')) not in doc:
            return False
        return m.get('account') == sfo_account_of(lib / 'Transfer-Metadata' / 'metadata.db', target)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, sqlite3.Error, Fail):
        return False


def send_prep_state():
    """state.sendPrep, for the Send back step: {'pending': how many saves wait to be encrypted, 'copies': the other users
    of this PS5 whose copy is ready (copy_ready)}, or None without a PS5 download open. The page shows the delete step only
    once pending is 0 (and, sending to another user, that user is in copies)."""
    if not STATE.get('session') or STATE.get('localEdit') or not STATE.get('user'):
        return None
    sess = Path(STATE['session'])
    try:
        pending = len(pending_encrypts(sess))
    except OSError:
        pending = 0
    own = str(STATE['user'].get('id', '')).lower()
    others = [u['id'] for u in STATE.get('users') or [] if str(u.get('id', '')).lower() != own]
    return {'pending': pending, 'copies': [u for u in others if (sess / 'copies' / u / 'copy.json').is_file() and copy_ready(sess, u)]}


def job_send_prep(target=None):
    """Get the open download's saves ready to send before the player deletes anything on the PS5: every step of the
    send-back that goes through GarlicSaves or its backup and not through the PS5 (encrypt_for_send; for target, another
    user on this PS5, its copy re-signed and checked: copy_to_user). Ends at send_ready. A failure (GarlicSaves busy or
    down) ends the job with that service's code, and the page keeps the delete step hidden: the PS5 still has its save."""
    sess = Path(STATE['session'])
    need_room('getting the saves ready to send', EDIT_MIN_FREE)
    encrypt_for_send(sess)
    user = STATE['user']
    if target and target.lower() != str(user['id']).lower():
        copy_to_user(sess, sess / 'lib', STATE['entryId'], target.lower())
    mark_send_ready(sess)                       # the delete step may show now: this download comes back after a restart
    stage('send_ready', slotFile=None, slotIndex=None, slotCount=None)


def job_upload(target=None, ipv4=False, global_ipv6=False, overwrite=False):
    """Send the session's saves back to the PS5: to the account they came from, or, with target (another user on this PS5,
    an 8-hex user ID), as that account's saves, signed for it first (copy_to_user)."""
    c = STATE['console']; sess = Path(STATE['session']); lib = sess / 'lib'; up = sess / 'upload'; up.mkdir(exist_ok=True)
    keys = key_service_state()                  # 1.56.0: no send-back while the PS5 can't get its keys
    # 1.60.0 (sendkeys-160): while Save Garage waits in GarlicSaves' queue, a reason waiting fixes is waited out right
    # before the PS5 step instead (key_gate_wait), so a player who already deleted the PS5 save isn't sent away
    if not keys['ready'] and not (G.holds() and keys['why'] in KEY_GATE_WAITS):
        raise Fail('key_service_busy', keys['why'] + (' %d s' % keys['seconds'] if keys['seconds'] else ''))
    # 1.57.0 (fishman3757): a nearly full drive is refused here, before the saves are encrypted and the upload's files
    # written, and before the page asks for anything on the PS5 (deleting its save first), not half way through
    need_room('sending the saves back', EDIT_MIN_FREE)
    # 1.56.0: the edited saves are encrypted now, once (encrypt_pending). 1.57.0 (encfirst-157): the Send back step had
    # them encrypted already (job_send_prep), before it showed the delete step, so normally there is none left here
    encrypt_for_send(sess)
    mark_send_ready(sess)
    user, entry_id = STATE['user'], STATE['entryId']
    if target and target.lower() != str(user['id']).lower():
        entry_id, user = copy_to_user(sess, lib, entry_id, target.lower())
    assets = send_assets(sess, lib, entry_id, up)   # 1.60.1: without the saves the player took out
    if overwrite and assets != lib:
        log('Try replacing without deleting is on: a save taken out of this send may stay on the PS5. Delete the GTA VI save on '
            'the PS5 first to be sure it goes.')
    run_tool(['poc.dt_metadata', '--output', str(up / 'generated-metadata.db'), '--user-id', user['id'], '--assets', str(assets),
              '--user-name', user['name'], '--manifest-output', str(up / 'generated-upload-manifest.json'),
              '--source', str(lib / 'Transfer-Metadata' / 'metadata.db'), '--entry-id', str(entry_id)])
    if overwrite:
        old_ts, new_ts, hdr_count = prepare_overwrite_upload(
            up / 'generated-metadata.db', up / 'generated-upload-manifest.json'
        )
        log('Replace without deleting is on (Experimental): stamped current time %s (was %s), cleared auto-sync flags, and updated %d file headers with a fresh source device ID.'
            % (savetimes.iso(new_ts) or str(new_ts), savetimes.iso(old_ts) or 'none', hdr_count))
    manifest = json.loads((up / 'generated-upload-manifest.json').read_text('utf-8'))
    expected = {(str(key), row['path']): int(row['size']) for key, entry in manifest.items() for row in entry['files']}
    total = len(expected)
    completed = set()
    if not total:
        raise Fail('upload_incomplete', 'empty manifest')
    env = {'DT_METADATA': str(up / 'generated-metadata.db'), 'DT_ASSETS': str(assets), 'DT_MANIFEST': str(up / 'generated-upload-manifest.json'),
           'DT_UPLOAD_KIND': 'save', 'DT_LOG': str(up / 'dt-source.log'), 'DT_PAIRING_PREFIX': str(prefix_path()), 'DT_EXPECTED_HOST_ID': c['hostId'],
           'DT_AUTO_POWER': '1', 'DT_PORT': str(DT_PORTS['command']), 'DT_DATA_PORT': str(DT_PORTS['data']),
           'DT_DISCOVERY_PORT': str(DT_PORTS['discovery']), "DT_HOST_NAME": "Save Garage",
           'DT_ORACLE_HOST': '127.0.0.1', 'DT_ORACLE_PORT': str(relay().port), 'DT_SYSTEM_VERSION': c['firmware']}
    if sys.platform.startswith('linux'):    # linuxsend-160: the PS5 the search listener's report is about (no answer to it)
        env['DT_CONSOLE_HOST'] = c['host']
    if not INPROC:      # portleft-160: the tool ends when its standard input does, so it never outlives this engine
        env['DT_EXIT_ON_EOF'] = '1'
    if DT_ANNOUNCE:     # a Mac on Wi-Fi often misses the console's search broadcast, so the source announces itself
        env['DT_CONSOLE_IP'] = c['host']
    elif reach_out_after():     # Windows, when switched on: the same, when no search has come (#333)
        env.update(DT_CONSOLE_IP=c['host'], DT_ANNOUNCE_AFTER=str(reach_out_after()))
    registry = account_registry(sess, user['id'])
    if registry:                # a PS5 that takes only accounts from Japan asks for one of them (issue #43)
        env['DT_USER_REGISTRY'] = str(registry)
    # 1.57.0: a PS5 the automatic IPv4 fallback was needed for gets the IPv4 answer from the start (ipv4_remembered),
    # unless the player asked for global IPv6 for this send
    remembered = ipv4_remembered(c)
    auto_ipv4 = bool(remembered) and not ipv4 and not global_ipv6
    if auto_ipv4:
        ipv4 = True
        log('Sending over IPv4 for this PS5: an earlier send over IPv6 got no data connection from it, so Save Garage '
            'remembers IPv4 for it. Turn off Send over IPv4 on the Send back step to try IPv6 again.')
    elif ipv4:                  # IPv4 send-back (issue #48): the answer 1.30.0 gave, the data comes over IPv4
        # 1.61.0 (sendv4-161): only for a PS5 that asks for the older answer, or one this computer has no IPv6 address
        # for: a PS5 that asks over IPv6 turns the IPv4 answer down (#7, NW-102265-6), so it gets the answer it would get
        # with the switch off (dt_source ipv4_switch_holds). The remembered IPv4 answer above stays as it was: that PS5
        # needed the IPv4 fallback before
        env['DT_V6_FIRST'] = '1'
        log('IPv4 send-back is on (Experimental): a PS5 that asks for the older kind of answer gets its data over IPv4. '
            'A PS5 that asks over IPv6 gets the IPv6 answer when this computer has an IPv6 address on that network.')
    if ipv4:
        env['DT_FORCE_LEGACY'] = '1'
    if global_ipv6:             # global IPv6 send-back (issue #56): advertise a global IPv6 data address, not link-local
        env['DT_ADVERTISE'] = 'global'
        log('Send over global IPv6 is on (Experimental): the PS5 is pointed at this computer’s global IPv6 address for the save data.')
    elif DT_ADVERTISE:          # a pinned data address (SAVEGARAGE_DT_ADVERTISE): a helper or relay in front of this device
        env['DT_ADVERTISE'] = DT_ADVERTISE
        log('Send-back data address pinned to %s (SAVEGARAGE_DT_ADVERTISE).' % DT_ADVERTISE)
    before = ipv6_path(c)                       # 1.57.0 (#286): what the Send back step showed before the delete step
    if before:
        log('This PS5 asked for the newer kind of answer before (its data over IPv6) and did not fetch the save from this '
            'computer\'s link-local IPv6 address, and this computer still has no global IPv6 address on the network '
            'adapter it uses for the PS5 (%s). PS5s like this have turned the older IPv4 answer down too (NW-102265-6). '
            'What is known to work: IPv6 turned on in the router, or a phone hotspot that gives IPv6.' % before['adapter'])
    key_gate_wait()                            # 1.60.0: GarlicSaves able to give the keys at once, before the PS5 step
    line_reserve('upload')                     # the Save Garage line (off by default): a transfer turn first
    t0 = time.monotonic()
    slotreuse.invalidate_group(console_dir() / 'sessions')
    end_leftover_send_tools()                  # portleft-160: an earlier send's own tool still holding the PS5's ports
    p = spawn(['poc.dt_source'], env=env)
    if not INPROC:
        sendtool.remember(DATA, p)             # so a later start can find it, if it is ever left over
    stage('waiting_console')
    files = 0; finished = False
    closed = False
    drain_until = None
    # the stall watchdog (#189): when the PS5 last sent anything on the data connection; None until it starts there, and
    # again after it closed without a file (the page then waits for the player, with the steps that hint gives)
    progress_at = None
    streaming = False               # a file of this attempt has started: the longer limit
    echo_done = got_catalogue = False
    pending_94 = False

    def stall_at():
        return None if progress_at is None else progress_at + (UPLOAD_STALL_FILES if streaming else UPLOAD_STALL)

    # 1.57.0: when anything last came from the PS5 (UPLOAD_IDLE), and how far it got (idle_detail)
    idle_at = time.monotonic()
    seen = None

    def idle_due():
        return idle_at + UPLOAD_IDLE if progress_at is None and drain_until is None else None

    def keyless():
        """1.60.0: the key requests of this send, when there were some and every one ended without keys (none answered,
        none still waiting), with no file and no data connection yet; else []."""
        if files or data_seen or progress_at is not None or drain_until is not None:
            return []
        tried = list(relay().derivations.since(t0))
        return tried if tried and all(d.answered is False for d in tried) else []

    def gave_up_due():
        return idle_at + KEYS_GAVE_UP if keyless() else None

    # portleft-160 (Discord, Windows, 1.59.5: "PS5 connected, keep this page open" 13 minutes after the PS5 took the save
    # and restarted): once every file of the save has arrived whole, the send no longer waits on the long stall limits
    # for the PS5's finish (0xB3) and close (0x94). A PS5 that restarts after the last file sends nothing more, and its
    # reconnect after the restart kept the job "running" (every other task "busy") for up to UPLOAD_STALL_FILES.
    # all_at: when an attempt of this send first had every file; it stays set if the PS5 then starts a new attempt
    all_at = None

    def settle_due():
        if all_at is None or (closed and finished and files == total):
            return None
        if files != total and streaming:
            return None                 # a new attempt is sending files again: its own limits apply
        return max(all_at, progress_at or 0.0) + UPLOAD_SETTLE

    def deadline():
        times = [t for t in (drain_until, stall_at(), idle_due(), gave_up_due(), settle_due()) if t is not None]
        return min(times) if times else None
    fell_back = False               # the automatic IPv4 fallback switched this send to IPv4 (upload_fallback_event)
    v4_answered = False             # the PS5 got an answer with the IPv4 data address
    waiting_for_data = False
    data_seen = False
    no_global_ipv6 = False          # ipv6detect: the PS5 wants IPv6 data and this PC has no global IPv6, only link-local
    # 1.57.0 (#286): dt_source said its last IPv6 answer could only give a link-local address (no global IPv6 on the
    # adapter facing the PS5), and whether that answer gave link-local. The card (no_global_ipv6) waits for the PS5 to
    # show it is stuck there: a PS5 that reaches the link-local address connects within a second and never sees it.
    no_global_known = False
    link_local_answer = False
    # 1.61.0 (sendv4-161): Send over IPv4 is on, the PS5 asked over IPv6 and this computer has no IPv6 address for it, so
    # the IPv4 answer stays: the card (ipv4_no_ipv6) shows at once, before the PS5 turns that answer down, and stays over
    # its connections until a file comes
    v4_card = None

    def no_global_card():
        nonlocal no_global_ipv6
        if not no_global_ipv6:          # the log line goes once
            no_global_ipv6 = True
            log('The PS5 asked for the save over IPv6 (the newer kind of answer), and this computer has no global IPv6 '
                'address on the network it uses for the PS5, only a link-local one the PS5 is not reaching. PS5s that '
                'ask for this have turned the older IPv4 answer down too (NW-102265-6), so Send over IPv4 rarely helps '
                'here. Nothing is lost: the save stays on this computer. What is known to work: IPv6 turned on in the '
                'router, or a phone hotspot that gives IPv6, then Send over your main IPv6 address.')
        hint = {'code': 'ipv6_no_global', 'platform': sys.platform}
        if fell_back:
            hint['ipv4Tried'] = True
        stage('waiting_console', hint=hint)
    unsupported = False
    disconnects = 0
    searched = False
    pending_b2 = False
    catalogue_sent = False
    stat_seen = False
    transfer_logged = False
    denied = None                   # what the send tool said it was refused (send_denied, #333), the most specific
    bind_busy = None                # portleft-160: a listener of the tool found its port in use ([setup] line, setup_busy)
    in_traceback = False            # in a traceback of the tool: its frames go into the log too (#333)
    for line in upload_lines(p.stdout, deadline):
        line = line.rstrip(); low = line.lower()
        if line and not low.startswith('[ddp]'):     # its searches and the announcements don't count (UPLOAD_IDLE)
            idle_at = time.monotonic()
        if in_traceback and line[:1].isspace():
            log(line.strip())           # a frame, and its code line when there is one: where the tool stopped
            continue
        in_traceback = 'traceback (most recent call last)' in low
        refused = send_denied(line)
        if refused and (denied is None or denied['kind'] == 'unknown' != refused['kind']):
            denied = refused
            log('The send tool on this computer was refused: %s' % denied_words(refused))
        if refused and DT_PROMPT.sub('', low).startswith(DT_SETUP):
            continue
        busy_port = setup_busy(line)
        if busy_port:
            bind_busy = busy_port
            log('The send tool could not open %s: it is already in use on this computer.' % port_words(busy_port))
            continue
        if seen is None and SEARCH_LINE.match(low):
            seen = 'search'
        if '[tcp] connection from' in low and seen in (None, 'search'):
            seen = 'control'
        if '[data] connection from' in low:
            seen = 'data'
        answer = ps5_answer(low)
        with LOCK:
            JOB['ps5'] = seen
            if answer:
                JOB['ps5Answer'] = answer
        # anything the PS5 sends or asks for on the data connection is progress; its close isn't (after a close before
        # any file the watchdog stays off, below)
        if (low.startswith('[data] ') and not low.startswith(('[data] session ended', '[data] connection ended'))
                or 'gfp5 file complete' in low):
            progress_at = time.monotonic()
            if low.startswith('[data] echo done'):
                echo_done = True
        if low.startswith('[cmd] 0x94 '):
            pending_94 = True
        elif pending_94 and low.startswith('[cmd] body: '):
            # the PS5's end of the session: 0100000000000000 after a send-back that worked, 0000000000000000 after one
            # that failed in the one pair of logs seen so far (#126). Logged for reports, not acted on.
            pending_94 = False
            log('The PS5 ended the transfer session (0x94, body %s).' % line[len('[cmd] body: '):].strip()[:32])
        elif low.startswith('[cmd] '):
            pending_94 = False
        if low.startswith('[data] cmd='):
            pending_b2 = low.startswith('[data] cmd=0xb2 ')
        elif pending_b2 and low.startswith('[data] body ('):
            pending_b2 = False
            ftype = b2_request_type(line)
            if ftype == 1 and not catalogue_sent:
                catalogue_sent = got_catalogue = True
                log('The PS5 downloaded the transfer catalogue.')
            elif ftype == 3 and not stat_seen:
                stat_seen = True
                log('The PS5 requested save file headers before transferring.')
        if low.startswith(UNSUPPORTED_REQUEST):
            # a note for the hint of a close before any file. The source ends the control connection after a request it
            # doesn't support, so the PS5 closes on a new one: the note waits for that close, or goes with a file.
            unsupported = True
            log(line)
        refusal = upload_settings_refused(line)
        if refusal is not None:
            # consettings-161 (GitHub #436, #244): Console Settings is ticked. The send tool sent no setting and ended the
            # transfer; the send ends here, before the PS5 tries again. The PS5 asks for its settings after the last save
            # file (#244), so the card says whether the save files had gone across first.
            sent = files or (refusal.get('files') if isinstance(refusal.get('files'), int) else 0)
            log('The PS5 asked for its console settings (%s on the %s connection): Console Settings is ticked in Data '
                'Transfer. Save Garage never sends console settings, so it sent none and ended the transfer%s.'
                % (refusal.get('cmd') or '0xb4', refusal.get('channel') or 'data',
                   ' after %d of %d save files had gone across' % (min(sent, total), total) if sent else
                   ', before any save file'))
            raise Fail('console_settings_ticked', '%s on the %s connection, %d of %d files sent'
                       % (refusal.get('cmd') or '0xb4', refusal.get('channel') or 'data', min(sent, total), total),
                       info={'afterFiles': bool(sent), 'files': min(sent, total), 'total': total})
        event = upload_fallback_event(line)
        if event is not None:
            secs, where = event.get('seconds') or 20, {'global': 'global', 'local-only': 'local-only (fd..)'}.get(
                event.get('advertised'), 'link-local')
            waiting_for_data = False            # the close that ends this try is the switch, not a PS5 giving up
            if where != 'global' and not data_seen:
                remember_ipv6_answer(c, 'stalled')
            if event.get('to') == 'ipv4':
                fell_back = True
                remember_ipv4(c)
                log('No data connection came %d s after the PS5 was told to fetch the save over IPv6 (this computer\'s '
                    '%s address). Save Garage ended that try and switched this send to IPv4, and remembers IPv4 for '
                    'this PS5. If the PS5 shows an error, pick Save Garage on it again.' % (secs, where))
                if no_global_known:     # #286: the IPv4 answer is still tried, but the card says what is known to work
                    no_global_card()
                else:
                    stage('waiting_console', hint={'code': 'ipv4_fallback', 'platform': sys.platform})
            else:
                log('No data connection came %d s after the PS5 was told to fetch the save over IPv6 (this computer\'s '
                    '%s address), and the PS5 did not reach this computer over IPv4, so there is no IPv4 address to '
                    'switch to.' % (secs, where))
                if no_global_known:
                    no_global_card()
                else:
                    stage('waiting_console', hint={'code': 'ipv6_data_unreached', 'platform': sys.platform})
            continue
        if low.startswith('[compat] console info advertises data address ipv4 '):
            v4_answered = True
        if low.startswith('[compat] console info advertises data address '):
            # link-local, or a unique local fd... address (#291): neither is a global one
            link_local_answer = low.startswith(('[compat] console info advertises data address ipv6 link-local ',
                                                '[compat] console info advertises data address ipv6 local-only '))
            if low.startswith('[compat] console info advertises data address ipv6 ') and not link_local_answer:
                no_global_known = False         # a global IPv6 answer: this computer has one after all
        if 'asked for the newer console info' in low and low.startswith('[compat] '):
            if no_global_ipv6 and not data_seen:
                no_global_card()                # the card stays over the PS5's next try (its reconnect cleared it)
        if low.startswith(("[compat] the data connection reached this pc's link-local",
                           "[compat] the data connection reached this pc's local-only")):
            remember_ipv6_answer(c, 'reached')
        if low.startswith(NO_GLOBAL_IPV6[0]):
            no_global_known = True
        if low.startswith(IPV4_SWITCH_NO_IPV6) and not files:
            v4_card = {'code': 'ipv4_no_ipv6', 'platform': sys.platform}
            with LOCK:
                JOB['hint'] = v4_card
        elif low.startswith(IPV4_SWITCH_IGNORED):
            v4_card = None                      # this computer has an IPv6 address for the PS5 now
        if (low.startswith('[compat] no data connection ') and not data_seen
                and ('after the answer: it advertised a link-local' in low
                     or 'after the answer: it advertised a local-only' in low)):
            remember_ipv6_answer(c, 'stalled')  # the 30 s watch: no data connection after a link-local answer
            if no_global_known:
                no_global_card()
        hint = upload_network_hint(line)
        if hint:
            stage('waiting_console', hint=hint)
            log('The console connection needs a local IPv6 address. Waiting for reconnection.')
            continue
        if not searched and SEARCH_LINE.match(low):     # the first search only: the PS5 looks every few seconds
            searched = True
            log('The PS5 searched for Save Garage.')
        if 'srch' in low or not line:
            continue
        note = listener_note(line, c['host'])
        if note:
            log(note)                   # linuxsend-160: what the search listener had, and whether anything came
            continue
        note = transfer_path_note(line) or data_address_note(line)
        if note:
            log(note)
        if not data_seen and low.startswith(NO_GLOBAL_IPV6[1]):
            # ipv6detect: the PS5 asked over IPv6 and re-sent its power request without opening the data connection, and
            # dt_source found no global IPv6 on the adapter facing the PS5, so it can only point the console at a
            # link-local address a stuck console (the CFI-71xx pattern, #56) won't reach. Steer to the IPv4 path up front
            # (this fires around the second power request, seconds in, well before the ~30 s console timeout), rather than
            # waiting for the two-disconnect ipv6_data_unreached hint. The send-back keeps waiting and the transport is
            # unchanged: a console that does accept the link-local address still opens its data connection and the next
            # '[data] connection from' clears this hint, so a send-back that already works is untouched. The hint is
            # re-set on each reconnection (a fresh control connection clears it to console_connected first); the log line
            # goes once.
            # 1.57.0 (#286): the card no longer steers to IPv4, which PS5s asking for the newer answer turn down (#7)
            no_global_known = True
            no_global_card()
        if '[data] connection from' in low or '[tcp] connection from' in low:
            log(connection_note(line))
        note = registry_note(line)
        if note:
            log(note)
        if low.startswith(ECHO_LINES):          # the data channel's 0x92 (issue #126): its size, how far it got
            log(line[len('[data] '):])
        if 'session ended' in low or 'connection ended' in low or 'traceback' in low or 'error' in low:
            refused_key_request(t0, upload=True)    # a channel closed because GarlicSaves turned its key request down
        if 'could not read windows network adapters' in low:
            raise Fail('adapter_query_failed', line)
        if 'psutil package is missing' in low:
            raise Fail('tool_failed', line)     # a source checkout that predates the psutil requirement
        if '[compat] the ps5 asked for the newer console info' in low:
            waiting_for_data = not data_seen
        elif '[data] connection from' in low:
            data_seen = True
            waiting_for_data, disconnects, no_global_ipv6 = False, 0, False
            if (fell_back or auto_ipv4) and 'over IPv4' in connection_note(line):
                remember_ipv4(c, worked=True)
                if fell_back:
                    log('The PS5 opened its data connection over IPv4 after the switch.')
            stage('console_connected', hint=v4_card)
        elif waiting_for_data and not files and '[cmd] session ended: connection closed' in low:
            waiting_for_data = False
            disconnects += 1
            if link_local_answer:               # the PS5 gave up on this computer's link-local address (#286)
                remember_ipv6_answer(c, 'stalled')
                if no_global_known:
                    no_global_card()
            if disconnects >= 2 and not no_global_ipv6:     # the specific no-global-IPv6 steer wins over the generic one
                stage('waiting_console', hint={'code': 'ipv6_data_unreached', 'platform': sys.platform})
                log('The console reconnected without opening the IPv6 data connection (TCP 1005).')
        if '[tcp] connection from' in low:
            if files == total and finished:
                # portleft-160: the PS5 came back after it had every file and finished (it restarts then): the send is
                # not back at "PS5 connected", it waits UPLOAD_SETTLE at most for the close
                log('The PS5 connected again after every file had arrived and it had finished the transfer (it most '
                    'likely restarted).')
                continue
            # A new control connection starts a fresh attempt. Never pool receipts across attempts.
            if (files or finished or closed) and not (finished and files == total):
                completed.clear()
                files, finished, closed = 0, False, False
                streaming = False
                with LOCK:
                    JOB['progress'] = {'files': 0, 'total': total}
            pending_b2 = False
            catalogue_sent = False
            stat_seen = False
            transfer_logged = False
            drain_until = None
            if disconnects < 2:
                stage('console_connected', hint=v4_card)
        elif 'gfp5 id=' in low and ' path=' in low and files == 0:
            if ' type=3 ' in low:
                if not stat_seen:
                    stat_seen = True
                    log('The PS5 requested save file headers before transferring.')
            else:
                if overwrite and not transfer_logged:
                    transfer_logged = True
                    log('The PS5 accepted the catalogue and started transferring save files.')
                unsupported = False
                streaming = True
                stage('transferring', hint=None, keyBusy=False)
        elif drain_until is not None and '[data] gfp5 chunk' in low:
            drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
        elif 'gfp5 file complete' in low:
            match = re.search(r'GFP5 file complete id=(\d+) bytes=(\d+) path=(.+)$', line)
            if not match:
                continue
            key = (match[1], match[3])
            if expected.get(key) != int(match[2]):
                raise Fail('upload_incomplete', receipt_mismatch(match[3], int(match[2]), expected.get(key)))
            if key not in completed:
                completed.add(key)
                files = len(completed)
                streaming = True
                if files == total and all_at is None:
                    all_at = time.monotonic()
                if closed and not (finished and files == total):
                    if drain_until is None:     # the first file since a close with none: that close's hint goes
                        stage('waiting_receipts', hint=None)
                    drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
                elif files == 1:
                    stage('transferring', hint=None, keyBusy=False)
            with LOCK:
                JOB['progress'] = {'files': files, 'total': total}
        elif 'response complete cmd=0xb3' in low:
            finished = True
        elif 'response complete cmd=0x94' in low:
            closed = True
            if files and not (finished and files == total):
                stage('waiting_receipts', hint=None)
                # Data and control lines come from different threads. A late receipt or
                # a new control connection can still arrive after this notification.
                drain_until = time.monotonic() + UPLOAD_RECEIPT_WAIT
            elif not files:
                # A control-session close does not report what is on the destination console.
                with LOCK:
                    network_hint = isinstance(JOB.get('hint'), dict)
                if not network_hint:
                    if overwrite and not unsupported and (catalogue_sent or stat_seen):
                        hint_code = 'upload_overwrite_rejected'
                        if stat_seen:
                            log('Replace without deleting: the PS5 read the catalogue and save headers, then stopped before transferring files (0 of %d).' % total)
                        else:
                            log('Replace without deleting: the PS5 downloaded the catalogue and stopped without requesting save files (0 of %d).' % total)
                    elif not unsupported and (catalogue_sent or stat_seen):
                        # the PS5 read what Save Garage offers and stopped without asking for a file: the PS5's "no data
                        # to transfer" (CE-120064-3, exho.service, 1.50.0), which a GTA VI save still on it causes
                        hint_code = 'upload_save_on_ps5'
                        log('The PS5 read the save list%s and stopped before asking for any file (0 of %d): a GTA VI save '
                            'is most likely still on the PS5 (CE-120064-3). Delete it on the PS5, then start Data Transfer again.'
                            % (' and save headers' if stat_seen else '', total))
                    else:
                        hint_code = 'upload_no_files_unsupported' if unsupported else 'upload_no_files_yet'
                        log('Control session ended before the first file completed (0 of %d).' % total)
                    stage('waiting_console', hint=hint_code)
                unsupported = False             # it was this close's: a later attempt starts without it
                progress_at = None              # the PS5 closed: the page waits for the player, not for the PS5
        elif 'address already in use' in low or 'winerror 10048' in low:
            if bind_busy or not DT_PROMPT.sub('', low).startswith(SESSION_ENDS):
                raise port_in_use_fail(line, bind_busy)
            # portleft-160 (Discord, Windows, 1.59.5): "[data] connection ended: OSError: [WinError 10048]" is one
            # connection of the PS5 that ended, not a listener: the tool's own connection to Save Garage's key relay on
            # this computer was refused a local port. The send-back goes on: the PS5 can try that connection again.
            log('One connection of the PS5 ended because this computer refused the send tool a local connection to '
                'Save Garage\'s key relay (%s). The listeners are fine; the PS5 can try again.' % line.strip()[-120:])
        elif 'traceback' in low or 'error' in low:
            log(line)
        if closed and finished and files == total:
            break
    if auto_ipv4 and v4_answered and not data_seen and not (remembered or {}).get('worked') and not CANCEL.is_set():
        # the remembered IPv4 answer never worked for this PS5, and didn't now: the next send tries IPv6 again
        forget_ipv4(c)
        log('The PS5 opened no data connection over IPv4 either, so Save Garage no longer remembers IPv4 for it. '
            'The next send tries IPv6 again.')
    if CANCEL.is_set() and files != total:
        raise Fail('cancelled', 'send-back cancelled (%d of %d files)' % (files, total))
    if denied and not files:
        # #333: the send tool was refused a port or a file before any file went: that, not the network, ended the send
        if OLD_MAC_PORTS and denied.get('kind') != 'file':
            log('This Mac runs macOS %s. Before 10.14, macOS lets only an administrator use ports below 1024, and the '
                'PS5 needs 1004 to 1006 (GitHub #374).' % '.'.join(map(str, privports.mac_version() or ())))
        raise Fail('send_permission', denied_words(denied), info={'refused': denied})
    if bind_busy and not files:
        raise port_in_use_fail('%s already in use' % port_words(bind_busy), bind_busy)
    gave_up = gave_up_due()
    if gave_up is not None and time.monotonic() >= gave_up and files != total:
        # 1.60.0: every key request of this send came to nothing and the PS5 stopped trying: it gave up on its keys
        refused_key_request(t0, upload=True)
        last = keyless()[-1]
        log('Stopped waiting: no transfer keys came for any of the PS5\'s %d tries, and the PS5 stopped trying %d min '
            'ago. Keys GarlicSaves finishes later are for those closed connections and can\'t be used for a new one.'
            % (len(keyless()), KEYS_GAVE_UP // 60))
        raise Fail('send_keys_late', last.summary())
    due = idle_due()
    if due is not None and time.monotonic() >= due and files != total:
        # 1.57.0: nothing from the PS5 for UPLOAD_IDLE while waiting for it: the send ends, so it can be started again
        detail = idle_detail(UPLOAD_IDLE // 60, seen)
        log('Stopped waiting: %s.' % detail)
        raise Fail('upload_no_ps5', detail)
    if drain_until is None and stall_at() is not None and time.monotonic() >= stall_at() and files != total:
        # GitHub #189: the PS5 went quiet on the data connection and never asked for (the rest of) the save
        limit = UPLOAD_STALL_FILES if streaming else UPLOAD_STALL
        detail = stall_detail(limit // 60, files, total, echo_done, got_catalogue)
        log('Stopped waiting: %s.' % detail)
        raise Fail('upload_stalled', detail)
    settled = settle_due()
    if settled is not None and time.monotonic() >= settled and not CANCEL.is_set():
        waited = int(time.monotonic() - all_at)
        if files == total and finished:
            # every file whole and the PS5's finish: only its close is missing, as when it restarts at once
            log('Every file arrived whole and the PS5 finished the transfer (0xB3), but it did not close the session '
                '(0x94) within %d s: it most likely restarted to finish. Counted as sent.' % waited)
            closed = True
        elif files != total:
            log('Stopped waiting: every file had arrived %d s ago, then the PS5 started over without sending more.' % waited)
            raise Fail('upload_unconfirmed', '%d of %d files arrived in an earlier try; the PS5 didn\'t finish the transfer'
                       % (total, total))
        else:
            log('Stopped waiting: every file arrived whole %d s ago, and the PS5 did not finish the transfer.' % waited)
    if files and (files != total or not finished or not closed):
        # Every file arrived whole (each receipt is checked against the manifest) but the PS5 never sent its finish or
        # close: GitHub issue #125's save was in the game with every edit. Say that, not "only part of the save".
        code = 'upload_unconfirmed' if files == total else 'upload_incomplete'
        raise Fail(code, receipts_short(files, total, [p for k, p in expected if (k, p) not in completed]))
    if not (closed and finished and files == total):
        refused_key_request(t0, upload=True)
        raise Fail('upload_failed', 'process ended')
    time.sleep(3)
    remember_recovery(None)
    (source_snapshot(sess) / 'uploaded').touch()                 # a download that was sent back is not picked up again
    stage('uploaded')
    with LOCK:
        STATE['readyToUpload'] = False
