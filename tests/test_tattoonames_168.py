"""1.68.0: the 85 parlour tattoos the game's English text leaves blank now show a community name (tattoonames_extra.py,
from the community tattoo catalogue), used ONLY when the game names none, so a game-text update always wins. These are
tattoos the parlours already sell, so nothing new is made applicable, only named."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401

import tattoodata as TD
import tattoonames_extra
import tattoos


class Names(unittest.TestCase):
    def test_every_unnamed_parlour_tattoo_now_has_a_name(self):
        unnamed = [i for i, r in TD.TATTOOS.items() if r[1] is None]
        self.assertTrue(unnamed, 'there are parlour tattoos with no game name')
        for i in unnamed:
            self.assertTrue(tattoos.OFFER[int(i, 16)]['name'], '%s should have a name now' % i)

    def test_game_named_tattoos_are_not_overridden(self):
        for i, r in TD.TATTOOS.items():
            if r[1]:                                  # a real game name
                self.assertEqual(tattoos.OFFER[int(i, 16)]['name'], r[1], '%s keeps its game name' % i)

    def test_extra_only_covers_unnamed_ids(self):
        # every extra name is for an id the catalogue has AND the game leaves blank (no silent override of a named one)
        for i in tattoonames_extra.EXTRA:
            self.assertIn(i, TD.TATTOOS, '%s is a known parlour tattoo' % i)
            self.assertIsNone(TD.TATTOOS[i][1], '%s was unnamed by the game' % i)

    def test_label_uses_the_extra_name(self):
        i = next(iter(tattoonames_extra.EXTRA))
        self.assertIn(tattoonames_extra.EXTRA[i].split(' (')[0], tattoos.label_of(int(i, 16)))


if __name__ == '__main__':
    unittest.main()
