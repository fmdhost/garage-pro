# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Compare two saves (Garage Pro): GET /api/compare. It is not imported on its own: app.py runs it in
# app's namespace (_include('app_compare')), so its names are app.<name> and it uses app's globals.

# ---------------- Compare two saves (Garage Pro; engine/savecompare.py, docs/API.md "GET /api/compare") ----------------
# Two saves of the open download, read side by side: which money rows, sections and values differ. Read only: nothing is
# written, sent or kept. Both saves have to be decrypted (slot_by_file), as for every other read of a save.
import savecompare


def compare_view(query):
    """GET /api/compare?a=<file>&b=<file>: (status, body) for H._send. 404 no_slot when either isn't an open,
    decrypted save of this session; 400 same_file when both name one; 422 not_comparable when one can't be read."""
    names = [(query.get(k) or [''])[0] for k in ('a', 'b')]
    if names[0] == names[1]:
        return 400, {'error': 'same_file'}
    slots = [slot_by_file(n) if STATE.get('session') else None for n in names]
    if not all(slots):
        return 404, {'error': 'no_slot', 'missing': [n for n, s in zip(names, slots) if not s]}
    try:
        out = savecompare.compare(slot_bytes(slots[0]), slot_bytes(slots[1]))
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_comparable', 'detail': str(e)[:200]}
    titles = [s.get('title') for s in slots]
    return 200, dict(out, a={'file': names[0], 'title': titles[0]}, b={'file': names[1], 'title': titles[1]})


# ---------------- Save health check (Garage Pro; engine/savehealth.py, docs/API.md "GET /api/health") ----------------
import savehealth


def health_view(query):
    """GET /api/health?file=<file>[&edited=1]: (status, body). 404 no_slot when it isn't an open, decrypted save of this
    session. edited=1 (Garage Pro, the Send step): the save as it would be sent, with the edits it has."""
    name = (query.get('file') or [''])[0]
    slot = slot_by_file(name) if STATE.get('session') else None
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    b, edited = slot_bytes(slot), False
    if (query.get('edited') or [''])[0] == '1' and slot.get('applied'):
        try:
            b, _ = savedit.apply(b, slot['applied'])
            edited = True
        except Exception as e:                  # edits that don't apply are a finding of their own
            return 200, {'status': 'fail', 'ok': False, 'edited': True, 'file': name, 'title': slot.get('title'),
                         'checks': [{'id': 'edits', 'status': 'fail', 'detail': str(e)[:200]}], 'counts': {'fail': 1}}
    out = savehealth.check(b)
    return 200, dict(out, file=name, title=slot.get('title'), edited=edited)


# ---------------- Search a save (Garage Pro; engine/savesearch.py, docs/API.md "GET /api/search") ----------------
import savesearch


def search_view(query):
    """GET /api/search?file=<file>&q=<text>: (status, body). 404 no_slot when it isn't an open, decrypted save of this
    session; 400 empty or too_short for a query that would match nearly everything; 422 not_searchable."""
    name = (query.get('file') or [''])[0]
    q = (query.get('q') or [''])[0][:200]
    slot = slot_by_file(name) if STATE.get('session') else None
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    try:
        out = savesearch.search(slot_bytes(slot), q)
    except savesearch.SearchError as e:
        return 400, {'error': e.code}
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_searchable', 'detail': str(e)[:200]}
    return 200, dict(out, file=name, title=slot.get('title'))


# ---------------- Packs and kits (Garage Pro; engine/gppacks.py, docs/API.md "Packs and kits") ----------------
# Packs and kits only work out edits (copyedits.translate on a copy of the save); the page sends them with /api/patch,
# the same request the Edit step's Save makes, so writing, backups and the review are Save Garage's own. "send" is the
# save's own edits (slot['applied']) with the new ones added, since /api/patch replaces a save's whole set of edits.
import gppacks

GP_KITS = gppacks.Kits(DATA)


def _gp_slot(query):
    name = (query.get('file') or [''])[0]
    slot = slot_by_file(name) if STATE.get('session') else None
    return name, slot


def _gp_limit(name):
    return savedit.AUTOSAVE_MAX if name == savedit.AUTOSAVE_FILE else None


