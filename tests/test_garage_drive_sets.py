"""DRIVE SETS (engine/garagedrive.py, engine/garage.py): a parked car put on another road car's handling set, with other driven
wheels, and back on its own. The table and what it offers, the four bytes the edit changes (and the CRC-32, nothing else),
that the car stays the same car to every other edit, the refusals, and the order with the police spec.
Synthetic saves only: whether the game takes such a car hasn't been tested."""
import pathlib
import struct
import sys
import unittest
import zlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import copyedits
import featurelib as fl
import garage as g
import garagedata as gd
import garagedrive as gdr
import savedit
import test_garage_plates as gp
from test_garage_upgrades import _make_garage_save

J, hx = g.J, fl.hexid
SUGOI, RALLY, GROWLER, ELEGY = J('sugoi'), 0x5b653ef6, J('growler'), J('elegy')
K1, K2, K3 = 0x11112222, 0x33334444, 0x55556666


def cars(*models, **kw):
    return _make_garage_save([dict({'model': m, 'spot': i, 'key': k}, **kw) for i, (m, k) in enumerate(zip(models, (K1, K2, K3)))])


def records(b):
    return {r[g.K_REC_ID]: bytes(r[g.K_REC_BYTES]['$data']) for r in fl.payload(fl.Save(b).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]}


def car(b, key=K1):
    return next(v for v in g.read(b)['vehicles'] if v['key'] == hx(key))


def drive(word, key=K1, **kw):
    return dict({'experimental': True, 'drives': [{'key': hx(key), 'set': hx(word) if word else None}]}, **kw)


class Table(unittest.TestCase):
    def test_a_models_own_set_has_the_models_hash(self):
        for h, x in gdr.SETS.items():
            self.assertEqual(len(x), 2 + len(gdr.FIELDS))
            self.assertIn(J(x[0]), g.MODELS)
            self.assertIn(gdr.CLASS[x[0]], gdr.BODY)
            self.assertTrue(0 <= x[2] <= 1000)
            if x[1] is None:
                self.assertEqual(h, J(x[0]))
            else:                                       # a version of a model: a handling the game has no model for
                self.assertNotIn(h, g.MODELS)
        self.assertEqual({x[0] for x in gdr.SETS.values() if x[1]}, {'sugoi', 'willard', 'schutzen'})
        self.assertEqual(len(gdr.SPEC_MODEL), len(gdr.OWN))

    def test_the_game_written_records_name_a_handling_of_their_own(self):
        # garagedata's records are the game's: each names its model's own set there, but for the GTA+ Elegy's
        donors = list(gd.DONORS.values()) + [e['donor'] for e in gd.EDITION_CARS.values() if e.get('donor')]
        self.assertGreater(len(donors), 50)
        for d in donors:
            raw = bytes.fromhex(d['hex'])
            spec, word = struct.unpack_from('<II', raw, 16)
            self.assertEqual((gdr.model_of(spec, word), g._record_model(raw)), (word, word))

    def test_what_is_offered(self):
        three = 0
        for mh, own in gdr.OWN.items():
            offers = gdr.choices(mh)
            shares = [gdr.SETS[w][2] for w in offers]
            self.assertEqual(shares, sorted(set(shares)))
            bands = [next(b for b in gdr.BANDS if b[0] <= s <= b[1]) for s in shares + [own['share']]]
            self.assertEqual(len(set(bands)), len(bands), own['base'])                     # one per step, none at its own
            for w in offers:
                self.assertTrue(gdr.fits(mh, w))
                self.assertLessEqual(gdr.distance(own, gdr.info(w)), gdr.LIMIT)
                self.assertEqual(gdr.BODY[gdr.CLASS[own['base']]], gdr.BODY[gdr.CLASS[gdr.SETS[w][0]]])
                self.assertEqual(own['base'] in gdr.ELECTRIC, gdr.SETS[w][0] in gdr.ELECTRIC)
            shares.append(own['share'])
            three += 0 in shares and 1000 in shares and any(0 < s < 1000 for s in shares)
        self.assertGreaterEqual(three, 120)             # rear, all and front on most of the 157

    def test_the_sugoi(self):
        self.assertEqual([(gdr.SETS[w][2], w) for w in gdr.choices(SUGOI)][0], (0, GROWLER))
        self.assertEqual(gdr.choices(SUGOI)[-1], RALLY)             # its own rally version, half and half
        self.assertEqual([gdr.say(w) for w in (GROWLER, SUGOI, RALLY, J('drafter'))],
                         ['rear-wheel drive', 'front-wheel drive', 'all-wheel drive, 50% front', 'all-wheel drive, 22.5% front'])


class TheEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = cars('sugoi', 'dominator', 'raiden')
        cls.on, cls.log = g.apply(cls.base, drive(RALLY))

    def test_only_the_word_and_the_crc_change(self):
        a, b = records(self.base), records(self.on)
        self.assertEqual({k for k in a if a[k] != b[k]}, {K1})
        self.assertEqual((len(a[K1]), a[K1][:20], a[K1][24:]), (len(b[K1]), b[K1][:20], b[K1][24:]))
        self.assertEqual(struct.unpack_from('<II', a[K1], 16), (J('sugoi_base_spec'), SUGOI))
        self.assertEqual(struct.unpack_from('<II', b[K1], 16), (J('sugoi_base_spec'), RALLY))
        x, y = fl.Save(self.base), fl.Save(self.on)
        self.assertEqual([e[0] for e in x.ents], [e[0] for e in y.ents])
        self.assertEqual(x.text(g.SEC_INV), y.text(g.SEC_INV))
        rec = next(r for r in fl.payload(y.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS] if r[g.K_REC_ID] == K1)
        self.assertEqual(rec[g.K_REC_CRC] & 0xffffffff, zlib.crc32(b[K1]) & 0xffffffff)
        self.assertEqual([(x['step'], x['from'], x['to'], x['set']) for x in self.log],
                         [('drive', 'front-wheel drive', 'all-wheel drive, 50% front', hx(RALLY))])
        self.assertTrue(self.log[0]['experimental'])
        self.assertFalse(self.log[0]['tested'])

    def test_back_to_its_own_is_the_same_save_again(self):
        off, log = g.apply(self.on, {'drives': [{'key': hx(K1), 'set': None}]})             # no experimental needed
        self.assertEqual(off, self.base)
        self.assertEqual((log[0]['from'], log[0]['to']), ('all-wheel drive, 50% front', 'front-wheel drive'))
        self.assertEqual(g.apply(self.on, drive(SUGOI))[0], self.base)                      # its own set by name
        self.assertEqual(g.apply(self.on, drive(RALLY)), (self.on, []))                     # applied again: nothing
        self.assertEqual(g.apply(self.base, drive(None)), (self.base, []))
        self.assertEqual(g.apply(self.on, drive(GROWLER))[0], g.apply(self.base, drive(GROWLER))[0])

    def test_a_signed_crc_stays_signed(self):
        b = cars('sugoi', signed_crc=True)
        out, _ = g.apply(b, drive(RALLY))
        rec = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS][0]
        self.assertEqual(rec[g.K_REC_CRC], g._s32(zlib.crc32(records(out)[K1])))

    def test_read(self):
        r = g.read(self.on)
        v = {x['key']: x for x in r['vehicles']}
        self.assertEqual([(v[hx(k)]['driveSet'], v[hx(k)]['driveEdit'], v[hx(k)]['driveWhy']) for k in (K1, K2, K3)],
                         [(hx(RALLY), True, None), (hx(J('dominator')), True, None), (hx(J('raiden')), False, 'no_drive_sets')])
        d = r['drives']
        self.assertEqual((d['experimental'], d['tested'], set(d['offers'])), (True, False, {hx(SUGOI), hx(J('dominator'))}))
        self.assertEqual(d['offers'][hx(SUGOI)], [hx(w) for w in gdr.choices(SUGOI)])
        self.assertEqual({w for ws in d['offers'].values() for w in ws} - set(d['sets']), set())
        self.assertEqual(d['sets'][hx(RALLY)], {'label': 'Sugoi, rally version', 'model': hx(SUGOI), 'share': 500,
                                                'mass': 1000, 'torque': 268, 'top': 233, 'brakes': 626})
        self.assertEqual(d['sets'][hx(GROWLER)]['label'], g.model_label(GROWLER))
        self.assertIn(hx(SUGOI), d['sets'])                                                  # its own, to compare with

    def test_it_stays_the_same_car_to_everything_else(self):
        a, b = car(self.base), car(self.on)
        self.assertEqual({k for k in a if a[k] != b[k]}, {'driveSet', 'specWhy'} if J('sugoi') in g.POLICE_SPEC else {'driveSet'})
        self.assertEqual((b['model'], b['label'], b['modded'], b['slotModel']), (hx(SUGOI), 'Sugoi', False, None))
        both = {'experimental': True, 'plates': [{'key': hx(K1), 'from': b['plate'], 'to': 'SG1 026'}],
                'upgrades': [{'key': hx(K1), 'add': ['turbo']}]}
        out, _ = g.apply(self.on, both)
        self.assertEqual((car(out)['plate'], car(out)['upgrades']['installed'], car(out)['driveSet']), ('SG1  026', ['turbo'], hx(RALLY)))
        # the same in one save, and the other way round
        self.assertEqual(records(g.apply(self.base, dict(both, **drive(RALLY)))[0]), records(out))
        self.assertEqual(records(g.apply(g.apply(self.base, both)[0], drive(RALLY))[0]), records(out))

    def test_it_can_be_taken_out(self):
        gone, _ = g.apply(self.on, {'remove': [hx(K1)]})
        self.assertEqual(gone, g.apply(self.base, {'remove': [hx(K1)]})[0])
        out, log = g.apply(self.base, drive(RALLY, remove=[hx(K1)]))                         # both in one save
        self.assertEqual(out, gone)
        self.assertEqual([x['skipped'] for x in log if x.get('step') == 'drive'], ['removed'])

    def test_the_save_path(self):
        out, _ = savedit.apply(self.base, {'garage': drive(RALLY)})
        self.assertEqual(records(out), records(self.on))
        self.assertEqual(copyedits.count({'garage': drive(RALLY)}), 1)


