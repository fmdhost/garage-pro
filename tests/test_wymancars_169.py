"""wymancars (Story fixes, experimental, GitHub #709): the cars Wyman built that were sold or registered go back to his
scrapyard. Each is an objective of ScriptAmbientObjective: Flags 65 / State 3 and off the active list once it is gone,
Flags 0 / State 2 and on it while it stands in the yard. The order and time follow the saves Eryskio tested on a PS5."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import savedit
import storyfixes as F
import test_storyfixes as TS
import wymancars as W

TRANS, RIATA, MAMBA, KIT, DEVIANT = W.ORDER
YARD, GONE, NOW = (0, 2), (65, 3), 722546
BEFORE, AFTER, OTHER = W.BEFORE, 0x5c842689, 0xc2019d83


def section(cars, active=None, others=(OTHER, BEFORE, AFTER)):
    """ScriptAmbientObjective as the game writes it. cars: {id: (flags, state)}; one that is gone keeps its own time."""
    rows = [(o, NOW, 0, 2) for o in others] + [(c, NOW if x[1] == 2 else 700000, *x) for c, x in cars.items()]
    if active is None:
        yard = [c for c in W.ORDER if cars.get(c) == YARD]
        i = others.index(BEFORE) + 1 if BEFORE in others else len(others)
        active = [*others[:i], *yard, *others[i:]]
    r = ','.join('{"$0xe30a73b2":{"$data":"0x%08x"},"$0xa7840733":%d,"$0x4b621302":%d,"$0x53261866":%d}' % x for x in rows)
    a = ','.join('{"$0xe30a73b2":{"$data":"0x%08x"},"$0xbf79dde4":0}' % x for x in active)
    return ('{"$0x24d043f2":{"$0x86572177":{"$0x45a134ec":{"$0xf0bdb803":[],"$0xaf556d70":[%s],"$0x94a3467d":[%s]}}}}' % (r, a)).encode()


def save(cars, **kw):
    s = fl.Save(TS.save())
    return synth.container([(e[0], t) for e, t in zip(s.ents, s.secs)] + [(W.SEC, section(cars, **kw))])


def fix(b):
    return next((f for f in F.read(b)['fixes'] if f['key'] == W.KEY), None)


ALL = dict.fromkeys(W.ORDER, YARD)


class Read(unittest.TestCase):
    def test_names_what_is_gone_and_what_is_left(self):
        f = fix(save({**ALL, KIT: GONE, TRANS: GONE}))
        self.assertEqual((f['state'], f['canFix'], f['status']), ('stuck', True, 'reported'))
        self.assertEqual(f['gone'], ["'67 Transgressor", 'Kit Car'])
        self.assertEqual(f['inYard'], ["'70 Riata", "'64 Mamba GT", "'72 Deviant"])

    def test_other_states(self):
        for b, want in [(save(ALL), 'done'), (save({TRANS: YARD}), 'done'), (save({}), 'not_reached'),
                        (save({TRANS: (0, 0)}), 'unknown'), (save({TRANS: (64, 3)}), 'unknown'),
                        (save({TRANS: GONE, KIT: (1024, 2)}), 'unknown'),
                        (save({TRANS: GONE}, active=[OTHER, TRANS]), 'unknown'),          # gone, yet still listed
                        (save({TRANS: YARD}, active=[OTHER]), 'unknown')]:                 # in the yard, yet not listed
            with self.subTest(want=want):
                f = fix(b)
                self.assertEqual((f['state'], f['canFix']), (want, False))

    def test_a_save_without_the_section_has_no_entry(self):
        self.assertIsNone(fix(TS.save()))


class Apply(unittest.TestCase):
    def test_the_result_is_the_section_with_every_car_in_the_yard(self):
        whole = fl.Save(save(ALL)).text(W.SEC)
        for gone in ([TRANS], [KIT], [DEVIANT], [RIATA, MAMBA], [TRANS, KIT, DEVIANT], list(W.ORDER)):
            with self.subTest(gone=[W.CARS[c] for c in gone]):
                b = save({**ALL, **dict.fromkeys(gone, GONE)})
                nb, log = F.apply(b, {W.KEY: True})
                self.assertEqual(fl.Save(nb).text(W.SEC), whole)            # order and time as well
                self.assertEqual([x['cars'] for x in log], [[W.CARS[c] for c in W.ORDER if c in gone]])
                a, z = fl.Save(b), fl.Save(nb)
                self.assertEqual([e[0] for e, x, y in zip(a.ents, a.secs, z.secs) if x != y], [W.SEC])
                self.assertEqual(fix(nb)['state'], 'done')
                self.assertEqual(F.apply(nb, {W.KEY: True}), (nb, []))

    def test_only_cars_the_player_had_come_back(self):
        nb, _ = F.apply(save({TRANS: GONE, KIT: GONE}), {W.KEY: True})
        self.assertEqual(fix(nb)['inYard'], ["'67 Transgressor", 'Kit Car'])

    def test_without_the_entry_in_front_or_any_open_job(self):
        nb, _ = F.apply(save({TRANS: GONE, KIT: GONE}, others=(OTHER,)), {W.KEY: True})
        p = json.loads(fl.Save(nb).text(W.SEC))[W.SCRIPT][fl.key(W.SEC)][W.INNER]
        self.assertEqual([int(e[W.K_ID]['$data'], 16) for e in p[W.K_ACTIVE]], [OTHER, TRANS, KIT])
        nb, _ = F.apply(save({KIT: GONE}, others=(), active=[]), {W.KEY: True})
        row = json.loads(fl.Save(nb).text(W.SEC))[W.SCRIPT][fl.key(W.SEC)][W.INNER][W.K_ALL][0]
        self.assertEqual((row[W.K_TIME], row[W.K_FLAGS], row[W.K_STATE]), (700000, 0, 2))      # no open job: its own time

    def test_other_states_are_refused(self):
        for b, code in [(save({}), 'fix_not_applicable'), (save({TRANS: (0, 0)}), 'fix_not_applicable'), (TS.save(), 'layout_changed')]:
            with self.assertRaises(fl.FeatureError) as e:
                F.apply(b, {W.KEY: True})
            self.assertEqual(str(e.exception), code)

    def test_with_the_other_fixes_and_through_the_edit_engine(self):
        b = save({**ALL, KIT: GONE})
        nb, log = F.apply(b, {'raulCall': True, W.KEY: True})
        self.assertEqual([x['fix'] for x in log], [W.KEY, 'raulCall'])
        nb, log = savedit.apply(b, {'completion': {'storyFixes': {W.KEY: True}}})
        self.assertEqual(fix(nb)['state'], 'done')


class Page(unittest.TestCase):
    def test_it_is_not_announced_as_a_bug_in_the_save(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("f.canFix && f.key !== 'wymanCars'", js)
        self.assertIn("SF_EXP = ['mosesList', 'wymanCars']", js)


if __name__ == '__main__':
    unittest.main()
