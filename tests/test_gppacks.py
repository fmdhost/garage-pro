# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Packs and kits (engine/gppacks.py) and their routes (engine/app_compare.py). Synthetic saves only: the guns save
of test_guns_copy_recipes and the money save of test_platforms."""
import json
import tempfile
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import copyedits
import gppacks as P
import guns
import money
import savedit
import test_guns_copy_recipes as G
from test_platforms import money_jsav


class Packs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guns = G.make_save()
        cls.cash = money_jsav(cash=500, bank=15000)

    def test_arsenal_gives_the_offered_guns(self):
        p = P.preview(P.pack_edits('arsenal', self.guns), self.guns)
        self.assertGreater(p['count'], 0)
        b, _ = savedit.apply(self.guns, p['edits'])
        for c in guns.read(b)['characters']:
            self.assertEqual(c['offered'], [], c['key'])           # every offered gun is owned now
            self.assertEqual(c['experimental'] and 1, 1)            # experimental ones are not in the arsenal pack
        again = P.preview(P.pack_edits('arsenal', b), b)['edits']
        self.assertNotIn('guns', again)                             # no gun left to add (the new ammo types can be filled)
        self.assertNotIn('missingAmmo', again)

    def test_experimental_is_its_own_pack(self):
        p = P.preview(P.pack_edits('experimental', self.guns), self.guns)
        self.assertIn('experimental', p['edits']['guns'])
        self.assertTrue([x for x in P.PACKS if x['id'] == 'experimental'][0]['experimental'])
        for x in P.PACKS:
            if x['id'] != 'experimental':
                self.assertFalse(x['experimental'], x['id'])

    def test_supplies(self):
        p = P.preview(P.pack_edits('supplies', self.guns), self.guns)
        self.assertIn('consumables', p['edits'])

    def test_wallet(self):
        p = P.preview(P.pack_edits('wallet', self.cash), self.cash)
        b, _ = savedit.apply(self.cash, p['edits'])
        cash = [i for i in money.scan(b)['items'] if i['kind'] == 'cash'][0]
        self.assertEqual(cash['value'], cash['max'])

    def test_garage_problem_is_said(self):
        with self.assertRaises(P.PackError) as e:
            P.pack_edits('editions', self.cash)
        self.assertTrue(e.exception.code.startswith('garage_'))

    def test_unknown_pack(self):
        with self.assertRaises(P.PackError):
            P.pack_edits('nope', self.cash)


class Kits(unittest.TestCase):
    def test_capture_and_apply_elsewhere(self):
        src = G.make_save()
        armed, _ = savedit.apply(src, P.preview(P.pack_edits('arsenal', src), src)['edits'])
        kit = P.capture(armed, ['guns'])
        self.assertTrue(kit['guns']['lucia']['offered'])
        fresh = G.make_save()
        p = P.preview(P.kit_edits(kit, fresh), fresh)
        b, _ = savedit.apply(fresh, p['edits'])
        self.assertEqual({c['key']: sorted(x['id'] for x in c['owned']) for c in guns.read(b)['characters']},
                         {c['key']: sorted(x['id'] for x in c['owned']) for c in guns.read(armed)['characters']})
        self.assertEqual(P.preview(P.kit_edits(kit, armed), armed)['count'], 0)

    def test_money_kit_keeps_within_the_save(self):
        rich, _ = savedit.apply(money_jsav(cash=500, bank=15000), P.preview(P.pack_edits('wallet', money_jsav(cash=500, bank=15000)), money_jsav(cash=500, bank=15000))['edits'])
        kit = P.capture(rich, ['money'])
        poor = money_jsav(cash=1, bank=15000)
        p = P.preview(P.kit_edits(kit, poor), poor)
        b, _ = savedit.apply(poor, p['edits'])
        self.assertEqual([i['value'] for i in money.scan(b)['items'] if i['kind'] == 'cash'], [20000])

    def test_store(self):
        k = P.Kits(tempfile.mkdtemp())
        self.assertEqual(k.list(), [])
        saved = k.save('  My kit\x07  ', {'money': [{'inv': 0, 'kind': 'cash', 'value': 5}]}, source='One')
        self.assertEqual(saved['name'], 'My kit')
        self.assertEqual([x['name'] for x in k.list()], ['My kit'])
        self.assertEqual(k.list()[0]['sizes']['money'], 1)
        self.assertEqual(k.get(saved['id'])['parts']['money'][0]['value'], 5)
        with self.assertRaises(P.PackError):
            k.save('', {})
        with self.assertRaises(P.PackError):
            k.get('../../etc/passwd')
        k.delete(saved['id'])
        self.assertEqual(k.list(), [])
        with patch.object(P, 'KIT_LIMIT', 0), self.assertRaises(P.PackError) as e:
            k.save('x', {})
        self.assertEqual(e.exception.code, 'too_many')

    def test_no_parts(self):
        with self.assertRaises(P.PackError):
            P.capture(money_jsav(cash=1, bank=1), ['nothing'])


class EditShapes(unittest.TestCase):
    def test_money_edits_are_what_patch_takes(self):
        b = money_jsav(cash=500, bank=15000)
        for e in P.pack_edits('wallet', b)['money']:
            self.assertEqual(set(e), {'inv', 'idx', 'kind', 'value', 'newValue'})
        savedit.apply(b, P.pack_edits('wallet', b))                 # straight from the pack, without translate


class WithTheSavesEdits(unittest.TestCase):
    """/api/patch replaces a save's whole set of edits: a pack goes together with the ones it has."""

    def test_merge_keeps_earlier_edits(self):
        b = money_jsav(cash=500, bank=15000)
        bank = [i for i in money.scan(b)['items'] if i['kind'] == 'bank'][0]
        applied = {'money': [P._money_edit(bank, 9000)], 'stats': [], 'ammo': []}
        p = P.preview(P.pack_edits('wallet', b), b)
        send, adds = P.with_save(applied, p['edits'], b)
        self.assertEqual(adds, 1)
        out, _ = savedit.apply(b, send)
        got = {i['kind']: i['value'] for i in money.scan(out)['items']}
        self.assertEqual((got['bank'], got['cash']), (9000, 20000))

    def test_merge_lists(self):
        m = P.merge({'guns': {'lucia': ['a'], 'experimental': {'jason': ['x']}}, 'consumables': {'lucia': {'c1': 3}}},
                    {'guns': {'lucia': ['b', 'a'], 'jason': 'all', 'experimental': {'jason': ['y']}},
                     'consumables': {'lucia': {'c2': 'max'}}, 'garage': {'add': [{'model': 'm'}], 'experimental': True}})
        self.assertEqual(m['guns']['lucia'], ['a', 'b'])
        self.assertEqual(m['guns']['jason'], 'all')
        self.assertEqual(m['guns']['experimental']['jason'], ['x', 'y'])
        self.assertEqual(m['consumables']['lucia'], {'c1': 3, 'c2': 'max'})
        self.assertEqual(m['garage'], {'add': [{'model': 'm'}], 'experimental': True})

    def test_nothing_new(self):
        b = money_jsav(cash=500, bank=15000)
        p = P.preview(P.pack_edits('wallet', b), b)
        send, adds = P.with_save(p['edits'], p['edits'], b)
        self.assertEqual(adds, 0)

    def test_refused_combination(self):
        b = money_jsav(cash=500, bank=15000)
        with patch.object(P.savedit, 'apply', side_effect=money.SaveError('nope')), self.assertRaises(P.PackError) as e:
            P.with_save({}, {'money': []}, b)
        self.assertEqual(e.exception.code, 'not_combinable')


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app
        cls.save = money_jsav(cash=500, bank=15000)

    def call(self, fn, arg, slots):
        app = self.app
        by = {s['file']: s for s in slots}
        with patch.dict(app.STATE, {'session': 'test', 'selectionId': 'sel'}), \
                patch.object(app, 'slot_by_file', lambda n: by.get(n)), \
                patch.object(app, 'slot_bytes', lambda s: s['data']), \
                patch.object(app, 'GP_KITS', P.Kits(tempfile.mkdtemp())):
            return fn(arg)

    def test_pack_view(self):
        slots = [{'file': 'memory.dat', 'data': self.save, 'applied': None}]
        status, body = self.call(self.app.gp_pack_view, {}, slots)
        self.assertEqual([p['id'] for p in body['packs']], [p['id'] for p in P.PACKS])
        status, body = self.call(self.app.gp_pack_view, {'file': ['memory.dat'], 'id': ['wallet']}, slots)
        self.assertEqual((status, body['adds'], body['selectionId']), (200, 1, 'sel'))
        self.assertIn('money', body['send'])
        self.assertEqual(self.call(self.app.gp_pack_view, {'file': ['x'], 'id': ['wallet']}, slots)[0], 404)
        self.assertEqual(self.call(self.app.gp_pack_view, {'file': ['memory.dat'], 'id': ['nope']}, slots)[0], 400)

    def test_kits_round_trip(self):
        app = self.app
        slots = [{'file': 'memory.dat', 'title': 'One', 'data': self.save, 'applied': None}]
        by = {s['file']: s for s in slots}
        with patch.dict(app.STATE, {'session': 'test', 'selectionId': 'sel'}), \
                patch.object(app, 'slot_by_file', lambda n: by.get(n)), \
                patch.object(app, 'slot_bytes', lambda s: s['data']), \
                patch.object(app, 'GP_KITS', P.Kits(tempfile.mkdtemp())):
            status, body = app.gp_kit_post({'action': 'save', 'file': 'memory.dat', 'name': 'Rich', 'parts': ['money']})
            self.assertEqual(status, 200)
            kid = body['kit']['id']
            status, body = app.gp_kit_view({})
            self.assertEqual([k['name'] for k in body['kits']], ['Rich'])
            status, body = app.gp_kit_view({'file': ['memory.dat'], 'id': [kid]})
            self.assertEqual((status, body['adds']), (200, 0))
            self.assertEqual(app.gp_kit_post({'action': 'delete', 'id': kid})[1]['kits'], [])
            self.assertEqual(app.gp_kit_post({'action': 'nope'})[0], 400)

    def test_wired(self):
        from appsource import app_source
        src = app_source()
        self.assertIn("if path in ('/api/gp/pack', '/api/gp/kit'):", src)
        self.assertIn("if path == '/api/gp/kits':", src)


if __name__ == '__main__':
    unittest.main()
