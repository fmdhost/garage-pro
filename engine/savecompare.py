# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Compare two saves: what differs between them, read only (Garage Pro).

compare(a, b) takes two decrypted saves (JSAV bytes, as money._load reads them) and returns:

  * money: each account or wallet (the rows the Money tab shows: bank, BuckMe pending, Family Savings, bed stash, each
    character's cash) whose amount differs, with both amounts and the difference. Rows are matched by character,
    kind and the item type, not by their place in the inventory.
  * sections: every section of either save, by its hash and known name, marked 'same', 'changed', 'onlyA' or 'onlyB',
    with each side's size in bytes.
  * changes: the values that differ in the changed sections, walked as JSON: a key or element on one side only, a
    list of another length, or a value that differs. Each has its section, its path (raw keys and, where the key's
    hash has a known name, the name), and both values: a number, text, true/false or null as it is; an object or a
    list as {"kind", "size"}. At most CHANGE_LIMIT in all and SECTION_LIMIT per section; `total` counts every one.

Nothing is written, and the saves don't need to be the same slot: comparing the Autosave with a manual save, or a save
before and after an edit, is the point. A save that isn't a JSAV raises money.SaveError (as money._load does).
"""
import json

import money
import savebrowse
import savekeys

CHANGE_LIMIT = 1000
SECTION_LIMIT = 200
CHARACTERS = {0: 'Lucia', 1: 'Jason'}          # inventory 0 and 1 (as savedit.item_note and the Money tab name them)
KINDS = {'bank': 'Bank account', 'pending': 'BuckMe pending', 'savings': 'Family Savings', 'stash': 'Bed stash',
         'cash': 'Cash'}


def _money_rows(b):
    """{(inventory, kind, type): value} for the money rows money.scan finds; rows money.scan can't read are skipped."""
    try:
        rows = money.scan(b)
    except Exception:
        return None
    items = rows.get('items', rows) if isinstance(rows, dict) else rows
    out = {}
    for x in items or []:
        if isinstance(x, dict) and x.get('kind') in KINDS and isinstance(x.get('value'), int):
            key = (x.get('inv'), x['kind'], x.get('type'))
            out[key] = out.get(key, 0) + x['value']
    return out


def _money_label(inv, kind):
    who = CHARACTERS.get(inv, 'Character %s' % inv)
    return '%s, %s' % (KINDS[kind], who) if kind == 'cash' else '%s (%s)' % (KINDS[kind], who)


def money_changes(a, b):
    ma, mb = _money_rows(a), _money_rows(b)
    if ma is None or mb is None:
        return None
    out = []
    for key in sorted(set(ma) | set(mb), key=lambda k: (str(k[0]), k[1], str(k[2]))):
        va, vb = ma.get(key), mb.get(key)
        if va != vb:
            out.append({'label': _money_label(key[0], key[1]), 'character': CHARACTERS.get(key[0]), 'kind': key[1],
                        'a': va, 'b': vb, 'difference': (vb or 0) - (va or 0)})
    return out


def _shown(v):
    if isinstance(v, dict):
        return {'kind': 'object', 'size': len(v)}
    if isinstance(v, list):
        return {'kind': 'list', 'size': len(v)}
    return v


class _Walk:
    def __init__(self, section):
        self.section, self.found, self.kept = section, 0, []

    def add(self, path, kind, a, b):
        self.found += 1
        if len(self.kept) < SECTION_LIMIT:
            self.kept.append({'section': self.section, 'path': list(path),
                              'labels': [savebrowse.label(p) if isinstance(p, str) else p for p in path],
                              'change': kind, 'a': _shown(a), 'b': _shown(b)})

    def walk(self, a, b, path=()):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in list(a) + [k for k in b if k not in a]:
                if k not in b:
                    self.add(path + (k,), 'onlyA', a[k], None)
                elif k not in a:
                    self.add(path + (k,), 'onlyB', None, b[k])
                else:
                    self.walk(a[k], b[k], path + (k,))
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                self.add(path, 'length', a, b)
            for i in range(min(len(a), len(b))):
                self.walk(a[i], b[i], path + (i,))
        elif type(a) is not type(b) or a != b:
            self.add(path, 'value', a, b)


def compare(a, b):
    ea, sa, _, _, _ = money._load(a)
    eb, sb, _, _, _ = money._load(b)
    by_a = {e[0]: sa[i] for i, e in enumerate(ea)}
    by_b = {e[0]: sb[i] for i, e in enumerate(eb)}
    order = [e[0] for e in ea] + [e[0] for e in eb if e[0] not in by_a]
    sections, changes, total = [], [], 0
    for h in order:
        ta, tb = by_a.get(h), by_b.get(h)
        status = 'onlyB' if ta is None else 'onlyA' if tb is None else 'same' if ta == tb else 'changed'
        row = {'hash': '%08x' % h, 'name': savekeys.SECTION_NAMES.get(h), 'status': status,
               'bytesA': len(ta) if ta is not None else None, 'bytesB': len(tb) if tb is not None else None}
        if status == 'changed':
            w = _Walk('%08x' % h)
            w.walk(json.loads(ta), json.loads(tb))
            row['changes'] = w.found
            total += w.found
            changes.extend(w.kept[:max(0, CHANGE_LIMIT - len(changes))])
        sections.append(row)
    return {'same': all(s['status'] == 'same' for s in sections),
            'money': money_changes(a, b),
            'sections': sections,
            'changes': changes,
            'total': total,
            'truncated': total > len(changes)}
