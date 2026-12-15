# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Encrypted PS5 saves: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_encsaves')), so its names are app.<name> and it uses app's globals.

# ---------------- Encrypted PS5 saves: a jailbroken PS5, or one that can't use Data Transfer. EXPERIMENTAL --------------
# (docs/API.md, "Encrypted PS5 saves"; engine/encsave.py). The player copies an encrypted save image off the PS5 over FTP
# (sdimg_SAVEDATASARC0001, sdimg_sce_sdmemory, or a zip of the title folder) and chooses it here. A job decrypts it with
# the player's own GarlicSaves sign-in (W, so the local worker steps in as it does for a download), or with the local
# worker alone when there is no sign-in, and opens it in the editor as a file on this computer (open_decrypted), keeping
# the image and its whole decrypted folder (sce_sys with the keystone, chives.json, chives.dat) in the session's
# encrypted/ folder. Export is a second job: the edited save goes back into that folder, chives.dat's header gets the
# current time, and it is encrypted for the account in param.sfo's ACCOUNT_ID (or one the player gives), to an image of
# the same size the player copies back over the original, with the game closed. Nothing is sent to the PS5.
# The /api/local-enc/ endpoints answer this computer only, as every /api/local- endpoint does (H._local_only).
import encsave

ENC_DIR = 'encrypted'                        # in a decrypted-edits session: what the export needs
ENC_TRANSIENT = ('work', 'export')           # not carried over when the save is opened again
ENC_KEEP = 6                                 # uploads kept in the data folder's encrypted/uploads/


def enc_root():
    return DATA / 'encrypted'


def enc_crypto_ready():
    """Whether an encrypted save can be decrypted and encrypted now: a GarlicSaves sign-in, or a local worker that does
    the save crypto (an official build with the codec keys). state.encryptedCrypto for the page."""
    return bool(G.key) or _CRYPTO_FALLBACK is not None


def enc_backend():
    """What decrypts and encrypts an encrypted save: W with a sign-in (GarlicSaves, with the local worker stepping in when
    GarlicSaves is busy or down), else the local worker on its own, else Fail('not_signed_in')."""
    if G.key:
        return W
    if _CRYPTO_FALLBACK is not None:
        return _CRYPTO_FALLBACK
    raise Fail('not_signed_in')


def enc_store(name, data):
    """Keep what the player chose (encsave.read_upload: one image, or the story images of a zip) in encrypted/uploads/<id>/,
    and say what it holds: {'id', 'fileName', 'saves': [{'name', 'inner', 'size', 'autosave'}], 'created'}."""
    try:
        saves = encsave.read_upload(name, data)
    except encsave.EncSaveError as e:
        raise Fail(e.code, e.detail, info={'found': e.found} if e.found else None)
    root = enc_root() / 'uploads'
    uid = secrets.token_hex(12)
    d = root / uid
    d.mkdir(parents=True)
    for n, b in saves.items():
        (d / n).write_bytes(b)
    public = {'id': uid, 'fileName': encsave.base_name(name), 'created': int(time.time()),
              'saves': [{'name': n, 'inner': encsave.inner_name(n), 'size': len(b), 'autosave': n == encsave.AUTOSAVE_IMAGE}
                        for n, b in saves.items()]}
    (d / 'info.json').write_text(json.dumps(public), 'utf-8')
    platform_prune(root, ENC_KEEP)
    return public


def enc_upload(uid, name):
    """One image of an upload: (its path, the upload's info), or Fail."""
    d = enc_root() / 'uploads' / str(uid)
    if not isinstance(uid, str) or not XBOX_ID_RE.fullmatch(uid) or not (d / 'info.json').is_file():
        raise Fail('enc_no_upload')
    info = json.loads((d / 'info.json').read_text('utf-8'))
    if not isinstance(name, str) or name not in [s['name'] for s in info.get('saves', [])] or not (d / name).is_file():
        raise Fail('bad_slot')
    return d / name, info


def enc_keep(keep, image, top, info):
    """Lay out what an export needs, as open_decrypted copies it into a session: image/<name> (the encrypted image as the
    player chose it), source/<name> (its whole decrypted folder, sce_sys and all) and info.json."""
    name = info['name']
    (keep / 'image').mkdir(parents=True)
    shutil.copyfile(image, keep / 'image' / name)
    shutil.copytree(top, keep / 'source' / name)
    (keep / 'info.json').write_text(json.dumps(info), 'utf-8')