class Refusals(unittest.TestCase):
    def refused(self, b, edit):
        with self.assertRaises(fl.FeatureError) as cm:
            g.apply(b, edit)
        return str(cm.exception)

    def test_the_request(self):
        b = cars('sugoi')
        self.assertEqual(self.refused(b, {'drives': [{'key': hx(K1), 'set': hx(RALLY)}]}), 'experimental_only')
        for bad in ({}, 'x', [1], [{'key': hx(K1)}], [{'key': hx(K1), 'set': hx(RALLY), 'share': 50}], [{'key': 0, 'set': None}],
                    [{'key': hx(K1), 'set': 0}], [{'key': hx(K1), 'set': 'fast'}], [{'key': hx(K1), 'set': None}] * 2):
            self.assertEqual(self.refused(b, {'experimental': True, 'drives': bad}), 'bad_request', bad)
        self.assertEqual(self.refused(b, drive(RALLY, key=0x77777777)), 'stale_item')

    def test_only_the_sets_offered(self):
        b = cars('sugoi', 'raiden')
        for w in (0x12345678, J('kamacho'), J('neon'), J('futo'), J('lazer'), 0x31f35263):   # unknown, a truck's, an electric car's,
            self.assertNotIn(w, gdr.choices(SUGOI))                                          # not the closest, no car, the Grip 32's
            self.assertEqual(self.refused(b, drive(w)), 'bad_drive_set')
        self.assertEqual(self.refused(b, drive(J('neon'), key=K2)), 'no_drive_sets')

    def test_cars_it_leaves_alone(self):
        self.assertEqual(self.refused(cars('chavosxs', 'rhino'), drive(RALLY, key=K2)), 'no_drive_sets')     # a tank
        self.assertEqual(self.refused(cars('alvinov1'), drive(RALLY)), 'no_drive_sets')                         # a motorbike
        two = _make_garage_save([{'model': 'sugoi', 'spot': 0, 'key': K1}, {'model': 'sugoi', 'spot': 1, 'key': K1}])
        self.assertEqual(self.refused(two, drive(RALLY)), 'record_shared')
        # a record on another car's spec (not one the game writes) is read only
        raw = bytearray(gp.record(spec='sugoi'))
        struct.pack_into('<I', raw, 16, J('sultan_base_spec'))
        self.assertEqual(g._record_model(bytes(raw)), J('sultan'))                           # the spec says which car it is

    def test_the_gta_plus_elegy(self):
        # its record names 88093e1b, a handling that isn't in the table: still the edition copy, and left as it is
        self.assertNotIn(0x88093e1b, gdr.SETS)
        self.assertEqual(gdr.model_of(J('elegy_base_spec'), 0x88093e1b), 0x88093e1b)
        self.assertFalse(gdr.fits(ELEGY, 0x88093e1b))

    def test_a_called_aircraft_is_still_one(self):
        self.assertEqual(gdr.model_of(J('lazer_base_spec'), J('lazer')), J('lazer'))