def gp_pack_view(query):
    """GET /api/gp/pack?file=&id=: a pack's edits as that save takes them. Without id: the packs."""
    pid = (query.get('id') or [''])[0]
    if not pid:
        return 200, {'packs': gppacks.PACKS}
    name, slot = _gp_slot(query)
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    try:
        b = slot_bytes(slot)
        out = gppacks.preview(gppacks.pack_edits(pid, b), b, _gp_limit(name))
        out['send'], out['adds'] = gppacks.with_save(slot.get('applied'), out['edits'], b, _gp_limit(name))
    except gppacks.PackError as e:
        return 400, {'error': e.code, 'detail': e.detail}
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_packable', 'detail': str(e)[:200]}
    return 200, dict(out, id=pid, file=name, selectionId=STATE.get('selectionId'))


def gp_kit_view(query):
    """GET /api/gp/kit?file=&id=: a kit's edits as that save takes them. Without id: the saved kits."""
    kid = (query.get('id') or [''])[0]
    if not kid:
        return 200, {'kits': GP_KITS.list(), 'parts': list(gppacks.KIT_PARTS)}
    name, slot = _gp_slot(query)
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    try:
        kit = GP_KITS.get(kid)
        b = slot_bytes(slot)
        out = gppacks.preview(gppacks.kit_edits(kit.get('parts') or {}, b), b, _gp_limit(name))
        out['send'], out['adds'] = gppacks.with_save(slot.get('applied'), out['edits'], b, _gp_limit(name))
    except gppacks.PackError as e:
        return 400, {'error': e.code, 'detail': e.detail}
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_packable', 'detail': str(e)[:200]}
    return 200, dict(out, id=kid, name=kit['name'], file=name, selectionId=STATE.get('selectionId'))


def gp_kit_post(body):
    """POST /api/gp/kits {"action": "save", "file", "name", "parts": [...]} | {"action": "delete", "id"}
    | {"action": "export", "id"} -> {"code"} | {"action": "import", "code", "name"?}: a kit shared as a code."""
    body = body if isinstance(body, dict) else {}
    try:
        if body.get('action') == 'export':
            return 200, {'code': gppacks.to_code(GP_KITS.get(body.get('id')))}
        if body.get('action') == 'import':
            name, parts = gppacks.from_code(body.get('code'))
            name = str(body.get('name') or '').strip() or name or 'Shared kit'
            kit = GP_KITS.save(name, parts, source='code')
            return 200, {'kit': {'id': kit['id'], 'name': kit['name']}, 'kits': GP_KITS.list()}
        if body.get('action') == 'delete':
            GP_KITS.delete(body.get('id'))
            return 200, {'kits': GP_KITS.list()}
        if body.get('action') == 'save':
            name, slot = _gp_slot({'file': [str(body.get('file') or '')]})
            if not slot:
                return 404, {'error': 'no_slot', 'missing': [name]}
            parts = body.get('parts') if isinstance(body.get('parts'), list) else None
            b = slot_bytes(slot)
            if slot.get('applied'):
                b, _ = savedit.apply(b, slot['applied'])   # the save as it is now, with the edits it has
            kit = GP_KITS.save(body.get('name'), gppacks.capture(b, parts), source=slot.get('title') or name)
            return 200, {'kit': {'id': kit['id'], 'name': kit['name']}, 'kits': GP_KITS.list()}
    except gppacks.PackError as e:
        return 400, {'error': e.code}
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_packable', 'detail': str(e)[:200]}
    return 400, {'error': 'bad_request'}


# ---------------- PS5 connection check (Garage Pro; engine/gpps5check.py, GET /api/gp/ps5check) ----------------
# Every known reason a PS5 download or send back fails, checked at once with Save Garage's own helpers (probe_host,
# discover, route_ip, winfirewall.status, computer_ipv6), read only. ui/ps5.html words the answer.
import gpps5check


def ps5check_view():
    console = STATE.get('console')
    if not console:
        try:
            console = json.loads((DATA / 'last_console.json').read_text('utf-8'))
        except Exception:
            console = None

    def v6(host):
        a = computer_ipv6(host)
        if a is None:
            return None
        return bool(a.get('global') or a.get('linkLocal'))

    return 200, gpps5check.run_checks(
        console, route_ip, probe_host, discover,
        (lambda: winfirewall.status(FW_PROGRAM)) if winfirewall.supported() else (lambda: None),
        v6, bool(getattr(G, 'proxy', None)), gpps5check.vpn_adapters)


