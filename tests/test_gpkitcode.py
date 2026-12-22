# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A kit shared as a code (engine/gppacks.py to_code, from_code, clean_parts; POST /api/gp/kits export and import).
Nothing in a code is trusted: only the shapes capture() makes come through."""
import base64
import json
import unittest
import zlib

import synth  # noqa: F401  (puts engine/ on the path)
import gppacks as P


def raw_code(obj):
    data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
    return P.CODE_PREFIX + base64.urlsafe_b64encode(zlib.compress(data)).decode().rstrip('=')


KIT = {'name': 'طقم فهد', 'parts': {
    'guns': {'lucia': {'offered': ['w_ar_duke', 'w_pi_klose'], 'experimental': [], 'legendary': ['w_x']}, 'jason': {'offered': [], 'experimental': [], 'legendary': []}},
    'ammo': [{'inv': 0, 'type': 'rifle', 'value': 300}],
    'consumables': {'lucia': {'c_soda': 5}},
    'money': [{'inv': 0, 'kind': 'bank', 'value': 999000000}],
    'garage': {'models': ['tempesta', 'emerus'], 'editions': ['furia']}}}


class KitCode(unittest.TestCase):
    def test_round_trip(self):
        code = P.to_code(KIT)
        self.assertTrue(code.startswith('GPK1.') and len(code) < 2000)
        name, parts = P.from_code('  ' + code[:20] + '\n' + code[20:] + '  ')       # pasted with spaces and a line break
        self.assertEqual((name, parts), (KIT['name'], KIT['parts']))

    def test_only_known_shapes_come_through(self):
        name, parts = P.from_code(raw_code({'n': 'x\x00y' + 'z' * 200, 'p': {
            'guns': {'lucia': {'offered': ['ok_id', '../etc', 7, 'a' * 65]}, 'trevor': {'offered': ['w']}},
            'money': [{'inv': 0, 'kind': 'bank', 'value': -1}, {'inv': 0, 'kind': 'bank', 'value': True},
                      {'inv': 0, 'kind': 'bank', 'value': 10 ** 11}, {'inv': 1, 'kind': 'cash', 'value': 50}],
            'garage': {'models': ['tempesta', {'x': 1}]}, 'evil': {'run': 'rm -rf /'}}}))
        self.assertEqual(name, 'xy' + 'z' * 58)
        self.assertEqual(parts['guns'], {'lucia': {'offered': ['ok_id'], 'experimental': [], 'legendary': []}})
        self.assertEqual(parts['money'], [{'inv': 1, 'kind': 'cash', 'value': 50}])
        self.assertEqual(parts['garage'], {'models': ['tempesta'], 'editions': []})
        self.assertNotIn('evil', parts)

    def test_refused(self):
        for bad in ('', 'hello', 'GPK1.', 'GPK1.@@@@', raw_code(b'not json'), raw_code([1, 2]),
                    raw_code({'n': 'empty', 'p': {}}), raw_code({'p': {'money': [{'inv': 0, 'kind': 'bank', 'value': -5}]}}),
                    'GPK1.' + 'A' * (P.CODE_MAX + 1)):
            with self.assertRaises(P.PackError, msg=bad[:30]) as e:
                P.from_code(bad)
            self.assertEqual(e.exception.code, 'bad_code')

    def test_a_code_that_unpacks_huge_is_refused(self):
        bomb = raw_code(b'{"n":"' + b'a' * (8 << 20) + b'"}')
        self.assertLess(len(bomb), P.CODE_MAX)
        with self.assertRaises(P.PackError):
            P.from_code(bomb)


if __name__ == '__main__':
    unittest.main()


class Gallery(unittest.TestCase):
    """ui/gallery.json, the community kits shipped with the app (and read fresh from GitHub): every code checks out."""

    def test_every_kit(self):
        from pathlib import Path
        doc = json.loads((Path(__file__).resolve().parents[1] / 'ui' / 'gallery.json').read_text('utf-8'))
        self.assertTrue(doc['kits'])
        ids = set()
        for k in doc['kits']:
            for key in ('id', 'en', 'ar', 'den', 'dar', 'code'):
                self.assertTrue(isinstance(k.get(key), str) and k[key], (k.get('id'), key))
            self.assertNotIn(k['id'], ids)
            ids.add(k['id'])
            name, parts = P.from_code(k['code'])
            self.assertTrue(any(P._sizes(parts).values()), k['id'])


class Chaos(unittest.TestCase):
    """The chaos pack: a different random mix each time, only from what the save offers."""

    def test_random_and_safe(self):
        import gpstarter
        try:
            b = gpstarter.read('end-of-the-road')
        except gpstarter.StarterError:
            self.skipTest('no ready-made save here')
        a, c = P.pack_edits('chaos', b), P.pack_edits('chaos', b)
        self.assertNotEqual(json.dumps(a, sort_keys=True), json.dumps(c, sort_keys=True))
        offered = {who: {x['id'] for x in (P._guns(b).get(who) or {}).get('offered') or []} for who in P.WHO}
        for who, ids in a.get('guns', {}).items():
            self.assertTrue(set(ids) <= offered[who])
        cat = {x['model']: x for x in P._garage(b)['catalogue']}
        for add in a.get('garage', {}).get('add', []):
            self.assertNotIn(cat[add['model']]['class'], P.CHAOS_NO_CLASS)
            self.assertFalse(cat[add['model']]['owned'])
