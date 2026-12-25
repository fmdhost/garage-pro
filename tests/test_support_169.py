# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub support finds of 23 December 2026 (1.69.0): Remove body armour with the vest's other versions (#778), a PS5's ID
in a repr()'s doubled backslashes, and a data folder's name taken by something that is no folder (#678)."""
import errno
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine on sys.path)
import app
import featurelib as fl
import items
import money as M
import player as P
import test_remove_armour as RA

MORE = {'lucia': 0x508238b1, 'jason': 0x2a434c52}


class Vests(unittest.TestCase):
    def test_the_names(self):
        self.assertTrue({0x2a434c52, 0xa51741f8, 0x92501c6a, 0x03fc7fc1, 0x508238b1, 0x662b6403, 0xf80507b8, 0x05b3a315} <= items.VEST_ROWS)
        self.assertEqual(items.VEST_ROWS, items.VEST_GARMENTS | {v for vs in P.VESTS.values() for v in vs})
        self.assertFalse(any('%08x' % v in ('2a434c52', 'a51741f8') for v in items.OWNER_ONLY))    # the Wardrobe never offers them

    @unittest.skipUnless(RA.HAVE, "the owner's game-written saves are not on this computer")
    def test_they_come_out_with_the_rest(self):
        b = RA._load(RA.WORN)
        for who, new in MORE.items():       # one of the known vests becomes the other version, as the reporter's save has it
            for form in (P.VEST[who], P.VEST[who] - (1 << 32)):
                s = fl.Save(b)
                t = s.text(M.SEC_INV)
                as_int = new if form >= 0 else new - (1 << 32) if new >= 1 << 31 else new
                if b'%d' % form in t:
                    n = t.replace(b'%d' % form, b'%d' % as_int)
                    st = items.vest_status(n)
                    self.assertNotIn('problem', st[who], st)
                    self.assertGreater(st[who]['vests'], 0)
                    out, did = items.remove_vests(n, [who])
                    self.assertEqual(items.vest_status(out)[who]['vests'], 0)
                    self.assertEqual(did[who]['vests'], st[who]['vests'])
                    break
            else:
                self.fail(who)


class Details(unittest.TestCase):
    def test_a_console_id_is_hidden_in_every_spelling(self):
        for sep in ('/', '\\', '\\\\'):
            s = app.scrub('x consoles%sB40AD8B159B3%spairing' % (sep, sep))
            self.assertNotIn('B40AD8B159B3', s)
            self.assertIn('consoles%s<console>' % sep, s)

    def test_a_folder_name_taken_is_a_data_folder_problem(self):
        name = os.path.join(str(app.DATA), 'consoles', '02AABBCCDDEE')
        self.assertEqual(app.os_error_kind(FileExistsError(errno.EEXIST, 'File exists', name)), 'data_folder_denied')
        self.assertIsNone(app.os_error_kind(FileExistsError(errno.EEXIST, 'File exists', '/somewhere/else')))


if __name__ == '__main__':
    unittest.main()
