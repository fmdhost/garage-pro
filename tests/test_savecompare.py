# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Compare two saves (engine/savecompare.py) and GET /api/compare (engine/app_compare.py). Synthetic saves only."""
import json
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import money
import savedit
import savecompare as C
from test_platforms import money_jsav

SEC = 0x11223344


def jsav_with(payload, extra=None):
    secs = [(SEC, synth.code_section(SEC, payload))]
    if extra is not None:
        secs.append((0x55667788, synth.code_section(0x55667788, extra)))
    return synth.container(secs)


def cash_edit(jsav, to):
    it = next(i for i in money.scan(jsav)['items'] if i['kind'] == 'cash')
    return {'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'], 'newValue': to}


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = money_jsav(cash=500, bank=15000)
        cls.edited, _ = savedit.apply(cls.save, {'money': [cash_edit(cls.save, 12345)]})

    def test_a_save_against_itself_is_the_same(self):
        r = C.compare(self.save, self.save)
        self.assertTrue(r['same'])
        self.assertEqual((r['changes'], r['total'], r['money']), ([], 0, []))
        self.assertTrue(all(s['status'] == 'same' for s in r['sections']))

    def test_money_row_that_changed(self):
        r = C.compare(self.save, self.edited)
        self.assertFalse(r['same'])
        cash = [m for m in r['money'] if m['kind'] == 'cash']
        self.assertEqual(len(cash), 1)
        self.assertEqual((cash[0]['a'], cash[0]['b'], cash[0]['difference']), (500, 12345, 11845))
        self.assertIn(cash[0]['character'], ('Lucia', 'Jason'))
        self.assertTrue(cash[0]['label'].startswith('Cash, '))
        self.assertFalse([m for m in r['money'] if m['kind'] == 'bank'])        # the bank didn't change

    def test_the_edit_shows_as_a_changed_value(self):
        r = C.compare(self.save, self.edited)
        self.assertGreater(r['total'], 0)
        self.assertTrue(any(c['change'] == 'value' and c['a'] == 500 and c['b'] == 12345 for c in r['changes']))
        changed = [s for s in r['sections'] if s['status'] == 'changed']
        self.assertTrue(changed and all(s['changes'] > 0 for s in changed))

    def test_direction_matters(self):
        r = C.compare(self.edited, self.save)
        cash = next(m for m in r['money'] if m['kind'] == 'cash')
        self.assertEqual(cash['difference'], 500 - 12345)


class Walk(unittest.TestCase):
    def test_keys_on_one_side_and_lists_of_another_length(self):
        a = jsav_with({'x': 1, 'gone': True, 'list': [1, 2, 3], 'deep': {'v': 'a'}})
        b = jsav_with({'x': 2, 'new': None, 'list': [1, 9], 'deep': {'v': 'a'}})
        r = C.compare(a, b)
        kinds = {(tuple(c['path'][2:]), c['change']) for c in r['changes']}
        self.assertIn((('x',), 'value'), kinds)
        self.assertIn((('gone',), 'onlyA'), kinds)
        self.assertIn((('new',), 'onlyB'), kinds)
        self.assertIn((('list',), 'length'), kinds)
        self.assertIn((('list', 1), 'value'), kinds)
        self.assertNotIn((('deep', 'v'), 'value'), kinds)
        length = next(c for c in r['changes'] if c['change'] == 'length')
        self.assertEqual((length['a'], length['b']), ({'kind': 'list', 'size': 3}, {'kind': 'list', 'size': 2}))

    def test_type_change_counts(self):
        r = C.compare(jsav_with({'v': 1}), jsav_with({'v': 1.0}))
        self.assertEqual(r['total'], 1)
        r = C.compare(jsav_with({'v': True}), jsav_with({'v': 1}))
        self.assertEqual(r['total'], 1)

    def test_section_on_one_side(self):
        r = C.compare(jsav_with({'v': 1}), jsav_with({'v': 1}, extra={'w': 2}))
        status = {s['hash']: s['status'] for s in r['sections']}
        self.assertEqual(status, {'%08x' % SEC: 'same', '55667788': 'onlyB'})
        self.assertFalse(r['same'])
        r = C.compare(jsav_with({'v': 1}, extra={'w': 2}), jsav_with({'v': 1}))
        self.assertEqual({s['hash']: s['status'] for s in r['sections']}['55667788'], 'onlyA')

    def test_known_names_label_the_path(self):
        r = C.compare(jsav_with({'v': 1}), jsav_with({'v': 2}))
        c = r['changes'][0]
        self.assertEqual(c['path'][0], '$0x7a47cb05')
        self.assertNotEqual(c['labels'][0], c['path'][0])          # the code-block key has a known name

    def test_limits(self):
        a = jsav_with({'l': list(range(C.SECTION_LIMIT + 50))})
        b = jsav_with({'l': [x + 1 for x in range(C.SECTION_LIMIT + 50)]})
        r = C.compare(a, b)
        self.assertEqual(r['total'], C.SECTION_LIMIT + 50)
        self.assertEqual(len(r['changes']), C.SECTION_LIMIT)
        self.assertTrue(r['truncated'])

    def test_not_a_save(self):
        with self.assertRaises(money.SaveError):
            C.compare(b'not a save at all, not even close', jsav_with({}))

    def test_result_is_json(self):
        json.dumps(C.compare(jsav_with({'v': [1, {'a': 2}]}), jsav_with({'v': [1, {'a': 3}]})))


class Endpoint(unittest.TestCase):
    """compare_view as GET /api/compare answers it (H only passes the query and sends what it returns)."""

    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app
        cls.a, cls.b = jsav_with({'v': 1}), jsav_with({'v': 2})

    def view(self, query, slots):
        app = self.app
        by_name = {s['file']: s for s in slots}
        with patch.dict(app.STATE, {'session': 'test'}), \
                patch.object(app, 'slot_by_file', lambda n: by_name.get(n)), \
                patch.object(app, 'slot_bytes', lambda s: s['data']):
            return app.compare_view(query)

    def test_two_saves(self):
        slots = [{'file': 'memory1.dat', 'title': 'One', 'data': self.a},
                 {'file': 'memory2.dat', 'title': 'Two', 'data': self.b}]
        status, body = self.view({'a': ['memory1.dat'], 'b': ['memory2.dat']}, slots)
        self.assertEqual(status, 200)
        self.assertEqual((body['a']['title'], body['b']['title'], body['total']), ('One', 'Two', 1))

    def test_same_file(self):
        self.assertEqual(self.view({'a': ['x'], 'b': ['x']}, [])[0], 400)

    def test_missing_save(self):
        status, body = self.view({'a': ['memory1.dat'], 'b': ['nope']},
                                 [{'file': 'memory1.dat', 'title': 'One', 'data': self.a}])
        self.assertEqual((status, body['error'], body['missing']), (404, 'no_slot', ['nope']))

    def test_unreadable_save(self):
        slots = [{'file': 'a', 'title': 'A', 'data': b'garbage, not a JSAV'}, {'file': 'b', 'title': 'B', 'data': self.b}]
        self.assertEqual(self.view({'a': ['a'], 'b': ['b']}, slots)[0], 422)

    def test_route_is_wired(self):
        src = (self.app.ROOT / 'engine' / 'app.py').read_text('utf-8')
        self.assertIn("if path == '/api/compare':", src)


if __name__ == '__main__':
    unittest.main()
