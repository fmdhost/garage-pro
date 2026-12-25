"""Custom hash versions / packs and the extra drawing data (Boyley1996, Save-Garage-Addon, adapted onto 1.68.0).

ADDITIVE and non-regressing:
  * charlookscache.py's entries() stays a byte-for-byte subset of the merged set: every existing entry is unchanged,
    the extra drawing data is a separate module (charlookscachex.py) and is NOT folded into charlooks.ALL_CACHE, so
    presets, looks, recipes and the restore/way-back path are untouched (no render-cache bloat).
  * charlooks.CUSTOM_CACHE = ALL_CACHE + the extra entries, used only by the experimental Custom hash feature: the
    checker/version/where reads and the Custom hash write (scoped per write like a community look's look['cache']).
  * a piece's version (state) is written as (kit, state) with the kit's own render-cache entry; "Put back" restores
    the file byte for byte.
"""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlookscache as CC
import charlookscachex as CCX
import charlookshash as AH
import featurelib as fl
import outfiteditor as OE
import test_anyhash_162 as A
import test_mandysave_157 as MS

WORN, LOOK, LOOK2 = MS.WORN, MS.LOOK, MS.LOOK2
# Boyley's Xbox-tested set (README): body piercings and their version 4b2b0cc9, the Mandy bikini pieces, an NPC tattoo
PIERCINGS, PIERCINGS_V = '809a989f', '4b2b0cc9'
MANDY_BRA, MANDY_GSTRING, MANDY_SLIPPERS, TATTOO = '662d9bf7', '191c995c', '9690a6d0', '8b79f04a'
TESTED = (PIERCINGS, MANDY_BRA, MANDY_GSTRING, MANDY_SLIPPERS, TATTOO)


def wstate(b, who='lucia'):
    """{kit: state} of the worn record."""
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    return dict(st['kits'][1])


class CacheSuperset(unittest.TestCase):
    def test_existing_entries_unchanged_and_extra_is_separate(self):
        base, extra = CC.entries(), CCX.entries()
        # the extra data never repeats or alters an existing charlookscache.py entry
        self.assertTrue(set(base).isdisjoint(set(extra)), 'extra cache overlaps charlookscache.py')
        # ALL_CACHE is unchanged by the add: every ALL_CACHE entry is in CUSTOM_CACHE byte for byte
        for k, v in L.ALL_CACHE.items():
            self.assertEqual(L.CUSTOM_CACHE[k], v, k)
        # CUSTOM_CACHE is the superset: ALL_CACHE plus the extra entries
        self.assertTrue(set(L.ALL_CACHE) <= set(L.CUSTOM_CACHE))
        self.assertTrue(set(k for k in extra) <= set(L.CUSTOM_CACHE))

    def test_existing_confirmed_entry_is_byte_identical(self):
        # a confirmed, already-shipped entry (Mandy's head) must not move or change
        self.assertIn(A.MANDY_HEAD, L.ALL_CACHE)
        self.assertEqual(L.CUSTOM_CACHE[A.MANDY_HEAD], L.ALL_CACHE[A.MANDY_HEAD])

    def test_new_tested_entries_present_only_in_the_extra_module(self):
        for k in TESTED:
            self.assertNotIn(k, CC.entries(), k)          # not in the original cache
            self.assertNotIn(k, L.ALL_CACHE, k)           # and not folded into ALL_CACHE
            self.assertIn(k, CCX.entries(), k)            # it is a new, added entry
            self.assertIn(k, L.CUSTOM_CACHE, k)           # reachable by the Custom hash feature


