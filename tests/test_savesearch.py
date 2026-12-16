# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Search a save (engine/savesearch.py) and GET /api/search (search_view in engine/app_compare.py). Synthetic saves."""
import json
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import savesearch as S
from test_platforms import money_jsav


class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = money_jsav(cash=500, bank=15000)

    def test_a_number_finds_its_values(self):
        r = S.search(self.save, '15000')
        self.assertEqual(r['kind'], 'number')
        self.assertGreaterEqual(r['total'], 1)
        self.assertTrue(all(h['value'] == 15000 and h['match'] == 'value' for h in r['hits']))
        self.assertEqual(S.search(self.save, '15,000')['total'], r['total'])

    def test_a_name_finds_keys(self):
        r = S.search(self.save, 'inventories')
        self.assertEqual(r['kind'], 'text')
        self.assertTrue(r['hits'])
        self.assertTrue(all(h['match'] == 'key' and 'inventories' in str(h['labels'][-1]).lower() for h in r['hits']))

    def test_unnamed_hashes_dont_match_text(self):
        self.assertEqual(S.search(self.save, 'ab')['total'], 0)

    def test_a_hash_finds_its_key(self):
        r = S.search(self.save, 'inventories')
        raw = r['hits'][0]['path'][-1]                     # '$0x789bdd41'
        for q in (raw, raw[1:], raw[3:], raw.upper()):
            got = S.search(self.save, q)
            self.assertEqual(got['kind'], 'hash', q)
            self.assertEqual([h['path'] for h in got['hits']], [h['path'] for h in r['hits']], q)

    def test_too_short_and_empty(self):
        for q, code in (('a', 'too_short'), ('  ', 'empty')):
            with self.assertRaises(S.SearchError) as e:
                S.search(self.save, q)
            self.assertEqual(e.exception.code, code)

    def test_limit(self):
        with patch.object(S, 'LIMIT', 1):
            r = S.search(self.save, '0')
        self.assertLessEqual(len(r['hits']), 1)
        self.assertEqual(r['truncated'], r['total'] > 1)

    def test_nothing_found(self):
        r = S.search(self.save, '987654321')
        self.assertEqual((r['total'], r['hits'], r['truncated']), (0, [], False))

    def test_result_is_json(self):
        json.dumps(S.search(self.save, '500'))


class Endpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app
        cls.save = money_jsav(cash=500, bank=15000)

    def view(self, query, slots):
        app = self.app
        by_name = {s['file']: s for s in slots}
        with patch.dict(app.STATE, {'session': 'test'}), \
                patch.object(app, 'slot_by_file', lambda n: by_name.get(n)), \
                patch.object(app, 'slot_bytes', lambda s: s['data']):
            return app.search_view(query)

    def test_found(self):
        status, body = self.view({'file': ['memory1.dat'], 'q': ['500']}, [{'file': 'memory1.dat', 'title': 'One', 'data': self.save}])
        self.assertEqual(status, 200)
        self.assertEqual((body['file'], body['title'], body['kind']), ('memory1.dat', 'One', 'number'))
        self.assertGreaterEqual(body['total'], 1)

    def test_errors(self):
        slots = [{'file': 'memory1.dat', 'data': self.save}]
        self.assertEqual(self.view({'file': ['memory9.dat'], 'q': ['500']}, slots)[0], 404)
        status, body = self.view({'file': ['memory1.dat'], 'q': ['x']}, slots)
        self.assertEqual((status, body['error']), (400, 'too_short'))
        status, body = self.view({'file': ['memory1.dat'], 'q': ['500']}, [{'file': 'memory1.dat', 'data': b'junk'}])
        self.assertEqual(status, 422)

    def test_route_is_wired(self):
        from appsource import app_source
        self.assertIn("'/api/search'", app_source())


if __name__ == '__main__':
    unittest.main()
