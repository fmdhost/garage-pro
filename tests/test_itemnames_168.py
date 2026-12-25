"""Community-reported names added by hand in 1.68.0 (Discord/GitHub). Items and a garage the save can hold with no
name in the game's item database or any text table, so the page showed only the raw hash. Added to the display-only
ITEM_LABELS table (itemnames.py), which the Save data tab reads through hashnames and the Garage tab reads through
garage.property_label. Display only: nothing here reads or writes a save, and none is offered as a wearable.

242f09fb is the Diablo Roofing garage (GitHub #743); it resolves through garage.property_label as well. The two chain
hashes the batch also listed (10591fb9 Roxy Gold, d59862c3 Bae-Luxe) already resolve from the 1.64/1.65 chain work, so
they are not re-added here; this test asserts they still have their earlier names."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import garage
import hashnames
import itemnames

NEW = {
    0x242f09fb: 'Diablo Roofing',
    0x83b80f3c: 'MX Helmet (Yellow)',
    0x9a02f875: 'S4S Chain',
    0xb1b4c74d: 'Black Surgical Mask',
    0xfb2eb321: 'Scuba Mask',
}


class CommunityNames(unittest.TestCase):
    def test_in_item_labels(self):
        for h, name in NEW.items():
            with self.subTest('%08x' % h):
                self.assertEqual(itemnames.ITEM_LABELS.get(h), name)

    def test_hashnames_shows_them(self):
        """The Save data tab's lookup gives the readable name instead of the raw hash."""
        for h, name in NEW.items():
            with self.subTest('%08x' % h):
                self.assertEqual(hashnames.lookup(h)['text'], name)

    def test_garage_label(self):
        """The Diablo Roofing garage now has a name in the Garage tab (it had an empty label in garagedata)."""
        self.assertEqual(garage.property_label(0x242f09fb), 'Diablo Roofing')

    def test_item_labels_sorted(self):
        """ITEM_LABELS stays sorted by hash, the way the table is kept (the new rows included)."""
        keys = list(itemnames.ITEM_LABELS)
        self.assertEqual(keys, sorted(keys))

    def test_chains_already_named(self):
        """The two chains the batch listed were named in earlier work and still resolve."""
        import garmentnames
        self.assertEqual(garmentnames.label(0x10591fb9), "Roxy's Chain (Gold)")
        self.assertEqual(garmentnames.label(0xd59862c3), 'Bae-Luxe Chain')


if __name__ == '__main__':
    unittest.main()
