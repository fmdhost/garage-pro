"""moseslist (Story fixes, experimental, GitHub #699): closes Moses' car list (objective 1ed7de6f to Flags 0 / State 0, off
the active list) only when all seven of his jobs are over, delivered or failed, and the list is still open. Every other
objective, its time and every other section stay as they were; every other state is refused."""
import json
import os
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import moseslist as M
import savedit
import storyfixes as F
import test_storyfixes as TS

DONE, FAILED, OPEN = (1093, 3), (70, 0), (0, 2)
OTHER = 0xc2019d83


def ao_section(jobs, lst=(1024, 2), when=176792, active=None):
    """ScriptAmbientObjective as the game writes it. jobs: [(flags, state)] for M.JOBS, None = absent."""
    rows = [(OTHER, 176792, 1024, 2)] + [(j, 57000 + n, *x) for n, (j, x) in enumerate(zip(M.JOBS, jobs)) if x]
    if lst:
        rows.insert(4, (M.LIST, when, *lst))
    act = [OTHER] + ([M.LIST] if lst == (1024, 2) else []) if active is None else active
    r = ','.join('{"$0xe30a73b2":{"$data":"0x%08x"},"$0xa7840733":%d,"$0x4b621302":%d,"$0x53261866":%d}' % x for x in rows)
    a = ','.join('{"$0xe30a73b2":{"$data":"0x%08x"},"$0xbf79dde4":0}' % x for x in act)
    return ('{"$0x24d043f2":{"$0x86572177":{"$0x45a134ec":{"$0xf0bdb803":[],"$0xaf556d70":[%s],"$0x94a3467d":[%s]}}}}' % (r, a)).encode()


def save(jobs=(DONE, FAILED) + (DONE,) * 5, **kw):
    s = fl.Save(TS.save())
    secs = [(e[0], t) for e, t in zip(s.ents, s.secs)] + [(M.SEC, ao_section(jobs, **kw))]
    return synth.container(secs)


def fix(b):
    return next((f for f in F.read(b)['fixes'] if f['key'] == M.KEY), None)


def doc(b):
    return json.loads(fl.Save(b).text(M.SEC))[M.SCRIPT][fl.key(M.SEC)][M.INNER]


class Read(unittest.TestCase):
    def test_stuck(self):
        f = fix(save())
        self.assertEqual((f['state'], f['canFix'], f['status'], f['jobs'], f['jobsOver'], f['jobsFailed']),
                         ('stuck', True, 'experimental', 7, 7, 1))

    def test_states(self):
        seven = (DONE,) * 7
        for kw, want in [
                (dict(jobs=seven, lst=(0, 0)), 'done'),
                (dict(jobs=(DONE, (1094, 0)) + (DONE,) * 3 + ((4166, 0), DONE), lst=(0, 0)), 'done'),   # failed jobs, closed
                (dict(jobs=(DONE, OPEN, OPEN, None, None, None, None)), 'running'),
                (dict(jobs=(DONE,) * 6 + (OPEN,)), 'running'),
                (dict(jobs=(DONE,) * 6 + (None,)), 'running'),
                (dict(jobs=seven, when=57007), 'running'),                    # the last job ended a second ago
                (dict(jobs=(None,) * 7, lst=None), 'not_reached'),
                (dict(jobs=seven, lst=None), 'unknown'),
                (dict(jobs=seven, active=[OTHER]), 'unknown'),                # open, but not on the active list
                (dict(jobs=seven, active=[M.LIST, M.LIST]), 'unknown'),
                (dict(jobs=seven, lst=(1025, 2)), 'unknown')]:
            with self.subTest(kw=kw):
                f = fix(save(**kw))
                self.assertEqual((f['state'], f['canFix']), (want, False))

    def test_a_save_without_the_section_has_no_entry(self):
        self.assertEqual([f['key'] for f in F.read(TS.save())['fixes']], ['raulCall'])


class Apply(unittest.TestCase):
    def test_closes_the_list_and_nothing_else(self):
        for active in ([OTHER, M.LIST], [M.LIST, OTHER], [M.LIST]):
            with self.subTest(active=active):
                b = save(active=active)
                nb, log = F.apply(b, {M.KEY: True})
                self.assertEqual([(x['fix'], x['from'], x['to'], x['jobsFailed']) for x in log], [(M.KEY, 'open', 'closed', 1)])
                want = doc(b)
                want[M.K_ACTIVE] = [e for e in want[M.K_ACTIVE] if int(e[M.K_ID]['$data'], 16) != M.LIST]
                row = next(e for e in want[M.K_ALL] if int(e[M.K_ID]['$data'], 16) == M.LIST)
                row[M.K_FLAGS] = row[M.K_STATE] = 0
                self.assertEqual(doc(nb), want)
                self.assertEqual(row[M.K_TIME], 176792)                        # the time stays
                a, z = fl.Save(b), fl.Save(nb)
                self.assertEqual([e[0] for e, x, y in zip(a.ents, a.secs, z.secs) if x != y], [M.SEC])
                self.assertEqual(fix(nb)['state'], 'done')
                self.assertEqual(F.apply(nb, {M.KEY: True}), (nb, []))

    def test_other_states_are_refused(self):
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(save(jobs=(DONE,) * 6 + (OPEN,)), {M.KEY: True})
        self.assertEqual((str(e.exception), e.exception.detail), ('fix_not_applicable', 'running'))
        with self.assertRaises(fl.FeatureError) as e:
            F.apply(TS.save(), {M.KEY: True})
        self.assertEqual(str(e.exception), 'layout_changed')

    def test_both_fixes_together(self):
        nb, log = F.apply(save(), {'raulCall': True, M.KEY: True})
        self.assertEqual([x['fix'] for x in log], [M.KEY, 'raulCall'])
        self.assertEqual([f['state'] for f in F.read(nb)['fixes'] if f['key'] != 'wymanCars'], ['armed', 'done'])

    def test_through_the_edit_engine(self):
        nb, log = savedit.apply(save(), {'completion': {'storyFixes': {M.KEY: True}}})
        self.assertEqual(fix(nb)['state'], 'done')


class Page(unittest.TestCase):
    def test_the_switch_waits_for_experimental(self):
        js = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("SF_EXP.includes(f.key) && !compExpOn(s.file) && !picked", js)
        self.assertIn("SF_EXP = ['mosesList', 'wymanCars']", js)
        self.assertIn('SF_EXP.forEach(k => delete sfx[k])', js)                              # and goes when Experimental is turned off


if __name__ == '__main__':
    unittest.main()
