# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Niko Bellic on Jason after a custom hash (GitHub #693, "Cannot save Niko NPC anymore.", 1.67.0, PS5): the reporter
typed a model name into the Custom hash box (sc_alien: unknown to the repo, written anyway; the game showed Jason as
before), then picked Niko Bellic from the NPC list and every save failed with

    Error code: save_bad_request / Part: charLooks (jason) / charLooks: jason (charlooks.py line 1823) / stage: patching

with and without Niko's other pieces, with Niko the only edit, on fresh downloads alike (the other NPCs saved fine).

The page keeps the custom hashes written to a character (ahRemember, localStorage) and sends them with every later
look pick ('hashes': the engine takes them out with the look's parts, 1.62.0 anyhash-162). charlooks._choice refused
a recipe look (Niko is RECIPE, written whole) with any hashes at all, and the hashes come from the browser, not from
the save: so one hash test left Niko unsavable for good. Niko saved well enough before 1.62.0 added the hash box, as
the reporter says. A recipe look is written whole (the recipe's lists replace every look record, the worn record and
the render cache): the custom hashes are out of the save whatever it says of them, so the engine takes the pick and
writes the same save as Niko alone."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlookshash as AH
import savedit
import test_nikolook_160 as NL

ALIEN = '%08x' % AH.parse('sc_alien')[0]      # the name the reporter typed: a kit the repo doesn't know
HASHES = [[ALIEN, 'head']]                    # what the page sends with every later look ('hashes', ahHashes)


def go(b, **c):
    return L.apply(b, {'experimental': True, 'jason': c})


def kits_of(b):
    """Every kit of every record of Jason's entry."""
    return {k for _, kits in NL.slots(b).values() for k, _ in (kits or [])}


class NikoAfterACustomHash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = NL.save()
        cls.niko, cls.log = go(cls.b, preset='hitman')

    def test_sc_alien_is_a_hash_the_repo_doesnt_know(self):
        """The reporter's test: a name the game hashes, unknown to the repo (so written only with "Write it anyway")."""
        self.assertEqual(AH.parse('sc_alien')[1], 'name')
        self.assertEqual(AH.verdict('jason', 'head', ALIEN), ('unknown', None))
        self.assertTrue(L.recipe_of(L.PRESETS[('jason', 'hitman')]))      # Niko is the recipe look, written whole

    def test_niko_with_the_hashes_the_page_sends(self):
        """Niko picked with the custom hashes written before: saved, as the same save Niko alone writes."""
        out, log = go(self.b, preset='hitman', hashes=HASHES)
        self.assertEqual(out, self.niko)
        self.assertEqual([x['look'] for x in log], ['hitman'])
        self.assertEqual(L.read(out)['characters']['jason']['now'], 'hitman')
        self.assertNotIn(ALIEN, kits_of(out))
        self.assertEqual(go(out, preset='hitman', hashes=HASHES), (out, []))      # the same edit again: nothing

    def test_after_the_hash_was_written(self):
        """The reporter's order: sc_alien on Jason's head first (written anyway), then Niko with the hashes kept."""
        alien, log = go(self.b, custom=[{'part': 'head', 'hash': ALIEN, 'anyway': True}])
        self.assertEqual([x['look'] for x in log], ['custom'])
        self.assertIn(ALIEN, kits_of(alien))
        out, log = go(alien, preset='hitman', hashes=HASHES)
        self.assertEqual(out, self.niko)                                 # written whole: the hash is out too
        self.assertNotIn(ALIEN, kits_of(out))
        self.assertEqual(L.read(out)['characters']['jason']['now'], 'hitman')

    def test_through_savedit(self):
        """The save button's path (stage: patching): no save_bad_request."""
        out, _ = savedit.apply(self.b, {'charLooks': {'experimental': True, 'jason': {'preset': 'hitman', 'hashes': HASHES}}})
        self.assertEqual(out, self.niko)

    def test_with_the_other_pieces(self):
        """Niko with his other pieces (addPieces, 1.62.0 nikoraid) and the hashes: saved too."""
        both, _ = go(self.b, preset='hitman', addPieces=True)
        out, log = go(self.b, preset='hitman', addPieces=True, hashes=HASHES)
        self.assertEqual(out, both)
        self.assertNotIn(ALIEN, kits_of(out))


if __name__ == '__main__':
    unittest.main()
