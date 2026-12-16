# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save health check (Garage Pro): is this save in the shape the game writes, before you edit it or send it back?

check(b) reads one decrypted save (JSAV bytes) and returns a list of checks, each
{"id", "status": "ok" | "warn" | "fail" | "info", "detail", ...}, plus the worst status. Read only; nothing is changed.

  structure   the JSAV header and index as the game writes them: version 3, each index entry pointing at a JSON block
              of its own hash, the body valid JSON with as many blocks as the index says (xboxsave.check_jsav).
  sections    each section parses as JSON on its own (money._load): the edit engine refuses a save where one doesn't.
  padding     the zero bytes after the JSON: the game writes 2 to 17 (money.jsav_padding). More is what the GarlicSaves
              website adds (info: Garage Pro trims them); fewer is a save cut short (warn).
  size        an Autosave must fit its 2 MiB slot (savedit.AUTOSAVE_MAX for the JSON): info with the room left, warn
              past it.
  inventory   each character's inventory against the four rules the game keeps (invrepair.read): ok, repairable
              (warn: "Fix the inventory" in Wardrobe and gear repairs it), damaged (fail) or unreadable (info).
  money       no account, wallet or stash below zero (money.scan).

The checks are independent: one that can't run says so (info) and the rest still run.
"""
import json

import invrepair
import money
import savedit
import xboxsave

ORDER = {'ok': 0, 'info': 1, 'warn': 2, 'fail': 3}


def _structure(b):
    try:
        code, script = xboxsave.check_jsav(b)
    except xboxsave.XboxSaveError as e:
        return {'status': 'fail', 'detail': e.detail if hasattr(e, 'detail') else str(e)}
    except Exception as e:                          # a check of its own failing is not the save's fault
        return {'status': 'info', 'detail': 'could not run: %s' % str(e)[:120]}
    return {'status': 'ok', 'detail': '%d code blocks, %d script blocks' % (code, script)}


def _sections(b):
    try:
        ents, secs, _, _, _ = money._load(b)
    except money.SaveError as e:
        return {'status': 'fail', 'detail': str(e)[:160]}
    bad = []
    for e, s in zip(ents, secs):
        try:
            json.loads(s)
        except ValueError:
            bad.append('%08x' % e[0])
    if bad:
        return {'status': 'fail', 'detail': '%d of %d sections do not parse' % (len(bad), len(secs)), 'sections': bad}
    return {'status': 'ok', 'detail': '%d sections, each valid JSON' % len(secs), 'count': len(secs)}


def _padding(b):
    zeros = len(b) - len(b.rstrip(b'\0'))
    expected = len(money.jsav_padding(len(b) - zeros))
    if zeros == expected:
        return {'status': 'ok', 'detail': '%d zero bytes after the JSON, as the game writes' % zeros, 'zeros': zeros}
    if zeros > expected:
        return {'status': 'info', 'detail': '%d zero bytes after the JSON, %d more than the game writes (the GarlicSaves '
                'website adds them; Garage Pro trims them back)' % (zeros, zeros - expected), 'zeros': zeros,
                'expected': expected}
    return {'status': 'warn', 'detail': '%d zero bytes after the JSON where the game writes %d: the file may have been '
            'cut short' % (zeros, expected), 'zeros': zeros, 'expected': expected}


def _size(b):
    body = len(b.rstrip(b'\0'))
    room = savedit.AUTOSAVE_MAX - body
    if room < 0:
        return {'status': 'warn', 'detail': 'the JSON is %d bytes, %d over what an Autosave slot holds (%d): fine for a '
                'manual save, too big for the Autosave' % (body, -room, savedit.AUTOSAVE_MAX), 'bytes': body}
    return {'status': 'ok', 'detail': '%d bytes; %d bytes of room left in an Autosave slot' % (body, room),
            'bytes': body, 'room': room}


def _inventory(b):
    try:
        r = invrepair.read(b)
    except Exception as e:
        return {'status': 'info', 'detail': 'could not read the inventories: %s' % str(e)[:120]}
    worst, parts = 'ok', []
    for c in r.get('characters', []):
        state = c.get('state')
        status = {'ok': 'ok', 'repairable': 'warn', 'damaged': 'fail'}.get(state, 'info')
        if ORDER[status] > ORDER[worst]:
            worst = status
        probs = ', '.join('%s %d' % (k, v) for k, v in sorted((c.get('problems') or {}).items()))
        parts.append({'character': c.get('name'), 'state': state, 'problems': c.get('problems') or {},
                      'text': '%s: %s%s' % (c.get('name'), state, (' (%s)' % probs) if probs else '')})
    return {'status': worst, 'detail': '; '.join(p['text'] for p in parts) or 'no inventories found',
            'characters': parts}


def _money(b):
    try:
        rows = money.scan(b)
    except Exception as e:
        return {'status': 'info', 'detail': 'could not read the money rows: %s' % str(e)[:120]}
    items = rows.get('items', []) if isinstance(rows, dict) else rows or []
    vals = [x for x in items if isinstance(x, dict) and isinstance(x.get('value'), int)]
    neg = [x for x in vals if x['value'] < 0]
    if neg:
        return {'status': 'fail', 'detail': '%d money rows below zero' % len(neg),
                'rows': [{'kind': x.get('kind'), 'inv': x.get('inv'), 'value': x['value']} for x in neg]}
    return {'status': 'ok', 'detail': '%d money rows, none below zero' % len(vals), 'count': len(vals)}


CHECKS = (('structure', _structure), ('sections', _sections), ('padding', _padding), ('size', _size),
          ('inventory', _inventory), ('money', _money))


def check(b):
    out = []
    for cid, fn in CHECKS:
        try:
            r = fn(b)
        except Exception as e:                      # never let one check take the report down
            r = {'status': 'info', 'detail': 'could not run: %s' % str(e)[:120]}
        out.append(dict(r, id=cid))
    worst = max((c['status'] for c in out), key=ORDER.get)
    return {'status': worst, 'ok': worst in ('ok', 'info'), 'checks': out,
            'counts': {s: sum(1 for c in out if c['status'] == s) for s in ORDER}}
