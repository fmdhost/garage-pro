# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Detail data for the editor: a section of engine/app.py, moved here word for word. It is not imported on its own:
# app.py runs it in app's namespace (_include('app_detail')), so its names are app.<name> and it uses app's globals.

# ---------------- detail data for the editor ----------------
CACHE = {}


def slot_by_file(name):
    """The open save `name`, ready to read and edit; None for one that isn't decrypted yet (any_slot, 1.56.0), so
    nothing reads or edits a save that isn't there yet."""
    return next((s for s in STATE['slots'] if s['file'] == name and not s.get('decrypt')), None)


def any_slot(name):
    """The save `name` of the open download, decrypted or not (state.slots[].decrypt, 1.56.0), or None."""
    return next((s for s in STATE['slots'] if s['file'] == name), None)


def ready_slots():
    """The saves of the open download that are decrypted and can be read (all of them, but for one being decrypted on
    demand)."""
    return [s for s in STATE['slots'] if not s.get('decrypt')]


MM_BASE = {}


def mm_base_words(slot):
    """EXPCODES' FORK: every car's part words in the downloads made before expcodes' fork first wrote a part swap on this console
    (all saves of those sessions, joined): what a car had before any merge. {car key: [words]}; {} when none is left."""
    import glob as _gl
    import json as _js
    import garage as _g
    try:
        sess = Path(slot['dir']).parents[2]
    except (IndexError, KeyError, TypeError):
        return {}
    dirs = sorted(d for d in sess.iterdir() if d.is_dir())
    pre = []
    for d in dirs:
        pre.append(d)
        hit = False
        for f in _gl.glob(str(d / 'mod' / '*.edits.json')):
            try:
                ga = _js.load(open(f, encoding='utf-8')).get('garage') or {}
                if ga.get('mmSwaps') or any(isinstance(x, dict) and ('put' in x or 'drop' in x) for x in ga.get('partSwaps') or ()):
                    hit = True
            except Exception:
                pass
        if hit:
            break
    key = tuple(str(d) for d in pre)
    if key in MM_BASE:
        return MM_BASE[key]
    out = {}
    for d in pre:
        for f in _gl.glob(str(d / 'dec' / '*' / 'SARC*')):
            try:
                for v in _g.read(Path(f).read_bytes())['vehicles']:
                    w = (v.get('mods') or {}).get('words')
                    if v.get('key') and w:
                        out.setdefault(v['key'], set()).update(w)
            except Exception:
                continue
    MM_BASE[key] = res = {k: sorted(v) for k, v in out.items()}
    return res


def slot_bytes(slot):
    return (Path(slot['dir']) / slot['inner']).read_bytes()


CACHE_BUILDING = {}                             # key -> the lock its one build holds (cached)
_MISSING = object()


def cached(key, fn):
    """fn() for this session, built once: the page asks for the same data from several places at once (four GET
    /api/items when Wardrobe and gear opened, each building it, 1.53.0), so a second request for a key being built
    waits for that build instead of starting its own."""
    k = (STATE['session'],) + key
    got = CACHE.get(k, _MISSING)
    if got is not _MISSING:
        return got
    with LOCK:
        building = CACHE_BUILDING.setdefault(k, threading.Lock())
    with building:
        try:
            got = CACHE.get(k, _MISSING)
            if got is _MISSING:
                got = CACHE[k] = fn()
        finally:
            with LOCK:
                CACHE_BUILDING.pop(k, None)
    return got


def is_ps5_session():
    """Whether the open save is a PS5 one (a console transfer or a PS5 file): recording optional tasks (sidemissions.py,
    experimental) is offered on PS5 saves only, the only platform it was tried on. False for Xbox Series, VIctory and
    Whiplash saves."""
    if STATE.get('xboxCloudSession'):
        return False
    plat = STATE.get('platform')
    if not isinstance(plat, dict):
        return True
    return str(plat.get('source') or 'ps5').lower() == 'ps5'


def completion_readers(b, parts=None):
    """(key, reader) for every part of the Completion tab. The checklist comes last: run in order with parts = the dict
    the results go into, it checks each line against the other parts' items (itemsAgree) without reading them again."""
    import compendium, discovery, challenges, gyms, activities, checklist, tasks, gangs, robberies, fencing, activities2, hoops, vehicles_compendium, socialposts, storyfixes, sidemissions, hideoutwatches, heistprep, shopintros, rangerewards, storyblock, encounters
    import collectibles2 as collectibles
    readers = [('stunts', lambda: savedit.stunts(savedit.section(b, money.SEC_STAT))), ('compendium', lambda: compendium.read(b)),
               ('discovery', lambda: discovery.read(b)), ('challenges', lambda: challenges.read(b)), ('gyms', lambda: gyms.read(b)),
               ('activities', lambda: activities.read(b)), ('tasks', lambda: tasks.read(b)),
               ('gangs', lambda: gangs.read(b)), ('robberies', lambda: robberies.read(b)), ('fencing', lambda: fencing.read(b)),
               ('activities2', lambda: activities2.read(b)), ('hoops', lambda: hoops.read(b)), ('vehicles', lambda: vehicles_compendium.read(b)),
               ('collectibles', lambda: collectibles.read(b)), ('missedEvents', lambda: socialposts.read(b)), ('storyFixes', lambda: storyfixes.read(b)),
               ('hideoutWatches', lambda: hideoutwatches.read(b)), ('heistPrep', lambda: heistprep.read(b)),
               ('shopIntros', lambda: shopintros.read(b)),
               ('rangeRewards', lambda: rangerewards.read(b)), ('storyBlock', lambda: storyblock.read(b)),
               ('encounters', lambda: encounters.read(b)),
               ('cheats', lambda: challenges.read_cheats(b))]
    if is_ps5_session():
        readers.append(('sidemissions', lambda: sidemissions.read(b)))
    readers.append(('checklist', lambda: checklist.read(b, parts=parts)))
    return readers


