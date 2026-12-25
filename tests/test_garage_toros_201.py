# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #201 (hj-0909) and #766 (Pa-robb): adding the Charred Toros. Until 1.68.0 the recipe came from a car somebody had
changed: a plain dark Toros with nitrous, a turbo and another transmission, and a note that the gold and burnt look could not
stay on a car you own. Pa-robb shared his own unchanged Charred Toros, imported it and saw it keep its look, so the recipe is
now his car's (standoutplayers.py), and so is Rosebud's Speedo, which no table had."""

import struct
import unittest

import synth
import featurelib as fl
import garage as g
import standout
from test_garage_upgrades import _make_garage_save
from test_vehicles_all_discovered import veh_save


TOROS = 0xba5334ac
CHARRED = 0x842a9a8f               # toros_cmp_san4san_drug_house_preset1 (Save Garage's "Charred Toros")
TOROS_ITEM = 0x383e3797
TOROS_SPEC = 0x1acae664            # joaat("toros_base_spec")


class CharredToros(unittest.TestCase):
    def setUp(self):
        garage = fl.Save(_make_garage_save([]))
        compendium = fl.Save(veh_save())
        self.base = synth.container([(h, garage.text(h)) for h in (g.SEC_INV, g.SEC_VEH)] +
                                    [(entry[0], data) for entry, data in zip(compendium.ents, compendium.secs)])
        self.garage = g.read(self.base)
        self.spot = next(o['id'] for o in self.garage['spots'] if o['free'] and not o['experimental'])

    def test_charred_toros_writes_the_games_real_configuration(self):
        recipe = standout.RECIPES[(TOROS, CHARRED)]
        self.assertEqual(recipe['item'], TOROS_ITEM)
        self.assertEqual(recipe['spec'], TOROS_SPEC)
        self.assertEqual(recipe['saved_preset'], CHARRED)
        self.assertTrue(recipe['parts'])

        pick = {'model': fl.hexid(TOROS), 'standout': fl.hexid(CHARRED), 'spot': self.spot}
        out, log = g.apply(self.base, {'experimental': True, 'add': [pick]})
        save = fl.Save(out)
        car, = g._view(save.text(g.SEC_INV))['vehicles']
        # the row names the Toros's own item and carries the Charred Toros preset in V_PRESET (not 0, not a stray value)
        self.assertEqual(car['item'], TOROS_ITEM)
        self.assertEqual(car['cols'][g.V_PRESET] & g.M32, CHARRED)
        self.assertEqual(car['cols'][g.V_BITS], g.PARKED_BITS)
        # the record is the game's real Charred Toros configuration: its base spec, model and the recipe's parts in order
        record, = fl.payload(save.text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
        self.assertEqual(record[g.K_REC_ID], car['cols'][g.V_KEY] & g.M32)
        raw = g._record_raw(record)
        self.assertEqual(struct.unpack_from('<II', raw, 16), (TOROS_SPEC, TOROS))
        self.assertEqual(g.record_words(raw), recipe['parts'])
        self.assertTrue(next(e for e in log if e.get('step') == 'vehicle')['experimental'])
        # idempotent
        self.assertEqual(g.apply(out, {'experimental': True, 'add': [pick]}), (out, []))

    def test_the_look_is_on_it_and_nobody_tuned_it(self):
        parts = standout.RECIPES[(TOROS, CHARRED)]['parts']
        self.assertIn(0x23c81d59, parts)                                        # the livery the old recipe lacked
        self.assertFalse({u['word'] for u in g.UPGRADES.values()} & set(parts))  # no nitrous, turbo or transmission

    def test_the_card(self):
        charred = next(r for r in self.garage['standouts']
                       if r['model'] == fl.hexid(TOROS) and r['preset'] == fl.hexid(CHARRED))
        self.assertFalse(charred['look'] or charred['game'] or charred['called'] or charred['mission'])
        self.assertIsNone(charred['note'])
        self.assertIsNone(charred['image'])                                     # the capture shows the old dark one

    def test_rosebuds_speedo(self):
        speedo = next(r for r in self.garage['standouts'] if r['preset'] == 'bf9d1439')
        self.assertEqual((speedo['model'], speedo['name'], speedo['game']), ('cfb3870c', "Rosebud's Speedo", True))
        out, _ = g.apply(self.base, {'experimental': True, 'add': [{'model': 'cfb3870c', 'standout': 'bf9d1439', 'spot': self.spot}]})
        record, = fl.payload(fl.Save(out).text(g.SEC_VEH), g.SEC_VEH)[g.K_RECORDS]
        self.assertEqual(g.record_words(g._record_raw(record)), standout.GAME[(0xcfb3870c, 0xbf9d1439)]['parts'])

    def test_share_codes_keep_their_order(self):
        # vehicleshare.py's codes count on standoutdata's own table: a changed recipe there breaks codes already shared
        import standoutdata
        self.assertEqual(standoutdata.RECIPES[(TOROS, CHARRED)]['checksum'],
                         standout.checksum(TOROS, CHARRED, standoutdata.RECIPES[(TOROS, CHARRED)]))
        self.assertNotEqual(standoutdata.RECIPES[(TOROS, CHARRED)]['parts'], standout.RECIPES[(TOROS, CHARRED)]['parts'])


if __name__ == '__main__':
    unittest.main()
