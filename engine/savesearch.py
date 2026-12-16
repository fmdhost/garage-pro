# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Search a save (Garage Pro): every place a number, a text or a name appears in one decrypted save. Read only.

search(b, query) walks every section's JSON (money._load splits the save, as the edit engine reads it) and returns
the places that match, each as {"section", "sectionName", "path", "labels", "match": "key" | "value", "value"}:

  a number (12345, -5, 1.5)   values equal to it; a whole number also finds the same value written as text
  a key (0x7a47cb05)          keys whose hash is that one
  any other text              keys whose name (savebrowse.label, or the key itself when it isn't a hash) contains it,
                              and text values that contain it, without regard to case

At most LIMIT places are listed; "total" counts every one. Section names come from savekeys.SECTION_NAMES.
"""
import json
import re

import money
import savebrowse
import savekeys

LIMIT = 500
MIN_TEXT = 2                                   # one letter would match nearly every key
_HASH = re.compile(r'^(?:\$?0[xX])?([0-9a-fA-F]{8})$')


class SearchError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _number(q):
    try:
        return int(q.replace(',', ''), 10)
    except ValueError:
        pass
    try:
        f = float(q.replace(',', ''))
    except ValueError:
        return None
    return f if f == f and f not in (float('inf'), float('-inf')) else None


def _shown(v):
    if isinstance(v, dict):
        return {'kind': 'object', 'size': len(v)}
    if isinstance(v, list):
        return {'kind': 'list', 'size': len(v)}
    return v


class _Search:
    def __init__(self, query):
        q = query.strip()
        if not q:
            raise SearchError('empty')
        self.num = _number(q)
        m = _HASH.match(q) if self.num is None or not q.isdigit() else None
        self.hash = '$0x%s' % m.group(1).lower() if m else None
        self.text = q.lower()
        if self.num is None and self.hash is None and len(self.text) < MIN_TEXT:
            raise SearchError('too_short')
        self.hits, self.total, self._labels = [], 0, {}

    def label(self, k):
        if k not in self._labels:
            self._labels[k] = savebrowse.label(k)
        return self._labels[k]

    def add(self, section, path, match, value):
        self.total += 1
        if len(self.hits) < LIMIT:
            self.hits.append({'section': '%08x' % section, 'sectionName': savekeys.SECTION_NAMES.get(section),
                              'path': list(path),
                              'labels': [self.label(p) if isinstance(p, str) else p for p in path],
                              'match': match, 'value': _shown(value)})

    def key_matches(self, k):
        if self.hash is not None:
            return k.lower() == self.hash
        if self.num is not None:
            return False
        lab = str(self.label(k))
        if lab == k and _HASH.match(k):
            return False                        # an unnamed hash: its hex digits would match any short text
        return self.text in lab.lower()

    def value_matches(self, v):
        if isinstance(v, bool) or v is None:
            return False
        if isinstance(v, (int, float)):
            return self.num is not None and v == self.num
        if isinstance(v, str):
            if self.num is not None and isinstance(self.num, int):
                return v.strip() == str(self.num)
            return self.hash is None and self.text in v.lower()
        return False

    def walk(self, section, node, path=()):
        if isinstance(node, dict):
            for k, v in node.items():
                p = path + (k,)
                if self.key_matches(k):
                    self.add(section, p, 'key', v)
                self.walk(section, v, p)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                self.walk(section, v, path + (i,))
        elif self.value_matches(node):
            self.add(section, path, 'value', node)


def search(b, query):
    s = _Search(query)
    ents, secs, _, _, _ = money._load(b)
    for e, raw in zip(ents, secs):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        s.walk(e[0], data)
    return {'query': query.strip(), 'kind': 'hash' if s.hash else 'number' if s.num is not None else 'text',
            'hits': s.hits, 'total': s.total, 'truncated': s.total > len(s.hits)}
