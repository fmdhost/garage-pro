# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Small gaps players named in Discord #feature-requests (1.69.0): a version's code pasted as an item code says so, tights
and sleeves have a category, a refused plate names its car, and Cleo is found by her name."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine'))
import charlooks as L
import charlookshash as H
import featurelib as fl
import garage


class ForumFixes(unittest.TestCase):
    def test_a_version_code_is_named_as_one(self):
        for code in ('44E21C90', 'DAFF4881', 'B8762806'):
            r = H.check('lucia', 'piece', '0x' + code)
            self.assertEqual((r['verdict'], r.get('version')), ('unknown', True), code)

    def test_a_piece_and_a_made_up_hash_are_not_versions(self):
        self.assertNotIn('version', H.check('lucia', 'piece', '0x809A989F'))
        r = H.check('lucia', 'piece', '0xDEADBEEF')
        self.assertEqual(r['verdict'], 'unknown')
        self.assertNotIn('version', r)

    def test_tights_and_sleeves_have_a_category(self):
        self.assertEqual({k: H.where_of('063f7dd9')[k] for k in ('label', 'part')}, {'label': 'Tights', 'part': 'piece'})
        self.assertEqual({k: H.where_of('11a1bdcf')[k] for k in ('label', 'part')}, {'label': 'Sleeves', 'part': 'piece'})

    def test_a_refused_plate_names_the_plate_and_the_car(self):
        with self.assertRaises(fl.FeatureError) as c:
            garage._plate_for('ab!', False, 'Sugoi')
        self.assertEqual((str(c.exception), c.exception.detail), ('plate_characters', '"ab!" (Sugoi)'))
        self.assertTrue(all(garage._model_name(mh) for mh in list(garage.MODELS)[:50]))

    def test_cleo_is_found_by_name(self):
        p = L.PRESETS[('lucia', 's_f_x_pg_stripclubdancers_00_face8')]
        self.assertEqual(L.look_note(p).get('aka'), 'Cleo')
        self.assertTrue(L.look_note(p).get('lookNote'))
        self.assertEqual(L.look_note(L.PRESETS[('lucia', 'jacki')]).get('aka'), 'Jackie')

    def test_body_piercings_are_known_and_pickable(self):
        # GitHub #788: the body piercings read as an unknown hash and had no list to pick from
        r = H.check('lucia', 'piece', '0x809A989F')
        self.assertEqual((r['verdict'], r['name'], r['cache'], len(r['states'])), ('ok', 'Body piercings', True, 21))
        self.assertEqual(H.check('jason', 'piece', '0x809A989F')['verdict'], 'other_body')
        app = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui', 'app.js'), encoding='utf-8').read()
        names = app[app.index("AH_STATE_NAMES = {'809a989f': {"):]
        names = names[:names.index('}};')]
        import re
        self.assertEqual(set(re.findall(r"'([0-9a-f]{8})': '", names)), set(r['states']))   # every version has a name
        for st in r['states']:
            e = H.entries('lucia', [{'part': 'piece', 'hash': '809a989f', 'state': st}])[0]    # no "anyway" needed
            self.assertFalse(e['anyway'])


if __name__ == '__main__':
    unittest.main()
