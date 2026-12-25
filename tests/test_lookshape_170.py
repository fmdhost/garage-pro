# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A look together with a body code (charlooks.look_shape, 1.69.1): the edit written twice changes nothing.

ocean731 on Discord (1.69.0): "save_verify_failed, jason, preset (again: records)" on pasting a body code. body_shape puts
the sliders before the hair and beard, reskin puts a look's body where the first body kit is: with a look whose body
came after the beard the second write moved the body, and the read-back refused the save. 46 of Jason's 857 looks did on
two real saves, and about a quarter on the plain record below."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'engine'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import charlooks as L                 # noqa: E402
import featurelib as fl               # noqa: E402
import test_charlooks_157 as CL       # noqa: E402

PICK = {s['id']: (s['opts'][-1][1] if i % 3 else '') for i, s in enumerate(L.SLIDERS)}


def looks(who):
    for p in L.PRESETS.values():
        if p['who'] == who and not L.recipe_of(p) and not p.get('rawworn'):
            yield p, [g for g in L.GROUPS if p.get(g)]


class LookAndBodyCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = CL.save()
        t = fl.Save(cls.save).text(L.LOOKS)
        cls.kits = {w: L.records(t, w)[0][2] for w in ('lucia', 'jason')}

    def test_the_second_write_changes_nothing(self):
        for who, kits in self.kits.items():
            for p, parts in looks(who):
                new = L.look_shape(who, kits, p, parts, PICK)
                self.assertEqual(L.look_shape(who, new, p, parts, PICK), new, p['id'])

    def test_only_the_order_and_only_where_it_was_refused(self):
        changed = 0
        for who, kits in self.kits.items():
            for p, parts in looks(who):
                def once(x):
                    return L.body_shape(who, L.reskin(who, x, p, parts), PICK)
                old, new = once(kits), L.look_shape(who, kits, p, parts, PICK)
                self.assertEqual(sorted(new), sorted(old), p['id'])          # the same kits
                if once(old) == old:
                    self.assertEqual(new, old, p['id'])                      # what was written before stays as it was
                else:
                    changed += 1
        self.assertGreater(changed, 0)                                       # the record does show the fault

    def test_without_sliders_a_look_is_as_before(self):
        for who, kits in self.kits.items():
            for p, parts in looks(who):
                self.assertEqual(L.look_shape(who, kits, p, parts, None), L.reskin(who, kits, p, parts), p['id'])

    def test_whole_save(self):
        """Through apply(), read-back included, for a few looks that were refused."""
        done = 0
        for p, parts in looks('jason'):
            old = L.body_shape('jason', L.reskin('jason', self.kits['jason'], p, parts), PICK)
            if L.body_shape('jason', L.reskin('jason', old, p, parts), PICK) == old:
                continue
            out, log = L.apply(self.save, {'experimental': True, 'jason': {'preset': p['id'], 'parts': parts, 'shape': PICK}})
            self.assertNotEqual(out, self.save)
            self.assertEqual(log[0]['look'], p['id'])
            done += 1
            if done == 4:
                break
        self.assertEqual(done, 4)


if __name__ == '__main__':
    unittest.main()