def progress_export(b):
    """Export progress (1.60.0, progexport.py): the Completion tab's parts read from b, as the export's document.
    Read only: b is never changed, and nothing is written anywhere."""
    import progexport
    parts = {}
    for key, fn in completion_readers(b, parts):
        try:
            parts[key] = fn()
        except Exception:                      # a part an early save can't show: the export leaves it out ('missing')
            parts[key] = None
    places = cached(('places', 'map'), lambda: progexport.load_places(UI / 'map' / 'places.json'))
    return progexport.build(b, parts, places, app_version=VERSION)


def completion_preview(slot, body):
    """The game's 100% checklist as it would be after these stat, gun, item, garage and Completion edits (guns, items and
    garage cars add to the compendium, which the checklist counts). Nothing is written."""
    import checklist
    c = body.get('completion') or {}
    if not isinstance(c, dict) or not isinstance(body.get('stats') or [], list) or not isinstance(body.get('guns') or {}, dict) \
            or not isinstance(body.get('items') or {}, dict) or not isinstance(body.get('garage') or {}, dict):
        raise ValueError('completion, guns, items and garage must be objects and stats a list')
    if c.get('sidemissions') and not is_ps5_session():
        return {'ok': False, 'failed': ['sidemissions'], 'detail': 'ps5_only'}
    edits = {'stats': body.get('stats') or [], 'completion': {k: c[k] for k in savedit.COMPLETION_KEYS if c.get(k)}}
    for part in ('guns', 'items', 'garage'):
        if body.get(part):
            edits[part] = body[part]
    for part in ('removeItems', 'removeClothing', 'slotsCleanup'):    # 1.57.1: the room they make counts for the adds
        if isinstance(body.get(part), dict) and body[part]:
            edits[part] = body[part]
    b = slot_bytes(slot)
    try:
        nb, _ = savedit.apply(b, edits)
    except Exception as e:                      # find which parts fail on their own, so the page can say which
        failed = []
        for k, v in edits['completion'].items():
            try:
                savedit.apply(b, {'completion': {k: v}})
            except Exception:
                failed.append(k)
        rooms = {k: edits[k] for k in ('removeItems', 'removeClothing', 'slotsCleanup') if k in edits}
        for part in ('guns', 'items', 'garage'):
            if edits.get(part):
                try:
                    savedit.apply(b, dict(rooms, **{part: edits[part]}))
                except Exception:
                    failed.append(part)
        if edits['stats']:
            try:
                savedit.apply(b, {'stats': edits['stats']})
            except Exception:
                failed.append('stats')
        # its repr, then its detail when it has one (item_limit's says who has how many: money.item_detail)
        more = getattr(e, 'detail', None)
        if more and str(e) == 'item_limit':
            more = item_limit_groups(b, more)          # 1.61.0: with what takes the slots (clothing, guns)
        return {'ok': False, 'failed': failed, 'detail': (repr(e)[:200] + (' %s' % more if more else ''))[:300]}
    r = checklist.read(nb, items=False)
    return {'ok': True, 'overall': r['overall'],
            'lines': [{'key': l['key'], 'value': l.get('value'), 'of': l.get('of'), 'percent': l.get('percent'), 'done': l.get('done')} for l in r['lines']]}


def slot_featured(slot):
    return cached(('featured', slot['file']), lambda: savedit.featured(savedit.section(slot_bytes(slot), money.SEC_STAT)))


def varying_keys():
    """Stat keys whose value differs between the slots of this download (a sign the game actually uses them)."""
    slots = ready_slots()                       # the ones decrypted so far (1.56.0): built again as more come

    def build():
        vals = {}
        for s in slots:
            groups, _ = savedit.stat_rows(savedit.section(slot_bytes(s), money.SEC_STAT))
            for g, G in groups.items():
                for r in range(len(G['value'])):
                    vals.setdefault((g, G['base'][r], G['qual'][r], G['owner'][r]), set()).add(json.dumps(G['value'][r]))
        return {k for k, v in vals.items() if len(v) > 1}
    return cached(('varies',) + tuple(x['file'] for x in slots), build)


def slot_weapons(slot):
    return cached(('weapons', slot['file']), lambda: savedit.weapons(savedit.section(slot_bytes(slot), money.SEC_INV)))


def slot_guns(slot):
    """The guns each character can be given (guns.py), or None with the reason when the save can't show them."""
    def build():
        import guns
        try:
            return guns.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('guns', slot['file']), build)


def slot_consumables(slot):
    """Each character's consumables and the most it carries (consumables.py), or None with the reason when the save
    can't show them, for the Ammo tab."""
    def build():
        import consumables
        try:
            return consumables.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('consumables', slot['file']), build)


def slot_missing_ammo(slot):
    """Ordinary ammo types each character doesn't carry yet (ammo.py, experimental), or None with the reason when the
    save can't show them, for the Ammo tab."""
    def build():
        import ammo as ammo_add
        try:
            return ammo_add.read(slot_bytes(slot)), None
        except Exception as e:                  # a save this can't read leaves the rest of the Ammo tab working
            return None, repr(e)[:200]
    return cached(('missingAmmo', slot['file']), build)


