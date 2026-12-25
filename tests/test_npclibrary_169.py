# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.69.0: the whole looks players collected (engine/npclibrary.py), and the added characters kept in the data folder
(charlooksadd.Kept). kh3ros. (Discord, 23 Dec 2026): after an update "Dancer Ninenine cuban 0" was gone and "the body
doesnt change": the look came from an edited charlooksnpc.py, which the update put back, and the program's own Cuban
dancers are face and hair only."""
import json
import tempfile
import unittest
from pathlib import Path

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import charlooksadd as A
import npclibrary
import test_charlooks_157 as CL

CUBAN0 = 'cm_dancer_ninenine_cuban_00'


class Library(unittest.TestCase):
    def test_every_look_has_a_face_hair_and_body_of_its_own(self):
        lib = L.library()
        self.assertEqual(len(lib), len(npclibrary.LOOKS))
        self.assertGreater(len(lib), 100)
        for (who, pid), p in lib.items():
            self.assertEqual(who, 'lucia')
            self.assertTrue(all(p[g] for g in L.GROUPS), pid)
            self.assertFalse(p['faceOnly'], pid)
            roles = {L.ROLES.get(k) for k, _ in p['body']}
            self.assertLessEqual({'hands', 'feet'}, roles, pid)
            self.assertTrue({'build', 'shape'} & roles or not L.face_only(p), pid)
            self.assertEqual(L.cache_coverage(p)['parts']['body'], 'full', pid)
            self.assertEqual(L.cache_coverage(p)['parts']['face'], 'full', pid)

    def test_names_and_ids_are_single_and_not_a_catalogue_look(self):
        ids, names = [r[0] for r in npclibrary.LOOKS], [r[1] for r in npclibrary.LOOKS]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(len(set(names)), len(names))
        self.assertFalse({('lucia', i) for i in ids} & set(L.PRESETS))

    def test_listed_after_the_generated_looks_and_never_in_presets(self):
        g = L.generated()['lucia']
        whole = [e for e in g if e.get('fullBody')]
        self.assertEqual(len(whole), len(npclibrary.LOOKS))
        e = next(e for e in whole if e['id'] == CUBAN0)
        self.assertEqual(e['parts'], ['face', 'hair', 'body'])
        self.assertIn('Cuban 0', e['aka'])                 # the name players know it by
        self.assertFalse(e['tested'])
        self.assertNotIn(('lucia', CUBAN0), L.PRESETS)

    def test_every_look_goes_in_with_its_body_and_comes_out_byte_for_byte(self):
        b = CL.save()
        own = L.read(b)['characters']['lucia']['own']
        some = list(L.library().items())                   # (all 105 went in and out on 23 Dec 2026; a sixth here)
        for (who, pid), p in some[::6] + [(('lucia', CUBAN0), L.library()[('lucia', CUBAN0)])]:
            with self.subTest(pid):
                x, _ = L.apply(b, {'experimental': True, who: {'preset': pid}})
                have = {k for k, _ in CL.kits(x, who, CL.LOOK)}
                self.assertLessEqual({k for g in L.GROUPS for k, _ in p[g]}, have)
                self.assertEqual(L.read(x)['characters'][who]['now'], pid)
                self.assertEqual(L.apply(x, {'experimental': True, who: {'preset': pid}})[0], x)   # again: nothing new
                self.assertEqual(L.apply(x, {'experimental': True, who: {'restore': own}})[0], b)

    def test_a_catalogue_look_is_still_the_look_now(self):
        """A save with one of the program's own looks isn't read as a look of the library that shares its face."""
        b = CL.save()
        for pid in ('s_f_y_aa_dancernine1ninecuban_00', 'vicki', 'mandy'):
            x, _ = L.apply(b, {'experimental': True, 'lucia': {'preset': pid}})
            self.assertEqual(L.read(x)['characters']['lucia']['now'], pid)


class Kept(unittest.TestCase):
    LINE = 'npc.1=s_f_y_test|look:3,=' + ',='.join('%s:EA24B45E' % k for k in ('3cd8ba84', '9a20772d', '9b192bf8', '883a2724'))

    def test_an_added_look_is_there_after_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            store = {}
            A.add(store, 'lucia', self.LINE)
            self.assertTrue(A.Kept(d).save(store))
            again = A.Kept(d).load()
            self.assertEqual(again, store)                 # the same id too: a pick made before still finds it

    def test_no_file_a_broken_one_and_a_bad_entry(self):
        with tempfile.TemporaryDirectory() as d:
            k = A.Kept(d)
            self.assertEqual(k.load(), {})
            f = Path(d) / A.KEPT
            for text in ('', '{', '[]', '{"looks": 4}', '{"looks": [1, null, {}, {"who": "x", "items": [["3cd8ba84", "44e21c90"]]}]}'):
                f.write_text(text, 'utf-8')
                self.assertEqual(k.load(), {})
            f.write_text(json.dumps({'looks': [{'who': 'lucia', 'name': 'A', 'items': [['3cd8ba84', '44e21c90'], ['zz', 1], 7]},
                                               {'who': 'lucia', 'name': 'B', 'items': [['3cd8ba84', '44e21c90'], ['zz', 1]]}]}), 'utf-8')
            self.assertEqual([p['name'] for p in k.load().values()], ['B'])

    def test_a_folder_that_cannot_be_written_is_said(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x'
            f.write_text('', 'utf-8')
            self.assertFalse(A.Kept(f).save({}))


if __name__ == '__main__':
    unittest.main()
