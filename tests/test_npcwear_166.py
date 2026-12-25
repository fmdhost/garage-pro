"""Wear an NPC garment now with its render cache (1.66.0, npcrender, EXPERIMENTAL). engine/npcwear.py has the research.

What is checked here:
* the three curated pieces (Chrome Hearts pants c3eec7e4, Roxy Gold chain 10591fb9, Bae-Luxe chain d59862c3) each have a
  render-cache entry in charlookscache.py / charlooks.ALL_CACHE, built offline from the game's wardrobe records; the
  Delights tank 532cd958 (a 3b7601de runtime-field kit) never does;
* apply: the piece goes into the active worn record and its 0xcabbe057 entry into an EMPTY second-zone cache slot, with
  every one of the save's own cache entries kept byte for byte, the look pieces and the pointers unchanged, only the
  Character looks section changed, and the same edit again doing nothing;
* THE HARD SAFETY LINE: a write that does not round-trip is refused as verify_failed and nothing is persisted; a second
  character's worn record and cache are untouched;
* the refusals (not_allowed, not_compatible, bad_state, slot_clash, experimental_off, no_active_outfit);
* the real Save edits path (savedit.apply with an 'npcWear' edit).
Runs against copies of the local decrypted saves (read only); skipped when they are not on this machine."""
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine on sys.path)

import charlooks as L
import charlookscache as CC
import featurelib as fl
import npcwear as W
import savedit

SAVES = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/'
LUCIA = SAVES + 'sdimg_SAVEDATASARC0000/SARC0000'          # Lucia wears her active outfit
JASON = SAVES + 'sdimg_SAVEDATASARC0002/SARC0002'          # Jason wears his active outfit
BASE = W.BASE


def _worn(b, who):
    t = fl.Save(b).text(L.LOOKS)
    return L.worn_state(t, who)


def _cache_ids(st):
    return [L._kitid(e) for e in st['cache'][1]]


class Data(unittest.TestCase):
    def test_entries_built(self):
        ents = CC.entries()
        for h in ('c3eec7e4', '10591fb9', 'd59862c3'):
            self.assertIn(h, ents, '%s should have a built render-cache entry' % h)
            self.assertIn(h, L.ALL_CACHE)
        self.assertNotIn('532cd958', ents, 'the Delights tank is a runtime_field kit, no entry')

    def test_pieces_match_kit_list(self):
        # 1.68.0 (wardrobeeverything): the curated proven set is in charlooks' shared cache (NPC_WEAR_KITS); the full
        # expansion is in npcwear's own NW_CACHE. Every offered piece must have a built render-cache entry in one of them.
        self.assertTrue(set(L.NPC_WEAR_CURATED) <= set(W.PIECES))
        self.assertTrue(all(W._entry(k) for k in W.PIECES), 'every PIECE must have a render-cache entry')
        # the proven set draws from charlooks' shared cache, the expansion from npcwear's separate cache (not shared)
        self.assertTrue(set(L.NPC_WEAR_CURATED) <= set(L.ALL_CACHE))
        self.assertEqual(set(W.NW_CACHE) & set(L.NPC_WEAR_KITS), set())
        # each curated piece is offered only on its own body (the entry is body-specific)
        self.assertEqual(W.PIECES['c3eec7e4']['who'], 'jason')
        self.assertEqual(W.PIECES['10591fb9']['who'], 'lucia')
        self.assertEqual(W.PIECES['d59862c3']['who'], 'lucia')


