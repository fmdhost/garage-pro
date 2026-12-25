# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #499 and #673 (Discord, heavily requested): restore Jason's Key Lento house once the story is finished.

safehouse.apply makes a finished save own the house, as the owner's own clean Chapter 1 saves on the development machine
do, and has the game draw it standing:
  1. ownership of property 0x85e736e9 (its parking container 0x29a5f3a0 / slot 0xbbaa729f and garage 0xb614395b),
     added through garage.apply's give machinery; and
  2. the estate entry 0x4fdf20e8 ("Jason's Keys House") in section e576e2f2, its flag 0x67d26872 switched 0 -> 1; and
  3. (1.69.0, #673) the content tags of the house before the fire, the chapter 5 step b1392fe7 finished and Dolores
     unblocked, only with The End of the Road's three completion records in the save.

Synthetic saves (nothing from a real save) cover the estate flip in isolation, the read-back gate that refuses a bad
write with nothing written, and the clean refusals. The owner's corpus saves, when present on this machine, cover the
full restore end to end and that a restored post-Chapter-1 save matches a genuine Chapter 1 owner's ownership and
estate state."""
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (adds engine/ to sys.path)
import featurelib as fl
import safehouse

ESTATE = 0x4fdf20e8
K_ELIST, K_EKEY, K_EFLAG, K_EOWNER = '$0xb75e2e50', '$key', '$0x67d26872', '$0x8c060170'

# the owner's own decrypted saves on the development machine (skipUnless: absent on a fresh clone)
POST = '/home/helm/projects/gta-6-save/backups/20261124-052755_session-20261124-052644/decrypted-original/sdimg_SAVEDATASARC0005/SARC0005'
STORY = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/sdimg_SAVEDATASARC0000/SARC0000'
CH1 = ('/home/helm/projects/gta-6-save/save-garage/data/consoles/C0151B94DE35/sessions/20261202-142816/dec/'
       'sdimg_SAVEDATASARC0007/SARC0007')


def estate_section(rows):
    """A synthetic e576e2f2 place-list section from [(key hash, flag, owner)]."""
    payload = {K_ELIST: [{K_EKEY: '0x%08x' % k, K_EFLAG: f, K_EOWNER: o} for k, f, o in rows]}
    return synth.code_section(safehouse.SEC_ESTATE, payload)


def save_with_estate(rows):
    return synth.container([(safehouse.SEC_ESTATE, estate_section(rows))])


class EstateFlip(unittest.TestCase):
    def test_switches_off_to_on_in_place(self):
        b = save_with_estate([(0x11111111, 1, 2), (ESTATE, 0, 1), (0x22222222, 0, 2)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertTrue(changed)
        self.assertEqual(safehouse._estate_row(fl.Save(out).text(safehouse.SEC_ESTATE))[0], 1)
        # only the house's flag changed: the other two rows are byte for byte the same
        d0 = fl.payload(fl.Save(b).text(safehouse.SEC_ESTATE), safehouse.SEC_ESTATE)[K_ELIST]
        d1 = fl.payload(fl.Save(out).text(safehouse.SEC_ESTATE), safehouse.SEC_ESTATE)[K_ELIST]
        self.assertEqual([r for r in d0 if r[K_EKEY] != '0x%08x' % ESTATE],
                         [r for r in d1 if r[K_EKEY] != '0x%08x' % ESTATE])
        self.assertEqual(len(out), len(b))                      # the flip is byte-length neutral

    def test_idempotent(self):
        b = save_with_estate([(ESTATE, 0, 1)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertTrue(changed)
        out2, changed2 = safehouse._switch_estate_on(out)
        self.assertFalse(changed2)
        self.assertEqual(out2, out)                             # the same edit twice gives the same bytes

    def test_already_on_is_noop(self):
        b = save_with_estate([(ESTATE, 1, 1)])
        out, changed = safehouse._switch_estate_on(b)
        self.assertFalse(changed)
        self.assertEqual(out, b)

    def test_missing_row_refused_nothing_written(self):
        b = save_with_estate([(0x11111111, 0, 2), (0x22222222, 1, 2)])
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'safehouse_not_restorable')

    def test_malformed_flag_refused_nothing_written(self):
        # a flag that is not 0 or 1 is an unexpected shape: refused, nothing written
        b = save_with_estate([(ESTATE, 2, 1)])
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'layout_changed')

    def test_bad_write_is_caught_by_readback(self):
        # if the write came out wrong, the read-back gate refuses it (verify_failed) and nothing is kept
        b = save_with_estate([(ESTATE, 0, 1)])

        def corrupt(self):
            good = synth.container([(safehouse.SEC_ESTATE, estate_section([(ESTATE, 0, 1)]))])
            return good                                         # "build" returns a save where the flag never changed
        with mock.patch.object(fl.Save, 'build', corrupt):
            with self.assertRaises(fl.FeatureError) as cm:
                safehouse._switch_estate_on(b)
        self.assertEqual(str(cm.exception), 'verify_failed')


class Refusals(unittest.TestCase):
    def test_experimental_required(self):
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), {})
        self.assertEqual(str(cm.exception), 'experimental_only')

    def test_bad_request_shape(self):
        for bad in ({'experimental': True, 'x': 1}, [], 'nope', {'experimental': False}):
            with self.assertRaises(fl.FeatureError):
                safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), bad)

    def test_wrong_shape_save_refused(self):
        # a save with no property_storage (nor the inventory section) cannot be restored, nothing written
        with self.assertRaises(fl.FeatureError) as cm:
            safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), {'experimental': True})
        self.assertEqual(str(cm.exception), 'safehouse_not_restorable')

    def test_junk_bytes_refused(self):
        with self.assertRaises(fl.FeatureError):
            safehouse.apply(b'not a save at all', {'experimental': True})


def tag(h, v=0):
    return {'$0x964561c1': {'$data': '0x%08x' % h}, '$0xc4a17a2d': v, '$0x75ccd129': 0}


def script_section(sec, payload):
    return json.dumps({'$0x24d043f2': {'$0x%08x' % sec: {'$0x45a134ec': payload}}}, separators=(',', ':')).encode()


STEP = 0xb1392fe7 - (1 << 32)
FINISHED = (0x98175b29, 0xb09393b7, 0xf09324e6, 0x292a4d8a, 0xd93496ca, 0x009dfbed)
END = (0x9530ab91, 0x96f9a142, 0x9fd04b65)


def world_save(tags=FINISHED, records=END, active=(STEP - 5, STEP, 7), finished=(-9, 12), blocked=(0xc30a2610, 0x56c6f22d, 0x071e37d1)):
    """The four sections part 3 reads, as the game writes them."""
    sp = safehouse.sp
    return synth.container([
        (sp.SEC_TAGS, synth.code_section(sp.SEC_TAGS, {sp.K_ACTIVE_TAGS: [tag(h) for h in tags]})),
        (sp.SEC_COMPLETION, script_section(sp.SEC_COMPLETION, {sp.K_RECORDS: [{sp.K_RECORD_ID: {'$data': '0x%08x' % h}} for h in records]})),
        (sp.SEC_FLOW, script_section(sp.SEC_FLOW, {'$0xb1c573d9': {
            '$0xaabfe8db': [{'$0xe30a73b2': i, '$0xfd24cf9c': 1, '$0x7c27f103': 0} for i in active],
            '$0xe528edb8': [{'$0xe30a73b2': i} for i in finished]}, '$0x34a340f1': {'v': 3}})),
        (safehouse.SEC_BLOCK, script_section(safehouse.SEC_BLOCK, {
            '$0x8bd0696d': [{'$0xe30a73b2': {'$data': '0x%08x' % h}, '$0x7b3860a4': 1} for h in blocked], '$0x4ffaec8e': []}))])


class HouseStanding(unittest.TestCase):
    """Part 3 (#673): the house drawn whole."""

    def lists(self, b):
        sp, s = safehouse.sp, fl.Save(b)
        act, done, _ = sp._flow(s)
        return sp._tag_ids(s), act, done, safehouse._blocked_list(s.text(safehouse.SEC_BLOCK))[2]

    def test_exactly_the_recipe(self):
        b = world_save()
        self.assertEqual(safehouse.house_state(b), 'burnt')
        out, plan = safehouse._rebuild(b)
        self.assertEqual(safehouse.house_state(out), 'standing')
        tags, act, done, blocked = self.lists(out)
        self.assertEqual(tags, [0x292a4d8a, 0xd93496ca, 0x009dfbed, 0xb580be59, 0x8ebfa702, 0x3aa9d384])
        self.assertEqual(act, [(STEP - 5) & fl.M32, 7])
        self.assertEqual(done, [0xb1392fe7, (-9) & fl.M32, 12])         # at its place, sorted by the signed id
        self.assertEqual(blocked, [0xc30a2610, 0x071e37d1])
        self.assertEqual(plan['tagsOut'], [0x98175b29, 0xb09393b7, 0xf09324e6])
        sp = safehouse.sp
        self.assertEqual(fl.Save(out).text(sp.SEC_COMPLETION), fl.Save(b).text(sp.SEC_COMPLETION))

    def test_twice_changes_nothing(self):
        out, _ = safehouse._rebuild(world_save())
        again, plan = safehouse._rebuild(out)
        self.assertEqual(again, out)
        self.assertFalse(any(plan.values()))

    def test_a_house_brought_back_by_hand_gets_only_what_is_missing(self):
        # a player who did the tags and left the chapter 5 step active: the game would put its tag back
        b = world_save(tags=(0x292a4d8a, 0xb580be59, 0x8ebfa702, 0x3aa9d384), blocked=(0xc30a2610,))
        out, plan = safehouse._rebuild(b)
        self.assertEqual(plan, {'tagsOut': [], 'tagsIn': [], 'step': True, 'dolores': False})
        self.assertEqual(self.lists(out)[0], self.lists(b)[0])

    def test_not_before_the_story_is_finished(self):
        self.assertEqual(safehouse.house_state(world_save(records=END[:2])), 'story')
        self.assertEqual(safehouse.house_state(world_save(records=())), 'story')
        self.assertEqual(safehouse.house_state(world_save(tags=(0x01612dbb, 0xb580be59), records=())), 'chapter1')
        with mock.patch.object(safehouse, '_has_property_storage', lambda b: True), \
                mock.patch.object(safehouse, '_estate_row', lambda t: (0, (0, 1))), \
                mock.patch.object(fl.Save, 'text', lambda s, sec, _t=fl.Save.text: b'' if sec == safehouse.SEC_ESTATE else _t(s, sec)):
            with self.assertRaises(fl.FeatureError) as e:
                safehouse.apply(world_save(records=END[:2]), {'experimental': True})
        self.assertEqual(str(e.exception), 'safehouse_story_not_finished')

    def test_lists_of_another_shape_are_refused(self):
        for bad in (world_save(tags=FINISHED + (0x98175b29,)),                  # a tag twice
                    world_save(finished=(STEP, 12)),                            # the step active and finished
                    world_save(blocked=(0x56c6f22d, 0x56c6f22d))):
            self.assertEqual(safehouse.house_state(bad), 'unknown')
            with self.assertRaises(fl.FeatureError) as e:
                safehouse._rebuild(bad)
            self.assertEqual(str(e.exception), 'safehouse_layout')
        self.assertEqual(safehouse.house_state(b'not a save'), 'unknown')
        with self.assertRaises(fl.FeatureError) as e:                           # a step out of order: no sorted place for ours
            safehouse._rebuild(world_save(finished=(12, -9)))
        self.assertEqual(str(e.exception), 'safehouse_layout')

    def test_the_chapter_still_reads_5(self):
        # the Missions and Completion pages read the chapter from the tag part 3 takes out
        b = world_save()
        out, _ = safehouse._rebuild(b)
        self.assertEqual(safehouse.sp.chapter(fl.Save(b)), (5, 4))
        self.assertEqual(safehouse.sp.chapter(fl.Save(out)), (5, 4))


class Page(unittest.TestCase):
    """The button: Garages and properties, only with Experimental on."""
    APP = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')

    def test_the_button_waits_for_the_switch_and_a_finished_story(self):
        i = self.APP.index('  function gaHouseHTML(s) {')
        fn = self.APP[i:self.APP.index('\n  }\n', i)]
        self.assertIn("${exp ? '' : 'disabled'}", fn)
        self.assertIn("${offer ? `<div class=\"row\"><button", fn)
        i = self.APP.index("if (a === 'ga-house') {")
        self.assertIn('else if (gaExpOn(S.slot) && gaHouseOffer(S.slot))', self.APP[i:i + 600])
        off = self.APP[self.APP.index('  function gaExpOff(file) {'):]
        self.assertIn('delete draftOf(file).restoreSafehouse;', off[:off.index('\n  }\n')])

    def test_the_other_homes_match_the_engine(self):
        i = self.APP.index('  const GA_HOMES = [')
        line = self.APP[i:self.APP.index('\n', i)]
        for home, h in safehouse.HOMES.items():
            self.assertIn("['%s', '%08x', '%s" % (home, h['property'], h['name']), line)
        self.assertEqual(line.count("['"), len(safehouse.HOMES))
        self.assertIn('|| el.dataset.gaHome !== undefined ||', self.APP)      # the boxes reach the garage's change handler

    def test_every_refusal_has_its_words(self):
        for code in ('not_restorable', 'story_not_finished', 'layout'):
            self.assertIn('    save_safehouse_%s: ' % code, self.APP)


class ReadSynthetic(unittest.TestCase):
    def test_read_reports_estate_and_shape(self):
        r = safehouse.read(save_with_estate([(ESTATE, 1, 1)]))
        self.assertTrue(r['estateOn'])
        self.assertFalse(r['owned'])                            # no property_storage in the synthetic save
        self.assertFalse(r['restorable'])                       # wrong shape to restore (no property_storage)


class OtherHomes(unittest.TestCase):
    """The motel, Bayside and the Y Hotel (sloth_00787's recipe): the tags and the place in Discovery."""

    def save(self, tags, places=(0x4fdf20e8,)):
        sp = safehouse.sp
        return synth.container([
            (sp.SEC_TAGS, synth.code_section(sp.SEC_TAGS, {sp.K_ACTIVE_TAGS: [tag(h) for h in tags]})),
            (safehouse.SEC_DISC, synth.code_section(safehouse.SEC_DISC, {
                safehouse.K_DISCOVERED: [{'$data': '0x%08x' % h} for h in places], '$0x713b0597': []}))])

    def test_exactly_the_tags(self):
        for home, h in safehouse.HOMES.items():
            with self.subTest(home=home):
                b = self.save((0x292a4d8a,) + h['out'] + (0x0a60b3b1,))
                out, plan = safehouse._open_home(b, home)
                s = fl.Save(out)
                self.assertEqual(safehouse.sp._tag_ids(s), [0x292a4d8a, 0x0a60b3b1] + list(h['in']))
                self.assertEqual(safehouse._discovered(s.text(safehouse.SEC_DISC))[2], [0x4fdf20e8, h['place']])
                self.assertEqual(plan, {'tagsOut': list(h['out']), 'tagsIn': list(h['in']), 'place': True})
                again, plan = safehouse._open_home(out, home)
                self.assertEqual(again, out)
                self.assertFalse(any(plan.values()))

    def test_no_home_undoes_another(self):
        out = [x for h in safehouse.HOMES.values() for x in h['out']] + list(safehouse.TAGS_OUT)
        into = [x for h in safehouse.HOMES.values() for x in h['in']] + list(safehouse.TAGS_IN)
        self.assertFalse(set(out) & set(into))
        self.assertEqual(len(out), len(set(out)))
        self.assertIn(0x35c1167e, safehouse.TAGS_OUT)           # the Chapter 3 tag shuts the motel and burns the house

    def test_refused(self):
        for bad in ('motel', ['motel', 'motel'], ['penthouse'], [1], None):
            with self.assertRaises(fl.FeatureError) as e:
                safehouse.apply(save_with_estate([(ESTATE, 0, 1)]), {'experimental': True, 'homes': bad})
            self.assertEqual(str(e.exception), 'bad_request')
        with self.assertRaises(fl.FeatureError) as e:           # a tag twice: not the way the game writes the list
            safehouse._open_home(self.save((0x6438779e, 0x6438779e)), 'yhotel')
        self.assertEqual(str(e.exception), 'safehouse_layout')


@unittest.skipUnless(os.path.exists(POST), 'owner corpus save absent')
class ReferenceSaves(unittest.TestCase):
    def setUp(self):
        with open(POST, 'rb') as fh:
            self.post = fh.read()

    def test_restore_owns_property_and_switches_estate_on(self):
        shut = {'motel': 'shut', 'bayside': 'shut', 'yhotel': 'shut'}
        self.assertEqual(safehouse.read(self.post), {'owned': False, 'estateOn': False, 'house': 'burnt',
                                                     'restorable': True, 'alreadyRestored': False, 'homes': shut})
        out, log = safehouse.apply(self.post, {'experimental': True})
        self.assertEqual(safehouse.read(out), {'owned': True, 'estateOn': True, 'house': 'standing',
                                               'restorable': True, 'alreadyRestored': True, 'homes': shut})
        # the give reports the property, the estate switch and the house, and says what stays wrong
        steps = [x['step'] for x in log]
        self.assertIn('estate', steps)
        self.assertIn('note', steps)
        self.assertIn('house', steps)
        self.assertTrue(any('roof' in x['label'] for x in log))

    def test_only_the_five_sections_change(self):
        out, _ = safehouse.apply(self.post, {'experimental': True})
        a, b = fl.Save(self.post), fl.Save(out)
        self.assertEqual({e[0] for e, x, y in zip(a.ents, a.secs, b.secs) if x != y},
                         {safehouse.SEC_INV, safehouse.SEC_ESTATE, safehouse.sp.SEC_TAGS, safehouse.sp.SEC_FLOW, safehouse.SEC_BLOCK})

    def test_the_other_pages_read_the_same_story(self):
        import missions
        import sidemissions
        import socialposts
        import storyfixes
        out, _ = safehouse.apply(self.post, {'experimental': True})
        for m in (missions, sidemissions, socialposts, storyfixes):
            with self.subTest(m=m.__name__):
                self.assertEqual(m.read(out), m.read(self.post))

    @unittest.skipUnless(os.path.exists(STORY), 'unfinished save absent')
    def test_a_story_under_way_is_refused(self):
        with open(STORY, 'rb') as fh:
            b = fh.read()
        self.assertEqual((safehouse.read(b)['house'], safehouse.read(b)['restorable']), ('story', False))
        with self.assertRaises(fl.FeatureError) as e:
            safehouse.apply(b, {'experimental': True})
        self.assertEqual(str(e.exception), 'safehouse_story_not_finished')

    def test_all_four_homes(self):
        import garage
        every = list(safehouse.HOMES)
        out, log = safehouse.apply(self.post, {'experimental': True, 'homes': every})
        self.assertEqual(safehouse.read(out)['homes'], dict.fromkeys(every, 'open'))
        self.assertTrue(safehouse.read(out)['alreadyRestored'])
        self.assertEqual([x['home'] for x in log if x['step'] == 'home'], every)
        self.assertIsNone(garage.read(out)['problem'])
        self.assertEqual(safehouse.apply(out, {'experimental': True, 'homes': every}), (out, []))
        # Jason's house first and the others in a later edit give the same save
        one, _ = safehouse.apply(self.post, {'experimental': True})
        self.assertEqual(safehouse.apply(one, {'experimental': True, 'homes': every})[0], out)
        a, b = fl.Save(self.post), fl.Save(out)
        self.assertEqual({e[0] for e, x, y in zip(a.ents, a.secs, b.secs) if x != y},
                         {safehouse.SEC_INV, safehouse.SEC_ESTATE, safehouse.SEC_DISC, safehouse.sp.SEC_TAGS, safehouse.sp.SEC_FLOW,
                          safehouse.SEC_BLOCK})

    def test_the_other_pages_read_the_same_story_with_all_homes(self):
        import missions
        import sidemissions
        import socialposts
        import storyfixes
        out, _ = safehouse.apply(self.post, {'experimental': True, 'homes': list(safehouse.HOMES)})
        for m in (missions, sidemissions, socialposts, storyfixes):
            with self.subTest(m=m.__name__):
                self.assertEqual(m.read(out), m.read(self.post))

    def test_no_corruption_round_trip_and_problem_none(self):
        import garage
        out, _ = safehouse.apply(self.post, {'experimental': True})
        self.assertIsNone(garage.read(out)['problem'])          # read() sees a clean save after the restore
        self.assertEqual(fl.Save(out).build(), out)             # round-trip stable

    def test_idempotent_on_reference(self):
        out, _ = safehouse.apply(self.post, {'experimental': True})
        out2, log2 = safehouse.apply(out, {'experimental': True})
        self.assertEqual(log2, [])
        self.assertEqual(out2, out)

    @unittest.skipUnless(os.path.exists(CH1), 'genuine Chapter 1 owner save absent')
    def test_matches_genuine_chapter1_state(self):
        with open(CH1, 'rb') as fh:
            ch1 = fh.read()
        self.assertEqual(safehouse.read(ch1)['owned'], True)
        self.assertEqual(safehouse.estate_on(ch1), True)        # a genuine Chapter 1 owner has the estate on (flag 1)
        out, _ = safehouse.apply(self.post, {'experimental': True})
        # restored post-Chapter-1 save reaches the same ownership + estate state the genuine Chapter 1 save holds
        self.assertEqual(safehouse.read(out)['owned'], safehouse.read(ch1)['owned'])
        self.assertEqual(safehouse.estate_on(out), safehouse.estate_on(ch1))
        # a genuine Chapter 1 save is already restored: applying is a clean no-op
        o, log = safehouse.apply(ch1, {'experimental': True})
        self.assertEqual(log, [])
        self.assertEqual(o, ch1)


if __name__ == '__main__':
    unittest.main()