def slot_items(slot):
    """What each character has of the item catalogue (items.py), for the Wardrobe and gear section, and the saved outfits
    each can be given (outfits.py, its Saved outfits part: None with the reason in errors when this save can't show them)."""
    def build():
        import items
        b = slot_bytes(slot)
        out = items.read(b)
        out['sizeLimit'] = slot.get('sizeLimit')
        out['removable'] = items.removable_status(b)       # shop cosmetics (hair, make-up, tattoos, piercings) Remove takes out
        try:                                    # 1.52.0: why the salon may be stuck (Show details under the Remove button)
            out['salonReport'] = items.salon_report(b)
        except Exception:
            out['salonReport'] = {'problem': 'items_layout', 'characters': {}}
        try:                                    # owned garments Remove owned clothing can take out (removeclothes.py, issue #129)
            import removeclothes
            out['removableClothing'] = removeclothes.status(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['removableClothing'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # 1.57.1: what takes each character's inventory slots, and the bank rows
            import invslots                     # the game never uses that Tools & hair can take out (invslots.py)
            out['slots'] = invslots.status(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['slots'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # what each gun holds, for its Remove buttons and Reset (gungear.py, GitHub #199)
            import gungear
            out['gunGear'] = gungear.read(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['gunGear'] = {'lucia': {'problem': 'items_layout'}, 'jason': {'problem': 'items_layout'}}
        try:                                    # 1.58.0: what the story missions not finished yet still give or sell (storyblock.py)
            import storyblock
            out['storyBlock'] = storyblock.read(b)
        except Exception:                       # a save this can't read leaves the rest of the section working
            out['storyBlock'] = None
        import weaponunlocks
        out['variantStates'] = weaponunlocks.status(b)     # owned weapon variants the locker won't equip yet (fixVariants)
        try:
            import outfits
            out['outfits'], out['errors'] = outfits.read(b), {}
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['outfits'], out['errors'] = None, {'outfits': repr(e)[:200]}
        try:                                    # an inventory that breaks a rule: what is wrong and what can be repaired
            import invrepair
            out['invRepair'] = invrepair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['invRepair'] = None
            out['errors']['invRepair'] = repr(e)[:200]
        try:                                    # Lucia's story hairstyle now and the ones on offer (storyhair.py)
            import storyhair
            out['storyHair'] = storyhair.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['storyHair'] = None
            out['errors']['storyHair'] = repr(e)[:200]
        try:                                    # the parlours' tattoos, and which ones each character has (tattoos.py)
            import tattoos
            out['tattoos'] = tattoos.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['tattoos'] = None
            out['errors']['tattoos'] = repr(e)[:200]
        try:                                    # the Barber: hair, colours, beards, brows and lashes now and on offer (barber.py)
            import barber
            out['barber'] = barber.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['barber'] = None
            out['errors']['barber'] = repr(e)[:200]
        try:                                    # the nail salon: Lucia's manicure and pedicure now, and the sets she owns (nails.py)
            import nails
            out['nails'] = nails.read(b)
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['nails'] = None
            out['errors']['nails'] = repr(e)[:200]
        try:                                    # Character looks: the looks on offer and what each character's looks hold (charlooks.py)
            import charlooks
            out['charLooks'] = charlooks.read(b, lazy=True)     # the generated looks: GET /api/charlooks/presets, once
        except Exception as e:                  # a save this can't read leaves the rest of the section working
            out['charLooks'] = None
            out['errors']['charLooks'] = repr(e)[:200]
        return out
    return cached(('items', slot['file']), build)


def written_path(slot):
    """1.60.0 (npcnow, GitHub #337): the save as Save edits last wrote it, and whether that is an edited copy: a file
    opened on this computer, edited/<inner> (local_result); a download, mod/<its folder>/<inner>. The original when the
    save has no saved edits, or the edited copy is gone. Edits are always applied to the original (patch_prepare), so
    GET /api/items reads the original; this is only for what the page says the save holds now."""
    if slot.get('modified') and STATE.get('session'):
        sess = Path(STATE['session'])
        p = sess / 'edited' / slot['inner'] if STATE.get('localEdit') else sess / 'mod' / Path(slot['dir']).name / slot['inner']
        if p.is_file():
            return p, True
    return Path(slot['dir']) / slot['inner'], False


def slot_looks_now(slot):
    """1.60.0 (npcnow, GitHub #337): the look each character has in the save as last written (written_path), for NPC
    swap's and Character looks' "Lucia now: ..." line and its warning: {'written': read from the edited copy,
    'characters': {who: {'now', 'cacheMissing', 'problem'}}} (charlooks.read's fields). Until 1.60.0 the line read the
    save as downloaded, so after Save edits it still said "her own look" and players took the write as failed. Nothing
    is written. Cached per session, file, and the edited copy's size and time, so a new Save edits reads it again."""
    path, written = written_path(slot)
    st = path.stat()

    def build():
        import charlooks
        r = charlooks.read(path.read_bytes(), lazy=True)
        return {'written': written, 'characters': {w: {'now': c.get('now'), 'cacheMissing': bool(c.get('cacheMissing')),
                                                       'problem': c.get('problem')}
                                                   for w, c in (r.get('characters') or {}).items()}}
    return cached(('looksnow', slot['file'], str(path), st.st_size, st.st_mtime_ns), build)


def slot_garage(slot):
    """The Garage section's data for one save (garage.read): its vehicles, garages and spots, every property, the model
    catalogue and the budgets, with the Autosave's size limit."""
    def build():
        import garage
        out = garage.read(slot_bytes(slot))
        out['sizeLimit'] = slot.get('sizeLimit')
        return json.dumps(out, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return cached(('garage', slot['file']), build)


ITEM_CATALOG = {}


def item_catalog():
    """The item catalogue as JSON bytes, built once."""
    if 'b' not in ITEM_CATALOG:
        import items
        ITEM_CATALOG['b'] = json.dumps(items.catalog(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['b']


def garment_catalog():
    """The clothing catalogue (garments.py, read only: names, categories, outfits, links) as JSON bytes, built once."""
    if 'g' not in ITEM_CATALOG:
        import garments
        ITEM_CATALOG['g'] = json.dumps(garments.build(), ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG['g']


def garment_names(lang):
    """The wardrobe's garment names in one of the page's languages (garmentnames_i18n.py, display only) as JSON bytes,
    built once per language: {"lang", "names": {item hash: name}, "types": {type token: word}, "gameText": whether the
    game ships text in it}. An unknown language (or English) answers empty maps."""
    key = 'n:' + lang
    if key not in ITEM_CATALOG:
        import garmentnames_i18n as N
        known = lang in N.LANGS
        ITEM_CATALOG[key] = json.dumps({'lang': lang if known else 'en', 'names': N.names(lang), 'types': N.types(lang),
                                        'gameText': bool(N.LANGS.get(lang))}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return ITEM_CATALOG[key]


OUTFIT_ART_EXTS = {'.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}
OUTFIT_ART_ORDER = {'.webp': 0, '.png': 1, '.jpg': 2, '.jpeg': 3}
OUTFIT_ART_MAX = 16 * 1024 * 1024
_OUTFIT_ART_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._ -]{0,95}\.(?:webp|png|jpe?g)$', re.IGNORECASE)
_OUTFIT_ART_KEY = re.compile(r'^[a-z0-9][a-z0-9-]{0,63}$')


def _sniff_image_ext(data):
    """Identify PNG, JPEG or WebP from magic bytes, or None."""
    if not data or len(data) < 12:
        return None
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    if data.startswith(b'\xff\xd8\xff'):
        return '.jpg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return '.webp'
    return None


def outfit_art_save(key, data):
    """Save one validated user screenshot into <DATA>/outfit-art/<key>.<ext> and return the updated manifest."""
    clean = (key or '').strip().lower()
    if not _OUTFIT_ART_KEY.fullmatch(clean):
        raise Fail('bad_request')
    if not data or len(data) > OUTFIT_ART_MAX:
        raise Fail('bad_request')
    ext = _sniff_image_ext(data)
    if not ext:
        raise Fail('bad_image')
    folder = DATA / 'outfit-art'
    folder.mkdir(parents=True, exist_ok=True)
    target = (folder / f'{clean}{ext}').resolve()
    if folder.resolve() not in target.parents:
        raise Fail('bad_request')
    for old_ext in OUTFIT_ART_EXTS:
        old = (folder / f'{clean}{old_ext}').resolve()
        if folder.resolve() in old.parents and old != target:
            old.unlink(missing_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix='.tmp-art-', dir=str(folder))
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return outfit_art_manifest()


def outfit_art_remove(key):
    """Delete any user-uploaded screenshot for <key> in <DATA>/outfit-art/ and return the updated manifest."""
    clean = (key or '').strip().lower()
    if not _OUTFIT_ART_KEY.fullmatch(clean):
        raise Fail('bad_request')
    folder = DATA / 'outfit-art'
    if folder.is_dir():
        root = folder.resolve()
        for ext in OUTFIT_ART_EXTS:
            p = (folder / f'{clean}{ext}').resolve()
            if root in p.parents and p.is_file():
                p.unlink(missing_ok=True)
    return outfit_art_manifest()


def outfit_art_manifest():
    """Local user-supplied outfit screenshots in ui/art/outfits/ or <DATA>/outfit-art/ (read only: stem -> URL)."""
    items = {}
    sources = ((UI / 'art' / 'outfits', 'art/outfits/'), (DATA / 'outfit-art', '/api/outfit-art/'))
    for folder, prefix in sources:
        if not folder.is_dir():
            continue
        found = {}
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (OUTFIT_ART_ORDER.get(p.suffix.lower(), 9), p.name.lower()))
        except OSError:
            continue
        for f in entries:
            if not f.is_file() or not _OUTFIT_ART_NAME.fullmatch(f.name):
                continue
            ext = f.suffix.lower()
            if ext not in OUTFIT_ART_EXTS:
                continue
            try:
                st = f.stat()
            except OSError:
                continue
            if st.st_size <= 0 or st.st_size > OUTFIT_ART_MAX:
                continue
            stem = f.stem.lower()
            if stem not in found:
                found[stem] = f'{prefix}{quote(f.name)}?m={int(st.st_mtime)}'
        items.update(found)
    return {'items': items}


def outfit_art_file(name):
    """Serve one validated image file from <DATA>/outfit-art/, or None if missing or invalid."""
    clean = unquote(name or '')
    if not _OUTFIT_ART_NAME.fullmatch(clean):
        return None
    ext = Path(clean).suffix.lower()
    ctype = OUTFIT_ART_EXTS.get(ext)
    if not ctype:
        return None
    folder = (DATA / 'outfit-art').resolve()
    if not folder.is_dir():
        return None
    target = (folder / clean).resolve()
    if folder not in target.parents or not target.is_file():
        return None
    try:
        st = target.stat()
        if st.st_size <= 0 or st.st_size > OUTFIT_ART_MAX:
            return None
        data = target.read_bytes()
    except OSError:
        return None
    if OUTFIT_ART_EXTS.get(_sniff_image_ext(data) or '') != ctype:     # a file dropped in by hand that isn't the image its name says
        return None
    return data, ctype


def slot_storyblock(slot):
    """What the story missions this save hasn't finished still give or sell (storyblock.py), for the Guns tab's bulk
    picks; None when the save can't show it."""
    def build():
        import storyblock
        try:
            return storyblock.read(slot_bytes(slot))
        except Exception:                       # a save this can't read leaves the rest of the Ammo tab working
            return None
    return cached(('storyBlock', slot['file']), build)


def slot_detail(slot):
    guns, err = slot_guns(slot)
    cons, cerr = slot_consumables(slot)
    mammo, merr = slot_missing_ammo(slot)
    errors = {k: v for k, v in (('guns', err), ('consumables', cerr), ('missingAmmo', merr)) if v}
    return {'file': slot['file'], 'storyBlock': slot_storyblock(slot), 'featured': slot_featured(slot), 'ammo': slot.get('ammo') or [], 'weapons': slot_weapons(slot),
            'guns': guns, 'consumables': cons, 'missingAmmo': mammo, 'errors': errors, 'applied': slot.get('applied'), 'modified': slot['modified']}


def slot_stats(slot):
    def build():
        t = savedit.stats_table(savedit.section(slot_bytes(slot), money.SEC_STAT))
        vk = varying_keys()
        for G in t['groups']:
            G['varies'] = [r for r in range(len(G['value'])) if (G['key'], G['base'][r], G['qual'][r], G['owner'][r]) in vk]
        return json.dumps(t, ensure_ascii=False).encode('utf-8')
    return cached(('stats', slot['file']), build)


def _completion_label(x):
    """A readable line for a Completion feature's log entry that has no label of its own."""
    if x.get('gym'):
        return 'Gym membership added'
    if x.get('title') or x.get('category') and x.get('n'):
        return 'Challenge completed: ' + str(x.get('category', '')).capitalize()
    if 'added' in x and x.get('group'):
        return 'Compendium: %s added' % x['group']
    if x.get('step') == 'compendium_vehicles':                 # the Completion tab's vehicles, or garage cars it lacked
        return 'Vehicle compendium'
    if 'score' in str(x.get('step', '')):
        return 'Challenge progress kept in step'
    return str(x.get('category') or x.get('feature') or 'Change')


def summarize(plog):
    out = []
    overall = None
    for x in plog:
        w = x.get('what')
        if w == 'money':
            out.append({'kind': x.get('kind'), 'from': x.get('from'), 'to': x.get('to')})
        elif w == 'ammo':
            out.append({'kind': 'ammo', 'label': '%s (%s)' % (x.get('label') or x['type'] + ' ammo', 'Lucia' if x['inv'] == 0 else 'Jason'),
                        'from': x['from'], 'to': x['to']})
        elif w in ('world', 'raw', 'completion', 'guns', 'items', 'consumables', 'missing_ammo', 'outfits', 'equip', 'garage', 'storyhair', 'tattoos', 'barber', 'charlooks', 'mmchar'):
            label = str(x.get('label') or _completion_label(x))
            if w == 'completion' and x.get('step') == 'stat' and label in ('100% completion (overall figure)', '100% completion'):
                # The feature modules and the final checklist refresh use different labels for the same figure.
                if overall is None:
                    overall = {'kind': 'stat', 'label': label, 'from': x['from'], 'to': x['to']}
                    out.append(overall)
                else:
                    overall['to'] = x['to']
                continue
            same = next((c for c in out if c.get('kind') == 'stat' and c['label'] == label), None)
            if same and w == 'completion':
                same['count'] = same.get('count', 1) + 1
            else:
                to = x.get('to', ('%s added' % x['added']) if 'added' in x else 'done')
                out.append({'kind': 'stat', 'label': label, 'from': x.get('from', ''), 'to': to})
                if w == 'charlooks':                   # the page's look lines and its warning (1.59.0, jasonlook)
                    out[-1].update({k: x[k] for k in ('feature', 'character', 'look', 'parts', 'tested', 'players',
                                                      'cacheSkipped', 'styleRow') if x.get(k) is not None})
                elif w == 'items' and x.get('step') == 'gun_full':   # what a full gun left out, for the Save edits
                    out[-1].update({k: x[k] for k in ('step', 'character', 'leftOut', 'kitsFull', 'partsLeft')   # card's
                                    if x.get(k) is not None})                                                    # warning (1.60.0, #364)
                elif w == 'garage' and x.get('step') == 'trunk' and x.get('skipped') in ('qty_over', 'no_trunk', 'trunk16'):   # a car's
                    out[-1].update({k: x[k] for k in ('step', 'skipped', 'vehicle', 'over', 'qtyMax')   # trunk left as it is,
                                    if x.get(k) is not None})   # for the Save edits card (garagerefuse; trunkmark: no_trunk)
        elif w == 'stat':
            label = x.get('label') or 'Stat'
            same = next((c for c in out if c.get('kind') == 'stat' and c['label'] == label), None)
            if same:                                   # bulk edits (such as every stunt) collapse into one line
                same['count'] = same.get('count', 1) + 1
            else:
                out.append({'kind': 'stat', 'label': label, 'from': x['from'], 'to': x['to']})
    return out


RESTORE_HOURS = float(os.environ.get('SAVEGARAGE_RESTORE_HOURS', 6))
# 1.60.0 (nostory-160): a download whose saves were made ready to send (job_send_prep, job_upload) carries SEND_MARK.
# From then on the Send back step may have said to delete the PS5's save, so after a restart that download comes back
# for up to SEND_RESTORE_DAYS, not only RESTORE_HOURS: players deleted the save, Save Garage was closed or restarted
# more than six hours after the download, and the step showed no download, so the PS5 had no save and nothing to send.
SEND_MARK = 'send-ready'
SEND_RESTORE_DAYS = 7


def restorable(made, snapshot):
    """Whether the automatic restore after a restart may pick up a download (snapshot), or a recovery made from it: made,
    when it was downloaded or recovered (Unix time), at most RESTORE_HOURS ago and not later than now (a clock that went
    back), or SEND_RESTORE_DAYS for one whose saves were made ready to send (SEND_MARK); not sent back since; not an
    earlier download used again (reused-from.txt, pull request #33)."""
    hours = SEND_RESTORE_DAYS * 24 if (snapshot / SEND_MARK).exists() else RESTORE_HOURS
    return (0 <= time.time() - made <= hours * 3600 and not (snapshot / 'uploaded').exists()
            and not (snapshot / 'reused-from.txt').exists())


def mark_send_ready(sess):
    """SEND_MARK on the download sess is (or was recovered from): its saves are ready to send, so the Send back step may
    say to delete the PS5's save now. Never a reason for the job to fail."""
    try:
        (source_snapshot(sess) / SEND_MARK).touch()
    except OSError as exc:
        log('Could not mark the download as ready to send: %r' % exc)


def has_story_saves(path):
    """Whether a download kept on this computer has a story save in its original (orig/): one a download that found no
    story save on the PS5 (it was deleted there, or never saved) doesn't have."""
    try:
        return any(SLOT_RE.fullmatch(p.name) for p in (path / 'orig').iterdir())
    except OSError:
        return False


def edited_copy(path):
    """Whether a download (or a recovered copy of one) holds edits saved on this computer: what is listed under mod/
    (patch_finish, job_repack) or a file put into one of its saves (before-recovery/)."""
    try:
        mod = path / 'mod'
        if mod.is_dir() and (any(mod.glob('*' + SAVED_EDITS[0])) or any(mod.glob('*' + ENCRYPT_PENDING))):
            return True
        before = path / 'before-recovery'
        return before.is_dir() and any(before.iterdir())
    except OSError:
        return False


def kept_send(wait=True):
    """1.60.0 (nostory-160): state.keptSend, for a player who deleted the GTA VI save on the PS5 and has nothing to send
    open (no download, one with no story save, or one with no edits saved): the download of this PS5 on this computer to
    send back instead. {'id': what POST /api/open-history and /api/local-open-folder take, 'date': the download's date,
    'edited': edits saved in it, 'sent': sent back before}, or None. The newest download (or its newest recovered copy)
    with edits saved and not sent back, when no later download was sent back; else the newest download with a story
    save, whose saves go back as they were downloaded. Never the download open now. Kept for a few seconds: the page
    asks for the state every second or two. statespeed-161: read outside LOCK (never call it holding LOCK) and kept as
    scan_cached keeps it; wait=False (a poll): what was found last while a thread looks again."""
    with LOCK:
        if not STATE.get('console') or STATE.get('localEdit'):
            return None
        active = STATE.get('session')
        host = STATE['console'].get('hostId')
        root = console_dir() / 'sessions'
    history = snapshot_history(cached=True, wait=wait)
    open_snap = source_snapshot(Path(active)).name if active else None
    value = scan_cached('keptSend', (host, str(root), open_snap), tuple(sorted(history)),
                        lambda: _kept_send_of(history, open_snap), wait=wait)
    return dict(value) if value else None


def _kept_send_of(history, open_snap):
    edited = fallback = None
    for name, path in sorted(history.items(), reverse=True):
        if name == open_snap or not has_story_saves(path):
            continue
        sent = (path / 'uploaded').exists()
        if fallback is None:
            fallback = {'id': name, 'date': name, 'edited': False, 'sent': sent}
        if sent:
            break                               # sent back: what an older download holds is older than what the PS5 had
        copies = recovery_copies(path)
        if copies:
            edited = {'id': recovery_key(copies[0]), 'date': name, 'edited': True, 'sent': False}
            break
        if edited_copy(path):
            edited = {'id': name, 'date': name, 'edited': True, 'sent': False}
            break
    return edited or fallback


# What a save's edits were and what they changed (its "changes", which the Send step lists) are kept next to it in the
# session's mod/ folder when they are saved, so both are there again after a restart; restoring the save removes them.
SAVED_EDITS = ('.edits.json', '.changes.json')
SAVED_EDIT_DATE = '.edited-at.txt'


def saved_edits(sess, name):
    """(applied, changes) kept for the save name in sess/mod: None and [] for one that isn't there or can't be read."""
    def kept(suffix, kind):
        try:
            v = json.loads((sess / 'mod' / (name + suffix)).read_text('utf-8'))
        except (OSError, ValueError):
            return None
        return v if isinstance(v, kind) else None
    return kept(SAVED_EDITS[0], dict), kept(SAVED_EDITS[1], list) or []


def saved_edit_date(sess, name):
    """The timestamp of a successfully imported edit, independent of a later encryption attempt's workspace."""
    try:
        return savetimes.checked((sess / 'mod' / (name + SAVED_EDIT_DATE)).read_text('ascii').strip())
    except (OSError, UnicodeError):
        return None


def title_copy(lib, title):
    """Which GTA VI copy a download's saves are from (issue #159), for the page: {'title': its title ID, 'region': the
    store region gtatitles reads from the catalogue, or None when it isn't known, 'several': True when the PS5 has GTA VI
    saves under more than one title ID}. None when the catalogue can't be read."""
    try:
        with closing(sqlite3.connect((Path(lib) / 'Transfer-Metadata' / 'metadata.db').resolve().as_uri() + '?mode=ro', uri=True)) as db:
            info = gtatitles.read(db)
            found = {t for _, _, t in gtatitles.save_entries(db, info['titles'])}
    except (sqlite3.Error, OSError, ValueError):
        return None
    return {'title': title, 'region': gtatitles.region_of(info['content'].get(title)), 'several': len(found | {title}) > 1}


def _session_download_entry(sess):
    """The downloaded GTA VI entry of `sess`: (entry_id, owner, title, user_name), or None. Uses download-entry.txt
    written for the chosen PS5 account; without that file, only matches when there is unambiguously one GTA entry
    with downloaded files."""
    lib = sess / 'lib'
    meta = lib / 'Transfer-Metadata' / 'metadata.db'
    if not meta.is_file():
        return None
    try:
        db = sqlite3.connect(meta.as_uri() + '?mode=ro', uri=True)
        try:
            rows = db.execute('SELECT id, path FROM dir_entry_info_tbl ORDER BY id').fetchall()
            names = {'%08x' % u: n or l or o for u, n, l, o in db.execute('SELECT user_id, user_name, login_id, online_id FROM user_info_tbl')}
            titles = gtatitles.read(db)['titles']
        finally:
            db.close()
    except sqlite3.Error:
        return None
    candidates = []
    for entry_id, path in rows:
        parts = path.strip('/').split('/')
        if len(parts) > 2 and parts[-1] in titles and (lib / 'Saves' / parts[2] / parts[-1]).is_dir():
            candidates.append((entry_id, parts[2], parts[-1]))
    selected = sess / 'download-entry.txt'
    if selected.is_file():
        try:
            picked = selected.read_text('utf-8').strip()
        except OSError:
            return None
        candidates = [c for c in candidates if str(c[0]) == picked]
    elif len(candidates) != 1:
        return None                             # multiple accounts without download-entry.txt: never guess
    if not candidates:
        return None
    entry_id, owner, title = candidates[0]
    return entry_id, owner, title, names.get(owner.lower(), 'user')


def _pending_decrypt():
    """Latest restorable download for the selected PS5 that still has story saves to decrypt (e.g. after a GarlicSaves
    outage), using the account the download was made for. Runs on demand outside LOCK, never in public_state(). The
    download that is open already (the active session) is never offered here: its still-encrypted saves are decrypted
    on demand as the player opens them (1.56.0). A download that is not open but only partly decrypted is still offered,
    so the Decrypt action finishes the saves that are still encrypted rather than reporting it already decrypted
    (GitHub #213): the test is whether every expected story save has a decrypted copy, not whether any one does."""
    with LOCK:
        console = dict(STATE['console']) if STATE.get('console') else None
        active = STATE.get('session')
        local_edit = bool(STATE.get('localEdit'))
    if not console or local_edit:
        return None
    sess_root = DATA / 'consoles' / console['hostId'] / 'sessions'
    if not sess_root.is_dir():
        return None
    active_snap = source_snapshot(Path(active)) if active else None
    sessions = sorted(p for p in sess_root.glob('*') if p.is_dir() and re.fullmatch(r'[0-9]{8}-[0-9]{6}', p.name))
    for sess in reversed(sessions):
        try:
            made = time.mktime(time.strptime(sess.name, '%Y%m%d-%H%M%S'))
        except ValueError:
            continue
        if time.time() - made > RESTORE_HOURS * 3600:
            break
        if time.time() < made:
            continue
        if not (sess / 'orig').is_dir():
            continue                            # aborted attempt before transfer finished
        if (sess / 'uploaded').exists() or (sess / 'reused-from.txt').exists():
            return None                         # a newer download was already sent back or reused
        if active_snap and active_snap == sess:
            return None
        p = _decrypt_left(sess)
        if p is None:
            continue
        if not p['waiting']:
            return None                         # every expected story save has a decrypted copy: nothing left to decrypt
        return p
    return None


def _has_copy(sess, f):
    """A good decrypted copy of the story save image f is on disk (an empty slot's good copy counts)."""
    return (sess / 'dec' / f.name).is_dir() and not damaged(f.name, sess / 'dec' / f.name)


def _decrypt_left(sess):
    """What a kept download sess holds to decrypt: {'session', 'date', 'entryId', 'owner', 'userName', 'title', 'imgs',
    'slotImgs', 'decryptedCount', 'waiting': the story save images with no good decrypted copy}, or None when its
    account can't be told (_session_download_entry) or it has no story save. A partial decrypt (GarlicSaves stopped part
    way through, GitHub #213) lists the saves still encrypted, so the Decrypt action finishes them instead of the whole
    download counting as done once the first few decrypted. The decrypted copies are reused at no cost and the
    originals are never touched."""
    found = _session_download_entry(sess)
    if not found:
        return None
    entry_id, owner, title, uname = found
    save_dir = sess / 'lib' / 'Saves' / owner / title
    imgs = transfer_files(save_dir) if save_dir.is_dir() else []
    slot_imgs = [f for f in imgs if SLOT_RE.fullmatch(f.name)]
    if not slot_imgs:
        return None
    waiting = [f for f in slot_imgs if not _has_copy(sess, f)]
    return {'session': sess, 'date': sess.name, 'entryId': entry_id, 'owner': owner, 'userName': uname,
            'title': title, 'imgs': imgs, 'slotImgs': slot_imgs, 'decryptedCount': len(slot_imgs) - len(waiting),
            'waiting': waiting}


def pending_decrypt_public():
    """What GET /api/pending-decrypt returns for the Download page: no local paths, hex IDs or section names."""
    p = _pending_decrypt()
    if not p:
        return None
    return {'date': p['date'], 'user': p['userName'], 'slotCount': len(p['slotImgs']), 'decryptedCount': p['decryptedCount']}


def page_order(names):
    """Story slot files in the order the page lists them (ui/app.js sortedSlots): the Autosave first, then the manual
    saves from the highest number down. The first is the save the page opens after a download."""
    return sorted(sorted(names, reverse=True), key=lambda n: n != savedit.AUTOSAVE_FILE)


def waiting_slot(name):
    """A story slot of the download that isn't decrypted yet (1.56.0): what the page lists for it (the slot's label
    comes from its file, the time from the PS5's header, filled in by the caller) until it is decrypted on demand.
    decrypt: 'waiting', then 'queued' and 'running' (request_decrypt), or 'failed' with decryptError."""
    return {'file': name, 'inner': inner_name(name), 'subtitle': '', 'revision': '', 'dir': None, 'account': None,
            'items': [], 'ledger': None, 'ammo': [], 'size': None,
            'sizeLimit': savedit.AUTOSAVE_MAX if name == savedit.AUTOSAVE_FILE else None, 'savedAt': None,
            'modified': False, 'changes': [], 'applied': None, 'draftKey': None, 'decrypt': 'waiting'}


def reuse_slot(sess, f, cache):
    """A story slot read from a copy decrypted before, at no cost: this download's own (dec/), or the slot cache's for the
    same image (slotreuse). None when there is none, and it needs a decrypt. Unreadable 'empty' for this download's copy
    of a slot the game hasn't saved anything in."""
    dest = sess / 'dec' / f.name
    if dest.is_dir() and not damaged(f.name, dest) and empty_copy(f.name, dest):
        raise Unreadable(f.name, 'empty')       # decrypted before: still no save in it, not asked for again
    if dest.is_dir() and not damaged(f.name, dest):
        try:
            return read_slot(f.name, dest)
        except Exception as exc:
            log('Reading the already-decrypted slot failed; retrying the downloaded image: %r' % exc)
    try:
        if slotreuse.cached_dec(cache, f, dest) and not damaged(f.name, dest):
            return read_slot(f.name, dest)
    except Exception as exc:
        log('Reading the cached slot failed; retrying the downloaded image: %r' % exc)
    return None


def decrypt_now(sess, f, cache, progress=True, report=None):
    """Decrypt one story slot of a download (load_slot) and keep the copy in the slot cache. Unreadable as load_slot.
    report: load_slot's, for a decrypt in the background."""
    dest = sess / 'dec' / f.name
    mark = extract_marker(dest)                 # 1.57.0 (GitHub #279): the folder isn't whole until this is gone
    dest.parent.mkdir(parents=True, exist_ok=True)
    mark.touch()
    try:
        if dest.exists():
            shutil.rmtree(dest)
        slot = load_slot(sess, f.name, f, progress=progress, report=report)
    except Unreadable:
        mark.unlink(missing_ok=True)            # whole (an empty slot's copy, one the reader can't lay out) or gone
        raise
    except BaseException:
        if not dest.exists():
            mark.unlink(missing_ok=True)
        raise                                   # a folder left behind may be half written: damaged() says so
    mark.unlink(missing_ok=True)
    try:
        slotreuse.remember_pair(cache, f, Path(slot['dir']), slot['account'])
    except (OSError, ValueError):
        log('Could not cache the decrypted slot.')
    return slot


def prefetch_choice(slots):
    """The waiting slot to decrypt in the background right after a download, the one the player is likely to open next:
    the save the page opens first when it isn't decrypted yet, else the newest of the others (by the PS5's time; the
    first in the page's order when that can't tell) while only one save is decrypted. None when there is nothing more
    to do: so a download costs at most two decrypt jobs, and one whose saves were seen before none."""
    waiting = [s for s in slots if s.get('decrypt') == 'waiting']
    if not waiting:
        return None
    order = page_order([s['file'] for s in slots])
    first = next(s for s in slots if s['file'] == order[0])
    if first.get('decrypt') == 'waiting':
        return first['file']
    if sum(1 for s in slots if not s.get('decrypt')) > 1:
        return None                             # two are open already (seen before): nothing more until one is opened
    ranked = sorted(waiting, key=lambda s: order.index(s['file']))
    return max(ranked, key=lambda s: s.get('savedAt') or '')['file']


def _left_out(f_name, u):
    if u.why == 'empty':
        log('%s: left out, the game hasn\'t saved anything in it yet' % f_name)
    else:
        log('%s: left out, it can\'t be read (%s)' % (f_name, u))


def _decrypt_first(sess, imgs, owner, title, cdir, want=None):
    """The decrypt of a download's story saves that _decrypt_download does (stage 'decrypting'): each save with a copy
    decrypted before (this download's dec/, or the slot cache's under cdir, the PS5's folder) is read at no cost; when
    none can be, the save the page opens first (page_order), else the next one that can be read, is decrypted now.
    want (retrydec-161, a download decrypted from Open a save on this computer): that save is decrypted now when it
    has no copy yet, whatever the others have. (order, ready: {name: slot}, skipped, reused). Fail when nothing could be
    read (want: when that save couldn't), with the code a download ends with."""
    reused = 0
    stage('decrypting')
    by_name = {f.name: f for f in imgs if SLOT_RE.fullmatch(f.name)}
    order = page_order(by_name)
    ready, skipped = {}, []
    backup_bad = False                          # Save Garage's backup service sent back a damaged copy of one too
    cache_of = {n: slotreuse.scope(cdir, owner, title, n) for n in order}
    for n in order:                             # what can be read without a decrypt job
        try:
            got = reuse_slot(sess, by_name[n], cache_of[n])
        except Unreadable as u:
            _left_out(n, u)
            skipped.append(skipped_slot(sess, n, u.why))
            continue
        if got is not None:
            ready[n] = got
            reused += 1
    left_out = {x['file'] for x in skipped}
    if want is not None and want not in ready and want not in left_out:
        tries = [want]                          # the save asked for, and that one only
    else:
        tries = [] if ready or want is not None else order    # the save the page opens first, or the next that can be read
    for n in tries:
        if n in left_out:
            continue
        try:
            ready[n] = decrypt_now(sess, by_name[n], cache_of[n])
            break
        except Unreadable as u:                 # left as it is: the PS5 gets its own copy back unchanged
            _left_out(n, u)
            skipped.append(skipped_slot(sess, n, u.why))
            left_out.add(n)
            backup_bad = backup_bad or u.backup
    if not ready or (want is not None and want not in ready):
        failed = [s for s in skipped if want is None or s['file'] == want]
        if failed:
            whys = {s['why'] for s in failed}
            bad = 'decrypt_bad_backup' if backup_bad else 'decrypt_bad'     # the backup service sent a damaged copy too
            raise Fail(bad if 'damaged' in whys else 'decrypt_failed' if 'decrypt' in whys
                       else 'save_layout_changed' if 'layout' in whys else 'story_slots_empty',
                       ', '.join(s['file'] for s in failed))
        raise Fail('no_story_slot')
    return order, ready, skipped, reused


def _decrypt_download(sess, lib, entry_id, owner, uname, title, imgs, reuse_source=None, local_group=False):
    """Get a downloaded session ready to edit, publish it in STATE and end at stage 'ready'. 1.56.0: decrypt on demand.
    Before, every story slot was decrypted here, one GarlicSaves job each: up to 16 for a full set (15 manual saves and
    the Autosave), 8 to 20 MiB uploaded for each, while most players edit one save. Now:
      * a slot with a copy decrypted before (this download's dec/, or the slot cache's for the same image) is read at
        no cost, as before;
      * when none can be read that way, the save the page opens first (page_order: the Autosave, else the highest manual
        save) is decrypted now, and the next one in that order when it can't be read, until one can;
      * every other slot is listed as waiting (waiting_slot), with the time the PS5's header gives, and is decrypted when
        the player opens it (request_decrypt); one of them, the save the player is likely to open next
        (prefetch_choice), is decrypted in the background right away.
    So a download costs one or two decrypt jobs instead of one for every slot, and none for saves seen before. A slot
    that can't be read is left out (state.skipped) as before; the download fails only when no slot can be read.
    Refusals, a GarlicSaves that is down and no connection still end the job (they would fail every slot the same
    way), and the download can then be decrypted again without the PS5 (job_retry_decrypt)."""
    order, ready, skipped, reused = _decrypt_first(sess, imgs, owner, title, console_dir())
    left_out = {x['file'] for x in skipped}
    slots = list(ready.values()) + [waiting_slot(n) for n in order if n not in ready and n not in left_out]
    slots.sort(key=lambda s: s['file'])
    try:                                        # a time param.sfo couldn't give: the PS5's header of the file
        savetimes.fill_from_headers(slots + skipped, lib, entry_id)
    except Exception as exc:                    # never a reason to fail the download
        log('Could not read when the saves were written: %r' % exc)
    waiting = len(slots) - len(ready)
    if waiting:
        log('%d of %d saves decrypted; the others are decrypted when you open them' % (len(ready), len(slots)))
    slots, skipped, removed = split_removed(sess, slots, skipped)
    with LOCK:
        STATE['reuseSummary'] = {'decrypted': reused, 'total': len(slots) + len(skipped),
                                 'sourceDate': reuse_source, 'localGroup': bool(local_group)}
        STATE.update(selectionId=secrets.token_hex(12), session=str(sess), user={'id': owner, 'name': uname}, entryId=entry_id, title=title, slots=slots, skipped=skipped,
                     users=ps5_users(lib), readyToUpload=bool(removed), fileCount=len(imgs), titleCopy=title_copy(lib, title),
                     removedSaves=removed)
    remember_recovery(None)
    stage('ready')
    nxt = prefetch_choice(slots)
    if nxt:
        request_decrypt(nxt, prefetch=True)