def enc_info(enc):
    """A session's encrypted/info.json, or None."""
    try:
        info = json.loads((Path(enc) / 'info.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return info if isinstance(info, dict) and encsave.IMAGE_RE.fullmatch(str(info.get('name'))) else None


def enc_title(enc):
    """The mission title an encrypted save had when it was opened, or None."""
    return (enc_info(enc) or {}).get('subtitle') or None


def enc_export_info(enc):
    """The last export of a session (encrypted/export/export.json), or None."""
    try:
        meta = json.loads((Path(enc) / 'export' / 'export.json').read_text('utf-8'))
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) and (Path(enc) / 'export' / str(meta.get('name'))).is_file() else None


def enc_public(dest):
    """state.encrypted for the page, for the session folder dest (docs/API.md): the image's name and size, the account
    its param.sfo names (16 hex digits) and the last export, with upToDate saying whether it holds the save as it is
    saved now. None when the session wasn't opened from an encrypted image."""
    dest = Path(dest)
    enc = dest / ENC_DIR
    info = enc_info(enc)
    if info is None:
        return None
    out = {k: info.get(k) for k in ('name', 'inner', 'size', 'account', 'titleId', 'fileName')}
    out.update(experimental=True, tested=False, export=None)
    meta = enc_export_info(enc)
    if meta:
        edited = dest / 'edited' / info['inner']
        current = edited if edited.is_file() else dest / 'dec' / info['name'] / info['inner']
        try:
            now = hashlib.sha256(current.read_bytes()).hexdigest()
        except OSError:
            now = None
        out['export'] = {k: meta.get(k) for k in ('name', 'size', 'account', 'accountChanged', 'time', 'created')}
        out['export']['cloudRisk'] = meta.get('cloudRisk') is True
        out['export']['upToDate'] = now is not None and now == meta.get('jsavSha256')
    return out


def enc_refresh():
    """After a save of the edits or an undo in a session opened from an encrypted image: state.encrypted again, so the
    page knows the last export is out of date. Under LOCK."""
    if STATE.get('localEdit') and STATE.get('encrypted') and STATE.get('session'):
        STATE['encrypted'] = enc_public(STATE['session'])


def enc_open_start(uid, name):
    """POST /api/local-enc/open: the job that decrypts one image of an upload and opens it in the editor."""
    with LOCK:
        if JOB['status'] == 'running' or STATE.get('localEdit'):
            raise Fail('busy')
    image, info = enc_upload(uid, name)
    backend = enc_backend()
    return start_job('enc-open', lambda: job_enc_open(image, name, info, backend))


def job_enc_open(image, name, upload, backend):
    """Decrypt image (as load_slot decrypts a download's slot: a damaged copy is asked for again), check that its folder
    can go back into an image (encsave.sce_sys_problem: the keystone above all), read its account from param.sfo's
    ACCOUNT_ID, check chives.dat's header, and open the save in the editor with what the export needs."""
    stage('enc_decrypting')
    work = enc_root() / 'work' / secrets.token_hex(12)
    work.mkdir(parents=True)
    try:
        try:
            slot = load_slot(work, name, image, backend)
        except Unreadable as u:
            raise Fail({'damaged': 'enc_decrypt_bad_backup' if u.backup else 'enc_decrypt_bad',
                        'decrypt': 'enc_decrypt_failed', 'empty': 'enc_save_empty'}.get(u.why, 'save_layout_changed'), name)
        stage('enc_checking')
        top = Path(slot['dir'])
        problem = encsave.sce_sys_problem(str(top))
        if problem:
            raise Fail(problem, 'the decrypted copy of %s' % name)
        sfo_raw = (top / 'sce_sys' / 'param.sfo').read_bytes()
        try:
            account = encsave.account_of(sfo_raw)
            encsave.newer_chives((top / 'chives.dat').read_bytes())    # a header that checks out, or refused now, not at export
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        size = image.stat().st_size
        said = encsave.image_size_of(str(top))
        if said is not None and said != size:
            log('chives.json says the image had %d bytes; the file has %d' % (said, size))
        try:
            # an image that isn't the size its param.sfo declares (CE-100028-1; encsave.check_allocation): the known
            # mismatch is repaired at export, any other only logged and warned about; a geometry that contradicts
            # itself is refused now, not at export
            log(encsave.allocation_line(name, encsave.check_allocation(str(top))))
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        sfo = sfo_fields(top / 'sce_sys' / 'param.sfo')
        subtitle = sfo.get('SUBTITLE') if isinstance(sfo.get('SUBTITLE'), str) else ''
        title_id = sfo.get('TITLE_ID') if isinstance(sfo.get('TITLE_ID'), str) else ''
        inner = slot['inner']
        info = {'name': name, 'inner': inner, 'size': size, 'account': account, 'titleId': title_id[:16], 'subtitle': subtitle,
                'fileName': upload.get('fileName'), 'sha256': backup_digest(image), 'created': int(time.time())}
        log('Encrypted save %s: %d bytes, %s, %s' % (name, size, title_id or 'no title ID',
                                                     'an account never activated for PSN' if account == '0' * 16 else 'an activated account'))
        keep = work / 'keep'
        enc_keep(keep, image, top, info)
        data = (top / inner).read_bytes()
        open_decrypted(inner, data, subtitle, platform_from_backup(top, inner, data, subtitle),
                       saved_at=savetimes.from_params(sfo.get('PARAMS')), encrypted=keep, in_job=True)
        stage('enc_opened')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def enc_export_start(body):
    """POST /api/local-enc/export: the job that encrypts the edited save again. body: {'selectionId', 'account': 16 hex
    digits in param.sfo's order, or none for the account the save came with}."""
    with LOCK:
        if not STATE.get('localEdit') or body.get('selectionId') != STATE.get('selectionId'):
            raise Fail('selection_changed')
        if not STATE.get('encrypted'):
            raise Fail('enc_not_open')
        if JOB['status'] == 'running':
            raise Fail('busy')
        selection, info = STATE['selectionId'], enc_info(Path(STATE['session']) / ENC_DIR)
    if info is None:
        raise Fail('enc_not_open')
    given = body.get('account')
    try:
        account = info['account'] if given in (None, '') else encsave.checked_account(given)
    except encsave.EncSaveError as e:
        raise Fail(e.code, e.detail)
    backend = enc_backend()
    return start_job('enc-export', lambda: job_enc_export(selection, account, backend))


def job_enc_export(selection, account, backend):
    """The edited save (as saved: local_result) into a copy of the source image's decrypted folder, with chives.dat's
    header made the newest (encsave.build_workspace), encrypted for account, and checked to have the size of the image it
    came from. Kept in the session's encrypted/export/ under the image's own name, for /api/local-enc/download."""
    with LOCK:
        if not STATE.get('localEdit') or STATE.get('selectionId') != selection:
            raise Fail('selection_changed')
        sess, slot = Path(STATE['session']), STATE['slots'][0]
    enc = sess / ENC_DIR
    info = enc_info(enc)
    if info is None:
        raise Fail('enc_not_open')
    name = info['name']
    stage('enc_preparing')
    jsav = local_result(slot).read_bytes()
    if name == savedit.AUTOSAVE_FILE and len(jsav) > savedit.AUTOSAVE_MAX:
        # the Autosave goes back into a fixed 2 MiB memory.dat, as job_patch refuses it for a send-back
        raise Fail('save_autosave_too_big', '%d bytes, at most %d' % (len(jsav), savedit.AUTOSAVE_MAX))
    work = enc / 'work'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        try:
            z, made = encsave.build_workspace(str(enc / 'source' / name), name, jsav, account, str(work))
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        log('Export: header time %d, %s account%s' % (made['time'], 'zero' if made['account'] == '0' * 16 else 'the',
                                                      ' (changed from the save\'s own)' if made['accountChanged'] else ''))
        log(encsave.allocation_line(name, made['allocation']))
        stage('encrypting')
        out = work / ('out-' + name)
        backend.encrypt(z, made['account'], str(out), on_status=lambda s: log('encrypt: ' + s))
        stage('enc_checking')
        # the size of the image it came from, or the one normalize_allocation made it so the encrypt worker can finish
        # it (1.57.0, encsave.cow_unaligned: 163 -> 160 blocks)
        blocks = made['allocation'].get('newImageBlocks')
        size = blocks * encsave.PFS_BLOCK if blocks and blocks != made['allocation'].get('imageBlocks') else info['size']
        try:
            encsave.check_result(str(out), size)
        except encsave.EncSaveError as e:
            raise Fail(e.code, e.detail)
        risk = bool(allocation_warning(out, made['allocation'], name))
        exp = enc / 'export'
        shutil.rmtree(exp, ignore_errors=True)
        exp.mkdir()
        os.replace(out, exp / name)
        meta = {'name': name, 'size': size, 'account': made['account'], 'accountChanged': made['accountChanged'],
                'time': made['time'], 'created': int(time.time()), 'jsavSha256': hashlib.sha256(jsav).hexdigest(),
                'cloudRisk': risk}
        (exp / 'export.json').write_text(json.dumps(meta), 'utf-8')
        with LOCK:
            if STATE.get('session') == str(sess):
                STATE['encrypted'] = enc_public(sess)
        stage('enc_exported')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def enc_download(selection):
    """GET /api/local-enc/download: the last export of the save open now, (bytes, the image's own name)."""
    with LOCK:
        if not STATE.get('localEdit') or selection != STATE.get('selectionId') or not STATE.get('encrypted'):
            raise Fail('selection_changed')
        enc = Path(STATE['session']) / ENC_DIR
    meta = enc_export_info(enc)
    if meta is None:
        raise Fail('enc_no_export')
    return (enc / 'export' / meta['name']).read_bytes(), meta['name']


def content_disposition(name):
    """attachment, with an ASCII name and the exact one in RFC 5987 form."""
    from urllib.parse import quote
    plain = re.sub(r'[^A-Za-z0-9 ._()-]', '_', name) or 'save'
    return 'attachment; filename="%s"; filename*=UTF-8\'\'%s' % (plain, quote(name))


def same_origin(origin, port=None):
    """Whether a request's Origin is this server's own page: http://<an OK_HOSTS name>:<port, this server's> (the port may
    be left out only for 80). secapp-160: until 1.60.0 any port was taken, so a page of another program's local web server could
    make requests here as if it were Save Garage's page."""
    port = PORT if port is None else port
    m = re.fullmatch(r'http://(%s)(?::(\d{1,5}))?' % '|'.join(re.escape(h) for h in OK_HOSTS), origin or '')
    return bool(m) and int(m.group(2) or 80) == port