class WithThePoliceSpec(unittest.TestCase):
    def setUp(self):
        self.model = J('bison1800')
        self.set = gdr.choices(self.model)[0]
        self.base = cars('bison1800')

    def test_one_or_the_other(self):
        on, _ = g.apply(self.base, drive(self.set))
        self.assertEqual((car(on)['specEdit'], car(on)['specWhy']), (False, 'drive_set'))
        police, _ = g.apply(self.base, {'specs': [{'key': hx(K1), 'police': True}]})
        self.assertEqual((car(police)['driveEdit'], car(police)['driveWhy'], car(police)['driveSet']), (False, 'police_spec', None))
        for b, edit in ((on, {'specs': [{'key': hx(K1), 'police': True}]}), (police, drive(self.set)),
                        (self.base, drive(self.set, specs=[{'key': hx(K1), 'police': True}]))):
            with self.assertRaises(fl.FeatureError) as cm:
                g.apply(b, edit)
            self.assertEqual(str(cm.exception), 'drive_police_spec')

    def test_from_one_to_the_other_in_one_save(self):
        on, _ = g.apply(self.base, drive(self.set))
        police, _ = g.apply(self.base, {'specs': [{'key': hx(K1), 'police': True}]})
        self.assertEqual(g.apply(police, drive(self.set, specs=[{'key': hx(K1), 'police': False}]))[0], on)
        self.assertEqual(g.apply(on, drive(None, specs=[{'key': hx(K1), 'police': True}]))[0], police)


class WhatIsLeftAlone(unittest.TestCase):
    """1.69.0, from the pull request's review."""

    def change(self, b, f):
        s = fl.Save(b)
        whole = fl.payload(s.text(g.SEC_VEH), g.SEC_VEH)
        rec = whole[g.K_RECORDS][0]
        raw = f(bytearray(x & 0xff for x in rec[g.K_REC_BYTES]['$data']))
        crc = zlib.crc32(bytes(raw)) & g.M32
        rec[g.K_REC_BYTES]['$data'], rec[g.K_REC_CRC] = list(raw), g._s32(crc) if rec[g.K_REC_CRC] < 0 else crc
        v = g._view(s.text(g.SEC_INV))
        return next(iter(g._car_drives(v, whole[g.K_RECORDS]).values()))

    def test_a_record_in_an_unknown_layout(self):
        b = cars('sugoi')
        self.assertIsNone(self.change(b, lambda r: r)['why'])
        for f in (lambda r: r[:8] + b'\x0b' + r[9:], lambda r: r[:24], lambda r: r[:4] + r[4:] + b'\0', lambda r: b'\0' + r[1:]):
            self.assertEqual(self.change(b, f)['why'], 'layout')

    def test_a_set_never_offered_still_has_the_way_back(self):
        far = next(w for w in gdr.SETS if w != SUGOI and not gdr.fits(SUGOI, w))
        st = self.change(cars('sugoi'), lambda r: r[:20] + struct.pack('<I', far) + r[24:])
        self.assertEqual((st['why'], st['set'], st['model']), (None, far, SUGOI))


if __name__ == '__main__':
    unittest.main()