class CheckVersionsAndWhere(unittest.TestCase):
    def test_states_where_and_cache_flag(self):
        r = AH.check('lucia', 'piece', PIERCINGS)
        self.assertEqual(len(r['states']), 21)
        self.assertIn(PIERCINGS_V, r['states'])
        self.assertEqual(r['where']['label'], 'Body Piercings')
        self.assertEqual(r['where']['part'], 'piece')
        self.assertTrue(r['cache'])                       # reachable now, so the page can offer drawing data

    def test_paste_a_whole_line_picks_item_and_version(self):
        r = AH.check('lucia', 'piece', 'Body piercing\tname\t800930D2\t809A989F\t4B2B0CC9')
        self.assertEqual((r['how'], r['hash'], r['lineState']), ('line', PIERCINGS, PIERCINGS_V))

    def test_npc_tattoo_where(self):
        r = AH.check('lucia', 'overlay', TATTOO)
        self.assertEqual(r['where']['label'], 'Tattoo, Right Leg')
        self.assertEqual(r['where']['part'], 'overlay')

    def test_state_validation(self):
        e = AH.entries('lucia', [{'part': 'piece', 'hash': PIERCINGS, 'anyway': True, 'state': PIERCINGS_V}])
        self.assertEqual(e[0]['state'], PIERCINGS_V)
        base = AH.entries('lucia', [{'part': 'piece', 'hash': PIERCINGS, 'anyway': True, 'state': L.BASE}])
        self.assertIsNone(base[0]['state'])               # base is no state
        with self.assertRaises(fl.FeatureError):
            AH.entries('lucia', [{'part': 'piece', 'hash': PIERCINGS, 'anyway': True, 'state': 'deadbeef'}])


class VersionWrite(unittest.TestCase):
    def test_piece_written_in_the_picked_version_with_its_entry(self):
        b = MS.save()
        out, log = A.custom(b, 'lucia', None, {'part': 'piece', 'hash': PIERCINGS, 'anyway': True, 'state': PIERCINGS_V})
        self.assertIn(PIERCINGS, A.kits(out, WORN))                         # worn
        self.assertEqual(wstate(out)[PIERCINGS], PIERCINGS_V)              # in the picked version
        self.assertEqual(A.cache(out)[PIERCINGS], L.CUSTOM_CACHE[PIERCINGS])   # with its render-cache entry
        self.assertEqual(A.kits(out, LOOK), A.kits(b, LOOK))               # her look records untouched
        self.assertEqual(A.kits(out, SAVED := MS.SAVED), A.kits(b, SAVED))  # a saved outfit: never

    def test_base_is_what_was_written_before(self):
        b = MS.save()
        out, _ = A.custom(b, 'lucia', None, {'part': 'piece', 'hash': PIERCINGS, 'anyway': True})           # no state
        self.assertEqual(wstate(out)[PIERCINGS], L.BASE)

    def test_put_back_restores_byte_for_byte(self):
        b = MS.save()
        own = A.own_copy(b, 'lucia')
        out, _ = A.custom(b, 'lucia', None, {'part': 'piece', 'hash': PIERCINGS, 'anyway': True, 'state': PIERCINGS_V})
        self.assertNotEqual(out, b)
        r = dict(own, hashes=[[PIERCINGS, 'piece']])
        self.assertTrue(L.restore_check(out, 'lucia', r)['match'])
        back, log = A.go(out, 'lucia', restore=r)
        self.assertEqual(back, b)                                          # the way back is exact
        self.assertEqual(log[0]['look'], 'restore')

    def test_presets_do_not_see_the_extra_cache(self):
        # a normal preset apply uses ALL_CACHE only: the extra entries never enter a preset's render-cache write
        b = MS.save()
        out, _ = A.go(b, 'lucia', preset='mandy', parts=['face', 'hair', 'body'])
        for k in A.cache(out):
            self.assertNotIn(k, [x for x in CCX.entries() if x not in L.ALL_CACHE], 'a preset wrote an extra entry')


class OutfitEditorDrawnState(unittest.TestCase):
    def test_drawn_state_relaxes_bad_state_for_a_listed_version(self):
        self.assertTrue(OE._drawn_state(int(PIERCINGS, 16), int(PIERCINGS_V, 16)))
        self.assertFalse(OE._drawn_state(int(PIERCINGS, 16), int('deadbeef', 16)))


if __name__ == '__main__':
    unittest.main()
