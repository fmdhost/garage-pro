# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A look's drawing data stays when something is written over it (1.69.0; Discord: "when you put hash codes for tats the
skin color goes back to lucia tone"). The working saves' Vicki and Valentina hold render-cache entries of kits that are in
the look records but not worn (Vicki's body and hair colour); a custom hash, a hairstyle and another look's hair or face
counted the worn kits only and took them out. Engine charlooks.unworn."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import test_charlooks_157 as CL

LOOKED = {w: L.CW.LOOKS[w]['looked'] for w in ('vicki', 'valentina')}
TATTOO = [{'part': 'tattoo', 'hash': 'deadbeef', 'anyway': True}]


def entries(b, who='lucia'):
    return [L._kitid(e) for e in L.worn_state(fl.Save(b).text(L.LOOKS), who)['cache'][1]]


def held(b, who='lucia'):
    return {k for _, _, r in L.records(fl.Save(b).text(L.LOOKS), who) for k, _ in r}


class Entries(unittest.TestCase):
    def setUp(self):
        self.own = CL.save()

    def test_a_custom_hash_keeps_them(self):
        for look, ks in LOOKED.items():
            with self.subTest(look=look):
                b, _ = CL.go(self.own, 'lucia', preset=look)
                self.assertLessEqual(set(ks), set(entries(b)))
                out, _ = CL.go(b, 'lucia', custom=TATTOO)
                self.assertIn('deadbeef', held(out))
                self.assertEqual(entries(out), entries(b))          # the same entries in the same places
                both, _ = CL.go(self.own, 'lucia', preset=look, custom=TATTOO)
                self.assertEqual(entries(both), entries(b))
                self.assertEqual(CL.go(out, 'lucia', custom=TATTOO)[1], [])      # the same again changes nothing

    def test_another_hair_keeps_the_body(self):
        b, _ = CL.go(self.own, 'lucia', preset='vicki')
        out, _ = CL.go(b, 'lucia', preset='mandy', parts=['hair'])
        body = {k for k, _ in L._preset('lucia', 'vicki')['body']} & set(LOOKED['vicki'])
        hair = {k for k, _ in L._preset('lucia', 'vicki')['hair']} & set(LOOKED['vicki'])
        self.assertTrue(body and hair)
        self.assertLessEqual(body, set(entries(out)))
        self.assertFalse(hair & set(entries(out)))                  # the entries of the hair go with the hair

    def test_vicki_in_the_working_saves_order(self):
        """Her skin and body entries come before her tattoos, as the one game-drawn save holds them; written after them
        players got the skin without the tattoos."""
        for c in ({'preset': 'vicki'}, {'preset': 'vicki', 'custom': TATTOO}, {'preset': 'vicki', 'parts': ['face', 'body']},
                  {'preset': 'vicki', 'parts': ['face', 'body'], 'hairFrom': 'mandy'}):
            ids = entries(CL.go(self.own, 'lucia', **c)[0])[L.CACHE_A + L.CACHE_B + 1:]
            order = [k for k in L.CW_ORDER['vicki'] if k in ids]
            self.assertEqual([k for k in ids if k in L.CW_ORDER['vicki']], order, c)
            self.assertLess(ids.index('3f39c350'), ids.index('9349b1d7'))

    def test_a_whole_look_or_her_own_leaves_none(self):
        b, _ = CL.go(self.own, 'lucia', preset='vicki')
        self.assertEqual(entries(CL.go(b, 'lucia', preset='mandy')[0]), entries(CL.go(self.own, 'lucia', preset='mandy')[0]))
        self.assertFalse(set(LOOKED['vicki']) & set(entries(CL.go(b, 'lucia', preset='own')[0])))

    def test_only_what_the_look_records_hold(self):
        b, _ = CL.go(self.own, 'lucia', preset='vicki')
        t = fl.Save(b).text(L.LOOKS)
        st = L.worn_state(t, 'lucia')
        got = {k for k, _ in L.unworn(t, 'lucia', st, st['kits'][1])}
        self.assertEqual(got, set(LOOKED['vicki']))
        self.assertFalse(L.unworn(t, 'lucia', st, st['kits'][1], gone=got))
        t = fl.Save(self.own).text(L.LOOKS)
        st = L.worn_state(t, 'lucia')
        self.assertEqual(L.unworn(t, 'lucia', st, st['kits'][1]), [])


if __name__ == '__main__':
    unittest.main()