@unittest.skipUnless(os.path.exists(LUCIA) and os.path.exists(JASON), 'the local decrypted saves are not on this machine')
class Apply(unittest.TestCase):
    def setUp(self):
        with open(LUCIA, 'rb') as f:
            self.lb = f.read()
        with open(JASON, 'rb') as f:
            self.jb = f.read()

    def test_read_offers_per_character(self):
        r = W.read(self.lb)
        self.assertTrue(r['lucia']['on'])
        loff = {o['hash'] for o in r['lucia']['offer']}
        joff = {o['hash'] for o in r['jason']['offer']}
        # the curated, reported pieces are still offered on their character
        self.assertTrue({'10591fb9', 'd59862c3', 'feaf853e', 'a1f5ca2e', 'cb5ba5db', '4d64dcd4'} <= loff)
        self.assertTrue({'c3eec7e4', 'f3b237ff', '9a02f875', '9f6df893', '63bdda43'} <= joff)
        # 1.68.0 (wardrobeeverything): the offer is now the full player-body set, split by character with no overlap
        self.assertGreater(len(loff), 1000)
        self.assertGreater(len(joff), 1000)
        self.assertEqual(loff & joff, set())

    def test_wear_chain_on_lucia(self):
        before = _worn(self.lb, 'lucia')
        out, log = W.apply(self.lb, {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}})
        self.assertNotEqual(out, self.lb)
        st = _worn(out, 'lucia')
        self.assertIn('10591fb9', {k for k, _ in st['kits'][1]})
        self.assertIn('10591fb9', _cache_ids(st))
        # the entry landed in the second zone (indices CACHE_A..CACHE_A+CACHE_B)
        idx = _cache_ids(st).index('10591fb9')
        self.assertTrue(L.CACHE_A <= idx < L.CACHE_A + L.CACHE_B)
        # every one of the save's own cache entries is still there, byte for byte
        for e in before['cache'][1]:
            if e != L.EMPTY_ENTRY:
                self.assertIn(e, st['cache'][1])
        self.assertTrue(log and log[0]['experimental'] and log[0]['pieces'] == ['10591fb9'])

    def test_wear_pants_on_jason(self):
        out, _ = W.apply(self.jb, {'experimental': True, 'jason': {'kits': [['c3eec7e4', BASE]]}})
        st = _worn(out, 'jason')
        self.assertIn('c3eec7e4', {k for k, _ in st['kits'][1]})
        self.assertIn('c3eec7e4', _cache_ids(st))

    def _distinct(self, who, n):
        """n Jason/Lucia offered hashes with distinct wardrobe slots (no slot_clash), that aren't already worn."""
        worn = {k for k, _ in _worn(self.jb if who == 'jason' else self.lb, who)['kits'][1]}
        out, seen = [], set()
        for h, d in W.PIECES.items():
            if d['who'] != who or h in worn:
                continue
            sk = W._slotkey(h)
            if sk in seen:
                continue
            seen.add(sk)
            out.append(h)
            if len(out) >= n:
                break
        return out

    def test_read_free_slots(self):
        # npcwearmerge-168: the read reports the per-character render-cache budget (cap) and how many empty slots are left
        r = W.read(self.lb)
        self.assertEqual(r['lucia']['cap'], L.CACHE_B)
        self.assertIsInstance(r['lucia']['free'], int)
        self.assertTrue(0 <= r['lucia']['free'] <= L.CACHE_B)
        before = r['lucia']['free']
        out, _ = W.apply(self.lb, {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}})
        self.assertEqual(W.read(out)['lucia']['free'], before - 1)   # one slot filled

    def test_wear_many_merges(self):
        # npcwearmerge-168: a SET of pieces is placed together, each into its own empty hole; all kept, worn grows by the
        # set size, every one of the save's own cache entries stays, and the same set again changes nothing.
        pieces = self._distinct('jason', 3)
        self.assertEqual(len(pieces), 3)
        before = _worn(self.jb, 'jason')
        kept0 = before['cache'][1]
        out, log = W.apply(self.jb, {'experimental': True, 'jason': {'kits': [[h, BASE] for h in pieces]}})
        st = _worn(out, 'jason')
        worn_now = {k for k, _ in st['kits'][1]}
        for h in pieces:
            self.assertIn(h, worn_now)
            self.assertIn(h, _cache_ids(st))
        # each landed in its own second-zone hole, all distinct
        idxs = [_cache_ids(st).index(h) for h in pieces]
        self.assertEqual(len(set(idxs)), 3)
        self.assertTrue(all(L.CACHE_A <= i < L.CACHE_A + L.CACHE_B for i in idxs))
        self.assertEqual(len(st['kits'][1]), len(before['kits'][1]) + 3)
        for e in kept0:                                   # holes only: every pre-existing entry survives byte for byte
            if e != L.EMPTY_ENTRY:
                self.assertIn(e, st['cache'][1])
        self.assertEqual(log[0]['pieces'], pieces)
        self.assertEqual(len(log[0]['pieces']), 3)
        out2, log2 = W.apply(out, {'experimental': True, 'jason': {'kits': [[h, BASE] for h in pieces]}})
        self.assertEqual(out2, out)                       # idempotent for the whole set
        self.assertEqual(log2, [])

    def test_budget_overflow_refused(self):
        # more pieces than the free render-cache slots is refused cleanly (no_cache_room), nothing written, no silent drop
        free = W.read(self.jb)['jason']['free']
        pieces = self._distinct('jason', free + 1)
        self.assertEqual(len(pieces), free + 1)
        with self.assertRaises(fl.FeatureError) as cm:
            W.apply(self.jb, {'experimental': True, 'jason': {'kits': [[h, BASE] for h in pieces]}})
        self.assertEqual(str(cm.exception), 'no_cache_room')

    def test_only_looks_section_changes(self):
        out, _ = W.apply(self.lb, {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}})
        s0, s2 = fl.Save(self.lb), fl.Save(out)
        ei = s0.index(L.LOOKS)
        self.assertEqual(len(s0.secs), len(s2.secs))
        for i, (x, y) in enumerate(zip(s0.secs, s2.secs)):
            if i != ei:
                self.assertEqual(x, y, 'section %d must be untouched' % i)

    def test_second_character_untouched(self):
        out, _ = W.apply(self.jb, {'experimental': True, 'jason': {'kits': [['c3eec7e4', BASE]]}})
        self.assertEqual(_worn(self.jb, 'lucia')['kits'][1], _worn(out, 'lucia')['kits'][1])
        self.assertEqual(_worn(self.jb, 'lucia')['cache'][1], _worn(out, 'lucia')['cache'][1])

    def test_idempotent(self):
        edit = {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}}
        out, _ = W.apply(self.lb, edit)
        out2, log2 = W.apply(out, edit)
        self.assertEqual(out2, out)
        self.assertEqual(log2, [])

    def test_bad_write_refused_nothing_persisted(self):
        # force the written worn record to be wrong so the read-back cannot match: it must raise verify_failed, not save
        edit = {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}}
        with mock.patch.object(W.L, '_text', lambda kits: b'[]'):
            with self.assertRaises(fl.FeatureError) as cm:
                W.apply(self.lb, edit)
        self.assertEqual(cm.exception.args[0], 'verify_failed')

    def test_cache_drop_refused(self):
        # a placement that drops one of the save's own entries must be refused (the no-corruption guard)
        real = W._place_cache
        def bad(cache, entries):
            got = real(cache, entries)
            got[0] = L.EMPTY_ENTRY                          # pretend we clobbered a first-zone (save-owned) entry
            return got
        edit = {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}}
        with mock.patch.object(W, '_place_cache', bad):
            with self.assertRaises(fl.FeatureError) as cm:
                W.apply(self.lb, edit)
        self.assertEqual(cm.exception.args[0], 'verify_failed')

    def test_refusals(self):
        cases = [
            ({'experimental': True, 'lucia': {'kits': [['c3eec7e4', BASE]]}}, 'not_compatible'),   # pants is Jason's
            ({'experimental': True, 'jason': {'kits': [['deadbeef', BASE]]}}, 'not_allowed'),
            ({'experimental': True, 'lucia': {'kits': [['10591fb9', BASE], ['d59862c3', BASE]]}}, 'slot_clash'),
            ({'experimental': True, 'jason': {'kits': [['c3eec7e4', '12345678']]}}, 'bad_state'),
            ({'jason': {'kits': [['c3eec7e4', BASE]]}}, 'experimental_off'),
        ]
        for edit, code in cases:
            b = self.jb if 'jason' in edit else self.lb
            with self.assertRaises(fl.FeatureError) as cm:
                W.apply(b, edit)
            self.assertEqual(cm.exception.args[0], code, edit)

    def test_no_active_outfit(self):
        # Jason is not wearing his active outfit on the Lucia save; a pants write must refuse, not touch it
        with self.assertRaises(fl.FeatureError) as cm:
            W.apply(self.lb, {'experimental': True, 'jason': {'kits': [['c3eec7e4', BASE]]}})
        self.assertEqual(cm.exception.args[0], 'no_active_outfit')

    def test_through_savedit(self):
        out, log = savedit.apply(self.lb, {'npcWear': {'experimental': True, 'lucia': {'kits': [['10591fb9', BASE]]}}})
        st = _worn(out, 'lucia')
        self.assertIn('10591fb9', {k for k, _ in st['kits'][1]})
        self.assertIn('10591fb9', _cache_ids(st))
        self.assertTrue(any(e.get('feature') == 'npcwear' for e in log))

    def test_through_savedit_many(self):
        # npcwearmerge-168: the real Save edits path (savedit.apply, what /api/patch runs) writes a SET of merged NPC
        # render-cache pieces, so the UI's growing set survives a save together.
        pieces = self._distinct('jason', 3)
        out, log = savedit.apply(self.jb, {'npcWear': {'experimental': True, 'jason': {'kits': [[h, BASE] for h in pieces]}}})
        st = _worn(out, 'jason')
        worn = {k for k, _ in st['kits'][1]}
        cache = _cache_ids(st)
        for h in pieces:
            self.assertIn(h, worn)
            self.assertIn(h, cache)
        self.assertTrue(any(e.get('feature') == 'npcwear' for e in log))
        self.assertEqual(W.read(out)['jason']['free'], W.read(self.jb)['jason']['free'] - 3)


if __name__ == '__main__':
    unittest.main()