# ---------------- Save profile card (Garage Pro, Dec 2026; ui/profile.html draws it) ----------------
def gp_profile_view(query):
    """GET /api/gp/profile?file=<file>: a save's numbers for its card, as it is now (its edits included). Read only."""
    name = (query.get('file') or [''])[0]
    slot = slot_by_file(name) if STATE.get('session') else None
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    b = slot_bytes(slot)
    if slot.get('applied'):
        try:
            b, _ = savedit.apply(b, slot['applied'])
        except Exception:
            pass
    out = {'file': name, 'title': slot.get('title'), 'subtitle': slot.get('subtitle')}

    def part(key, fn):
        try:
            out[key] = fn()
        except Exception:                       # an early save lacks some records: the card shows what it has
            out[key] = None
    import checklist
    import guns
    import garage
    ck = {}
    part('_ck', lambda: ck.setdefault('r', checklist.read(b, items=False)))
    out.pop('_ck', None)
    r = ck.get('r')
    if r:
        out['percent'] = round(float(r['overall'].get('stored') or r['overall'].get('computed') or 0), 1)
        story = next((ln for ln in r['lines'] if ln['key'] == 'story'), None)
        out['story'] = round(float(story['percent']), 1) if story and story.get('percent') is not None else None
        out['lines'] = {'done': sum(1 for ln in r['lines'] if ln.get('done')), 'of': len(r['lines'])}
    part('money', lambda: {
        'bank': sum(it.get('spendable', it['value']) for it in money.scan(b)['items'] if it['kind'] == 'bank' and isinstance(it.get('value'), int)),
        'cash': sum(it['value'] for it in money.scan(b)['items'] if it['kind'] == 'cash' and isinstance(it.get('value'), int))})
    part('guns', lambda: {c['key']: len(c.get('owned') or []) + len(c.get('experimentalOwned') or []) + len(c.get('legendaryOwned') or [])
                          for c in guns.read(b).get('characters') or [] if not c.get('problem')})

    def cars():
        g = garage.read(b)
        if g.get('problem'):
            return None
        return {'owned': sum(1 for x in g['catalogue'] if x['owned']) + sum(1 for x in g['editionCars'] if x['owned']),
                'names': [x['label'] for x in g['catalogue'] if x['owned'] and x.get('label')][:6]}
    part('cars', cars)
    return 200, out


# ---------------- Community kits (Garage Pro, Dec 2026; packs.html) ----------------
# gallery.json in the Garage Pro repo, read fresh (an hour's cache) so kits can be added without a release; the copy in
# ui/gallery.json when GitHub can't be reached. Every kit's code passes gppacks.from_code before it is listed, and
# "Add to my kits" stores it as any shared code (POST /api/gp/kits import): nothing in the file runs or is trusted.
GP_GALLERY_URL = 'https://raw.githubusercontent.com/fmdhost/garage-pro/main/ui/gallery.json'
_GP_GALLERY = {'at': 0, 'doc': None}


def _gallery_doc():
    import gpupdate
    if _GP_GALLERY['doc'] and time.time() - _GP_GALLERY['at'] < 3600:
        return _GP_GALLERY['doc'], 'github'
    try:
        doc = json.loads(gpupdate.fetch(GP_GALLERY_URL, limit=1 << 20).decode('utf-8'))
        if isinstance(doc, dict) and isinstance(doc.get('kits'), list):
            _GP_GALLERY.update(at=time.time(), doc=doc)
            return doc, 'github'
    except Exception:
        pass
    try:
        return json.loads((ROOT / 'ui' / 'gallery.json').read_text('utf-8')), 'bundled'
    except Exception:
        return {'kits': []}, 'none'


def gp_gallery_view():
    """GET /api/gp/gallery: {kits: [{id, en, ar, den, dar, code, sizes}], source}: only kits whose code checks out."""
    doc, source = _gallery_doc()
    out = []
    for k in doc.get('kits')[:60] if isinstance(doc.get('kits'), list) else []:
        if not isinstance(k, dict):
            continue
        try:
            _, parts = gppacks.from_code(k.get('code'))
        except gppacks.PackError:
            continue
        word = lambda key, n: re.sub(r'[\x00-\x1f\x7f]', '', str(k.get(key) or ''))[:n]
        out.append({'id': word('id', 40), 'en': word('en', 60), 'ar': word('ar', 60), 'den': word('den', 240), 'dar': word('dar', 240),
                    'code': k['code'], 'sizes': gppacks._sizes(parts)})
    return 200, {'kits': out, 'source': source}

