# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Packs and kits (Garage Pro): many edits in one click, made only of edits Save Garage already makes.

A pack is a ready-made choice ("every gun this save can take, with full ammo"); a kit is the player's own, captured from
one save ("the guns, cars, ammo, supplies and money this save has") and applied to others. Neither writes anything
here: each becomes the edits /api/patch takes, for one save, through copyedits.translate (the same matching as Copy
edits, issue #27), which applies them to a copy of that save and leaves out, with the reason, every part it refuses.
So a pack or a kit can only ask for what the Guns, Ammo, Garage and Money tabs could do on that save by hand.

PACKS (id: what it asks for)
  arsenal         every gun offered for Lucia and Jason, the standout weapons that are ready, the ordinary ammo types
                  they don't carry yet, and every ammo row at its full load
  supplies        every consumable at the most, and every ammo row at its full load
  wallet          every account and wallet at the most that save allows
  editions        the edition cars the save can take (not ones marked experimental)
  experimental    Experimental: the experimental and standout (legendary) guns, and the edition cars only added
                  with Experimental on. Not tested on a PS5 by Save Garage: keep a backup.

KITS: {"id", "name", "created", "parts": {...}} in <data>/garagepro-kits/<id>.json, made by capture():
  guns         {"lucia": {"offered": [ids], "experimental": [...], "legendary": [...]}, "jason": {...}}
  ammo         [{"inv", "type", "value"}]          the same ammo type for the same character, at most its full load
  consumables  {"lucia": {id: count}, ...}         an exact count, as the Ammo tab's count choice
  money        [{"inv", "kind", "value"}]          the same account or wallet, at most what that save allows
  garage       {"models": [ids], "editions": [ids]} cars added to the first free spots, never a spot of the source
"""
import base64
import json
import random
import re
import secrets
import time
import zlib
from pathlib import Path

import copyedits
import money
import savedit

PACKS = [
    {'id': 'arsenal', 'group': 'weapons', 'experimental': False},
    {'id': 'supplies', 'group': 'weapons', 'experimental': False},
    {'id': 'wallet', 'group': 'money', 'experimental': False},
    {'id': 'editions', 'group': 'cars', 'experimental': False},
    {'id': 'experimental', 'group': 'experimental', 'experimental': True},
    {'id': 'chaos', 'group': 'fun', 'experimental': False},     # Garage Pro, Dec 2026: a new random mix each preview
]
CHAOS_NO_CLASS = ('Aircraft', 'Military')
PACK_IDS = {p['id'] for p in PACKS}
KIT_PARTS = ('guns', 'ammo', 'consumables', 'money', 'garage')
KIT_LIMIT = 50
NAME_MAX = 60
WHO = ('lucia', 'jason')


class PackError(ValueError):
    def __init__(self, code, detail=''):
        super().__init__(code)
        self.code, self.detail = code, detail


# ---------------------------------------------------------------- reading a save
def _ammo_rows(b):
    return savedit.ammo(savedit.section(b, money.SEC_INV))


def _money_edit(it, new):
    """A Money tab edit for one row (the shape /api/patch takes: no other fields of money.scan's row)."""
    return {'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'], 'newValue': int(new)}


def _full_ammo(b):
    return [{'inv': r['inv'], 'idx': r['idx'], 'value': r['value'], 'newValue': r['max'], 'label': r.get('label')}
            for r in _ammo_rows(b) if isinstance(r.get('max'), int) and r['value'] < r['max']]


def _guns(b):
    import guns
    return {c['key']: c for c in (guns.read(b).get('characters') or [])}


def _garage(b):
    import garage
    r = garage.read(b)
    if r.get('problem'):
        raise PackError('garage_' + str(r['problem']))
    return r


# ---------------------------------------------------------------- packs
def pack_edits(pack, b):
    """The edits a pack asks for on save b, before translate() keeps what that save takes."""
    if pack not in PACK_IDS:
        raise PackError('no_pack')
    e = {}
    if pack == 'arsenal':
        e['guns'] = {'lucia': 'all', 'jason': 'all', 'standout': 'all'}
        e['missingAmmo'] = {'lucia': 'all', 'jason': 'all'}
        e['ammo'] = _full_ammo(b)
    elif pack == 'supplies':
        e['consumables'] = {'lucia': 'all', 'jason': 'all'}
        e['ammo'] = _full_ammo(b)
    elif pack == 'wallet':
        e['money'] = [_money_edit(it, it['max']) for it in money.scan(b)['items']
                      if isinstance(it.get('max'), int) and isinstance(it.get('value'), int) and it['value'] < it['max']]
    elif pack == 'editions':
        r = _garage(b)
        e['garage'] = {'add': [{'model': x['model'], 'edition': True} for x in r['editionCars']
                               if not x['owned'] and not x.get('experimental')]}
    elif pack == 'chaos':
        # a random mix to play with: some guns each, full ammo, a few cars, and money somewhere up to the save's most.
        # Only what the save offers (guns offered, cars it can garage and call; no aircraft, military or crash-prone
        # ones); edits wait unsent like any pack's, so undoing them puts the save back
        rnd = random.SystemRandom()
        g = _guns(b)
        pick = {}
        for who in WHO:
            ids = [x['id'] for x in (g.get(who) or {}).get('offered') or [] if x.get('id')]
            if ids:
                pick[who] = rnd.sample(ids, min(len(ids), rnd.randint(4, 10)))
        if pick:
            e['guns'] = pick
        e['ammo'] = _full_ammo(b)
        try:
            cars = [x['model'] for x in _garage(b)['catalogue'] if not x['owned'] and (x.get('callable') or x.get('slotCar'))
                    and not x.get('crashWarn') and not x.get('special') and not x.get('edition') and x.get('class') not in CHAOS_NO_CLASS]
            if cars:
                e['garage'] = {'add': [{'model': m} for m in rnd.sample(cars, min(len(cars), rnd.randint(3, 6)))]}
        except PackError:
            pass
        e['money'] = [_money_edit(it, rnd.randint(max(it['value'], it['max'] // 5), it['max'])) for it in money.scan(b)['items']
                      if it.get('kind') in ('cash', 'bank') and not it.get('experimental') and isinstance(it.get('max'), int)
                      and isinstance(it.get('value'), int) and it['value'] < it['max']]
    elif pack == 'experimental':
        e['guns'] = {'experimental': {'lucia': 'all', 'jason': 'all'}, 'legendary': {'lucia': 'all', 'jason': 'all'}}
        try:
            r = _garage(b)
            adds = [{'model': x['model'], 'edition': True} for x in r['editionCars'] if not x['owned'] and x.get('experimental')]
            if adds:
                e['garage'] = {'add': adds, 'experimental': True}
        except PackError:
            pass
    return e


# ---------------------------------------------------------------- kits
def capture(b, parts=None):
    """A kit's parts from save b: what its characters carry and own now."""
    parts = [p for p in (parts or KIT_PARTS) if p in KIT_PARTS]
    if not parts:
        raise PackError('no_parts')
    out = {}
    if 'guns' in parts:
        g = _guns(b)
        out['guns'] = {who: {'offered': [x['id'] for x in (g.get(who) or {}).get('owned') or []],
                             'experimental': [x['id'] for x in (g.get(who) or {}).get('experimentalOwned') or []],
                             'legendary': [x['id'] for x in (g.get(who) or {}).get('legendaryOwned') or []]}
                       for who in WHO if g.get(who)}
    if 'ammo' in parts:
        out['ammo'] = [{'inv': r['inv'], 'type': r['type'], 'value': r['value']} for r in _ammo_rows(b)]
    if 'consumables' in parts:
        import consumables
        out['consumables'] = {c['key']: {x['id']: x['value'] for x in c['consumables'] if x.get('value')}
                              for c in consumables.read(b)['characters'] if not c.get('problem')}
    if 'money' in parts:
        out['money'] = [{'inv': it['inv'], 'kind': it['kind'], 'value': it['value']}
                        for it in money.scan(b)['items'] if isinstance(it.get('value'), int)]
    if 'garage' in parts:
        try:
            r = _garage(b)
            out['garage'] = {'models': [c['model'] for c in r['catalogue'] if c['owned'] and not c.get('edition')],
                             'editions': [e['model'] for e in r['editionCars'] if e['owned']]}
        except PackError:
            out['garage'] = {'models': [], 'editions': []}
    return out


def kit_edits(parts, b):
    """The edits a kit's parts ask for on save b, before translate()."""
    e = {}
    g = parts.get('guns')
    if isinstance(g, dict):
        choice = {}
        for who in WHO:
            c = g.get(who) or {}
            if c.get('offered'):
                choice[who] = list(c['offered'])
            for bucket in ('experimental', 'legendary'):
                if c.get(bucket):
                    choice.setdefault(bucket, {})[who] = list(c[bucket])
        if choice:
            e['guns'] = choice
    if isinstance(parts.get('ammo'), list):
        want = {(a.get('inv'), a.get('type')): a.get('value') for a in parts['ammo'] if isinstance(a, dict)}
        e['ammo'] = [{'inv': r['inv'], 'idx': r['idx'], 'value': r['value'], 'newValue': min(int(want[(r['inv'], r['type'])]), r['max']),
                      'label': r.get('label')}
                     for r in _ammo_rows(b) if isinstance(want.get((r['inv'], r['type'])), int)
                     and min(want[(r['inv'], r['type'])], r['max']) != r['value']]
    if isinstance(parts.get('consumables'), dict):
        c = {who: {str(k): int(v) for k, v in (parts['consumables'].get(who) or {}).items() if isinstance(v, int)}
             for who in WHO}
        c = {k: v for k, v in c.items() if v}
        if c:
            e['consumables'] = c
    if isinstance(parts.get('money'), list):
        want = {(m.get('inv'), m.get('kind')): m.get('value') for m in parts['money'] if isinstance(m, dict)}
        e['money'] = [_money_edit(it, min(int(want[(it['inv'], it['kind'])]), it['max'] if isinstance(it.get('max'), int) else want[(it['inv'], it['kind'])]))
                      for it in money.scan(b)['items'] if isinstance(want.get((it['inv'], it['kind'])), int)
                      and isinstance(it.get('value'), int) and want[(it['inv'], it['kind'])] != it['value']]
    ga = parts.get('garage')
    if isinstance(ga, dict):
        adds = [{'model': m} for m in ga.get('models') or []] + [{'model': m, 'edition': True} for m in ga.get('editions') or []]
        if adds:
            e['garage'] = {'add': adds}
    return e


# ---------------------------------------------------------------- what reaches /api/patch
def preview(edits, b, limit=None):
    """{edits, skipped, count}: edits as save b takes them (copyedits.translate on a copy), nothing written."""
    clean = {k: v for k, v in edits.items() if v}
    if not clean:
        return {'edits': {}, 'skipped': [], 'count': 0}
    out, skipped = copyedits.translate(b, b, clean, limit)
    if clean.get('garage', {}).get('experimental') and out.get('garage'):
        out['garage']['experimental'] = True
    out = {k: v for k, v in out.items() if v}
    return {'edits': out, 'skipped': skipped, 'count': copyedits.count(out)}


# ---------------------------------------------------------------- with the save's own edits
# /api/patch applies a save's whole set of edits to its original (job_patch), so a pack or a kit is sent together with
# the edits that save already has (slot['applied']): merge() adds the new ones to them and never drops one of them.
def _key_rows(rows, key):
    out = {}
    for r in rows or []:
        if isinstance(r, dict):
            out[key(r)] = r
    return out


def _union(a, b):
    if a == 'all' or b == 'all':
        return 'all'
    out = list(a or []) if isinstance(a, list) else []
    for x in (b or []) if isinstance(b, list) else []:
        if x not in out:
            out.append(x)
    return out


def _merge_who(a, b):
    """{who: 'all' | [ids] | {id: count}} merged; counts from b win."""
    a, b = dict(a or {}), dict(b or {})
    out = dict(a)
    for who, v in b.items():
        cur = a.get(who)
        if isinstance(v, dict) or isinstance(cur, dict):
            m = dict(cur) if isinstance(cur, dict) else {}
            if isinstance(v, dict):
                m.update(v)
            out[who] = m if isinstance(v, dict) or not v else _union(cur if not isinstance(cur, dict) else [], v)
        else:
            out[who] = _union(cur, v)
    return out


def merge(applied, extra):
    """The save's edits (applied) with a pack's or kit's (extra) added; nothing of applied is dropped."""
    out = json.loads(json.dumps(applied or {}))
    for part in ('money', 'ammo'):
        if extra.get(part):
            rows = _key_rows(out.get(part), lambda r: (r.get('inv'), r.get('idx')))
            rows.update(_key_rows(extra[part], lambda r: (r.get('inv'), r.get('idx'))))
            out[part] = list(rows.values())
    if extra.get('guns'):
        g = dict(out.get('guns') or {})
        for k, v in extra['guns'].items():
            if k in WHO or k == 'standout':
                g[k] = _union(g.get(k), v)
            elif isinstance(v, dict):
                g[k] = _merge_who(g.get(k), v)
            else:
                g[k] = v
        out['guns'] = g
    for part in ('missingAmmo', 'consumables', 'outfits'):
        if extra.get(part):
            out[part] = _merge_who(out.get(part), extra[part])
    if extra.get('items'):
        seen = {json.dumps(e, sort_keys=True) for e in (out.get('items') or {}).get('add') or []}
        add = list((out.get('items') or {}).get('add') or [])
        add += [e for e in extra['items'].get('add') or [] if json.dumps(e, sort_keys=True) not in seen]
        out['items'] = dict(out.get('items') or {}, add=add)
    if extra.get('garage'):
        ga = dict(out.get('garage') or {})
        have = {json.dumps(a, sort_keys=True) for a in ga.get('add') or []}
        ga['add'] = list(ga.get('add') or []) + [a for a in extra['garage'].get('add') or [] if json.dumps(a, sort_keys=True) not in have]
        if extra['garage'].get('properties'):
            pr = dict(ga.get('properties') or {})
            pr['give'] = _union(pr.get('give'), extra['garage']['properties'].get('give'))
            ga['properties'] = pr
        if extra['garage'].get('experimental'):
            ga['experimental'] = True
        out['garage'] = ga
    return out


def with_save(applied, extra, original, limit=None):
    """(the edits to send with /api/patch, how many more changes): the save's edits with extra added, checked by
    applying them to the original (as job_patch will); the Autosave within limit. not_combinable when they don't go
    together."""
    merged = merge(applied, extra)
    try:
        b, _ = savedit.apply(original, merged)
    except (money.SaveError, ValueError) as e:
        raise PackError('not_combinable', str(e)[:200])
    if limit is not None and len(b) > limit:
        raise PackError('autosave_too_big')
    return merged, max(0, copyedits.count(merged) - copyedits.count(applied or {}))


# ---------------------------------------------------------------- the kit store
class Kits:
    def __init__(self, data_dir):
        self.dir = Path(data_dir) / 'garagepro-kits'

    def list(self):
        out = []
        for f in sorted(self.dir.glob('*.json')) if self.dir.is_dir() else []:
            try:
                k = json.loads(f.read_text('utf-8'))
                out.append({'id': k['id'], 'name': k['name'], 'created': k.get('created'), 'from': k.get('from'),
                            'parts': sorted(k.get('parts') or {}), 'sizes': _sizes(k.get('parts') or {})})
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return sorted(out, key=lambda k: k.get('created') or 0, reverse=True)

    def get(self, kid):
        if not re.fullmatch(r'[0-9a-f]{16}', str(kid)):
            raise PackError('no_kit')
        try:
            return json.loads((self.dir / ('%s.json' % kid)).read_text('utf-8'))
        except (OSError, ValueError):
            raise PackError('no_kit')

    def save(self, name, parts, source=None):
        name = re.sub(r'[\x00-\x1f\x7f]', '', str(name or '')).strip()[:NAME_MAX]
        if not name:
            raise PackError('no_name')
        if len(self.list()) >= KIT_LIMIT:
            raise PackError('too_many')
        kid = secrets.token_hex(8)
        self.dir.mkdir(parents=True, exist_ok=True)
        kit = {'id': kid, 'name': name, 'created': int(time.time()), 'from': source, 'parts': parts}
        tmp = self.dir / ('%s.tmp' % kid)
        tmp.write_text(json.dumps(kit), 'utf-8')
        tmp.replace(self.dir / ('%s.json' % kid))
        return kit

    def delete(self, kid):
        self.get(kid)
        (self.dir / ('%s.json' % kid)).unlink()


# ---------------------------------------------------------------- a kit as a code to share (Dec 2026)
# GPK1.<base64url of the zlib of {"n": name, "p": parts}>. Nothing in it is trusted: a code is read only through
# clean_parts, which keeps the shapes capture() makes (known parts, the two characters, ids and numbers in range) and
# drops the rest; a kit's edits still pass translate()'s checks against each save, as any kit's do.
CODE_PREFIX = 'GPK1.'
CODE_MAX = 64 << 10                 # the code as pasted
CODE_UNPACKED_MAX = 512 << 10
_ID = re.compile(r'[A-Za-z0-9_.:-]{1,64}')


def _ids(v, n=600):
    return [x for x in v if isinstance(x, str) and _ID.fullmatch(x)][:n] if isinstance(v, list) else []


def _num(v, hi):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi


def clean_parts(parts):
    """A kit's parts as capture() makes them, from anything; PackError('bad_code') when nothing usable is left."""
    if not isinstance(parts, dict):
        raise PackError('bad_code')
    out = {}
    g = parts.get('guns')
    if isinstance(g, dict):
        out['guns'] = {who: {k: _ids(g[who].get(k)) for k in ('offered', 'experimental', 'legendary')}
                       for who in WHO if isinstance(g.get(who), dict)}
    if isinstance(parts.get('ammo'), list):
        out['ammo'] = [{'inv': a['inv'], 'type': a['type'], 'value': a['value']} for a in parts['ammo'][:300]
                       if isinstance(a, dict) and _num(a.get('inv'), 64) and isinstance(a.get('type'), str)
                       and _ID.fullmatch(a['type']) and _num(a.get('value'), 10 ** 7)]
    c = parts.get('consumables')
    if isinstance(c, dict):
        out['consumables'] = {who: {k: v for k, v in list(c[who].items())[:300] if _ID.fullmatch(str(k)) and _num(v, 10 ** 6)}
                              for who in WHO if isinstance(c.get(who), dict)}
    if isinstance(parts.get('money'), list):
        out['money'] = [{'inv': m['inv'], 'kind': m['kind'], 'value': m['value']} for m in parts['money'][:64]
                        if isinstance(m, dict) and _num(m.get('inv'), 64) and isinstance(m.get('kind'), str)
                        and _ID.fullmatch(m['kind']) and _num(m.get('value'), 10 ** 10)]
    ga = parts.get('garage')
    if isinstance(ga, dict):
        out['garage'] = {'models': _ids(ga.get('models'), 3000), 'editions': _ids(ga.get('editions'), 3000)}
    if not any(_sizes(out).values()):
        raise PackError('bad_code')
    return out


def to_code(kit):
    data = json.dumps({'n': kit.get('name') or '', 'p': kit.get('parts') or {}}, separators=(',', ':')).encode('utf-8')
    return CODE_PREFIX + base64.urlsafe_b64encode(zlib.compress(data, 9)).decode('ascii').rstrip('=')


def from_code(code):
    """(name, parts) from a shared code; PackError('bad_code') for anything else."""
    code = re.sub(r'\s+', '', str(code or ''))
    if not code.startswith(CODE_PREFIX) or len(code) > CODE_MAX:
        raise PackError('bad_code')
    body = code[len(CODE_PREFIX):]
    try:
        raw = base64.urlsafe_b64decode(body + '=' * (-len(body) % 4))
        d = zlib.decompressobj()
        data = d.decompress(raw, CODE_UNPACKED_MAX)
        if d.unconsumed_tail:
            raise PackError('bad_code')
        k = json.loads(data.decode('utf-8'))
    except (ValueError, zlib.error, UnicodeDecodeError, TypeError):
        raise PackError('bad_code')
    if not isinstance(k, dict):
        raise PackError('bad_code')
    name = re.sub(r'[\x00-\x1f\x7f]', '', str(k.get('n') or '')).strip()[:NAME_MAX]
    return name, clean_parts(k.get('p'))


def _sizes(parts):
    g = parts.get('guns') or {}
    return {'guns': sum(len(v) for c in g.values() if isinstance(c, dict) for v in c.values() if isinstance(v, list)),
            'ammo': len(parts.get('ammo') or []),
            'consumables': sum(len(v) for v in (parts.get('consumables') or {}).values() if isinstance(v, dict)),
            'money': len(parts.get('money') or []),
            'cars': len((parts.get('garage') or {}).get('models') or []) + len((parts.get('garage') or {}).get('editions') or [])}
