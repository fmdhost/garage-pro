"""Add by item code paste tolerance (1.68.0). Discord/GitHub reports of a pasted hash doing nothing: people copy a
code with the 0x prefix, with quotes or a trailing comma around it, with a space in the middle, or they copy only
part of it. itemcode.parse now trims that stray punctuation and an optional 0x, accepts the result when it comes to
eight hex digits, and when the hex is the wrong length raises 'incomplete_code' (so the page can say the code looks
incomplete) instead of the generic 'bad_code'. A real internal name still hashes as before, and genuine nonsense is
still 'bad_code'. Display only: parse reads no save and writes nothing."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import itemcode

HASH = int('0db60faf', 16)


class Parse(unittest.TestCase):
    def test_plain_and_0x(self):
        for c in ('0x0DB60FAF', '0db60faf', '0X0db60faf'):
            self.assertEqual(itemcode.parse(c), (HASH, None), c)

    def test_stray_characters_trimmed(self):
        """A paste with wrappers or a space in the middle still resolves to the same 8-hex hash."""
        for c in ('  0x0DB60FAF  ', '"0DB60FAF"', "'0db60faf'", '0DB60FAF,', '#0DB60FAF',
                  '0DB6 0FAF', '0x0DB6-0FAF', '(0db60faf)', '0DB6.0FAF', '0db6_0faf'):
            with self.subTest(c):
                self.assertEqual(itemcode.parse(c), (HASH, None))

    def test_wrong_length_is_incomplete(self):
        """Too short or too long for an 8-hex code: a clear incomplete_code, not a silent bad_code."""
        for c in ('0DB60FA', '0db60', '0DB60FAFF', '0x0DB60FAF0DB60FAF', '0x0DB6 0FA'):
            with self.subTest(c):
                with self.assertRaises(fl.FeatureError) as cm:
                    itemcode.parse(c)
                self.assertEqual(str(cm.exception), 'incomplete_code')

    def test_internal_name_unchanged(self):
        """A real internal name still hashes as a name, not mistaken for a hash."""
        h, n = itemcode.parse('garment_s01_hatcowboy_mr1_001_001')
        self.assertEqual(n, 'garment_s01_hatcowboy_mr1_001_001')
        self.assertEqual(h, fl.joaat(n))

    def test_nonsense_is_bad_code(self):
        for c in ('', '   ', 'not a code at all', 'my-item', 'hello world'):
            with self.subTest(c):
                with self.assertRaises(fl.FeatureError) as cm:
                    itemcode.parse(c)
                self.assertEqual(str(cm.exception), 'bad_code')

    def test_non_string(self):
        with self.assertRaises(fl.FeatureError):
            itemcode.parse(None)

    def test_lookup_round_trip(self):
        """A stray-character paste reaches lookup and resolves to the same item a clean paste does."""
        self.assertEqual(itemcode.lookup('  0x0DB60FAF ')['hash'], itemcode.lookup('0db60faf')['hash'])


if __name__ == '__main__':
    unittest.main()
