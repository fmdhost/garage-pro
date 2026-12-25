"""Jason's fursuit in any colours (engine/fursuit.py, experimental). The saves are synthetic (test_mandysave_157's shapes,
with clothes on Jason and marked worn in his wardrobe). What is checked: the suit is worn with one drawing entry per piece
holding the chosen palette rows, every other entry of the save stays as it was, a second edit changes only colours, the
same edit again changes nothing, the refusals, the saved outfit slot, and the real Save edits path."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import equip
import featurelib as fl
import fursuit as F
import items
import money
import outfiteditor
import savedit
import test_mandysave_157 as M
import test_outfits as T

BASE, HAT, PROP = 0x44e21c90, M.HAT, M.PROP
FOX = {'body': {'rows': [57, 0, 6]}, 'head': {'kit': F.ZONED, 'rows': [57, 6, 49]}, 'hands': {'rows': [57, 6, 0]}, 'feet': {'rows': [0, 6, 57]},
       'tail': {'rows': [57, 6]}}


def clothing(n=3):
    """The first n catalogue garments of Jason's, each at a wardrobe place of its own."""
    out, at = [], set()
    for g, e in sorted(items.ITEMS.items()):
        if e['k'] == 'clothing' and items.WHO_CODE['jason'] in e['c'] and e['s'] not in at:
            out.append('%08x' % g)
            at.add(e['s'])
        if len(out) == n:
            return out


WEAR = clothing()
SKIN = L.OWN_LOOK['jason']['hair'][0]


def save(zone=(HAT,), ptr=M.WORN, more=(), extra_kits=()):
    jl = [(int(k, 16), BASE) for g in ('face', 'hair', 'body') for k in L.OWN_LOOK['jason'][g]]
    worn = [(int(k, 16), BASE) for k in WEAR + [SKIN] + list(extra_kits)]
    app = M.appearance({M.LOOK: (M.her_look(), 0, 0)}, {M.LOOK: (jl, 0, 0), M.WORN: (worn, 0, 0)}, ptr, M.cache(zone) + list(more))
    s = fl.Save(T.save(app=app, jason_owned=WEAR))
    s.set_text(money.SEC_INV, F.npcdress._flag_rows(s.text(money.SEC_INV), 'jason', {int(k, 16): True for k in WEAR})[0])
    return money.repad(s.build())


def edit(parts=None, **c):
    return {'experimental': True, 'jason': {'parts': FOX if parts is None else parts, **c}}


def state(b, who='jason'):
    return L.worn_state(fl.Save(b).text(L.LOOKS), who)


def entries(b):
    return {L._kitid(e): e for e in state(b)['cache'][1]}


def marks(b):
    return {'%08x' % i: f for i, _s, f in equip._wardrobes(fl.Save(b).text(money.SEC_INV))['jason'][1]}


class Data(unittest.TestCase):
    def test_entries(self):
        for k, e in F.ENTRIES.items():
            self.assertEqual(L._kitid(e), k)
            self.assertEqual(list(json.loads(e)), list(json.loads(L.EMPTY_ENTRY)))

    def test_states_are_the_pieces_own(self):
        """Every state the suit can be written in is one its entry can draw."""
        have = {k: {x['$0x3eaddcd7']['$data'][2:] for x in json.loads(e)['$0xebacf18c']} for k, e in F.ENTRIES.items()}
        for part, k in F.KIT.items():
            self.assertIn(F.STATE.get(part, F.BASE), have[k])
        for k in F.HEADS:
            self.assertEqual(set(F.HEAD_STATES), have[k])

    def test_pieces_are_the_games_mascot(self):
        self.assertEqual({(k, F.STATE.get(p, F.BASE)) for p, k in F.KIT.items()}, set(map(tuple, next(
            o for o in outfiteditor.D.OUTFITS if o['id'] == 'j-9dc7a0b3')['kits'])))


class Write(unittest.TestCase):
    def test_wear(self):
        b = save()
        self.assertEqual(marks(b), dict.fromkeys(WEAR, True))
        out, log = F.apply(b, edit())
        st = state(out)
        self.assertEqual([k for k, _ in st['kits'][1]], [F.ZONED, 'ecd49679', '6df7e091', '37d14207', '918a3c27', SKIN])
        e = entries(out)
        self.assertEqual(F.colour_of(e['6df7e091']), (F.PALETTE, (57, 0, 6)))
        self.assertEqual(F.colour_of(e[F.ZONED]), (F.PALETTE, (57, 6, 49)))
        self.assertEqual(F.colour_of(e['ecd49679']), (F.PALETTE, (57, 6, 0)))
        self.assertEqual(F.colour_of(e['918a3c27']), (F.PALETTE, (57, 6, 0)))
        old, new = state(b)['cache'][1], st['cache'][1]
        self.assertEqual(len(new), len(old))
        self.assertEqual(new[:L.CACHE_A] + [new[12], new[22]], old[:L.CACHE_A] + [old[12], old[22]])
        self.assertFalse(any(marks(out).values()))
        for k in ('kits', 'cache'):
            self.assertEqual(state(out, 'lucia')[k][1], state(b, 'lucia')[k][1])
        self.assertEqual((log[0]['off'], log[0]['flags']), (WEAR, len(WEAR)))
        self.assertEqual(F.apply(out, edit()), (out, []))

    def test_painted_heads_take_one_tint(self):
        for kit in ('c69879c5', 'b6f2da7a'):
            out, _ = F.apply(save(), edit({**FOX, 'head': {'kit': kit, 'state': '773228e0', 'rows': [74]}}))
            self.assertEqual(F.read(out)['parts']['head'], {'kit': kit, 'state': '773228e0', 'rows': [74]})
            self.assertEqual(F.colour_of(entries(out)[kit]), (F.PALETTE, (74, 255, 255)))
            back, _ = F.apply(out, edit({**FOX, 'head': {'kit': kit}}))                  # and the game's own paint again
            self.assertEqual(F.colour_of(entries(back)[kit]), ('fcef23e3', (255, 255, 255)))

    def test_chase_pieces_are_refused(self):
        """His suit, paws and tail are never written, on any platform and in a saved outfit slot too; his head is."""
        slot = '%08x' % sorted(outfiteditor.O.OUTFIT_SLOTS)[0]
        self.assertEqual(F.NOT_SHOWN, {'body': '408405aa', 'hands': '31e1a092', 'tail': '7fe398da'})
        for part, kit in F.NOT_SHOWN.items():
            for more in ({}, {'slot': slot}):
                with self.subTest(part=part, more=more), self.assertRaises(fl.FeatureError) as x:
                    F.apply(save(), edit({**FOX, part: {'kit': kit}}, **more))
                self.assertEqual(str(x.exception), 'not_shown')
        self.assertIn('c69879c5', entries(F.apply(save(), edit({**FOX, 'head': {'kit': 'c69879c5'}}))[0]))

    def test_chase_pieces_come_off(self):
        """A save that has them on (from another part of the app): the Mascot pieces take their place."""
        b = save(extra_kits=F.NOT_SHOWN.values())
        self.assertEqual(F.read(b), {'on': True, 'problem': None, 'parts': {}})
        out, _ = F.apply(b, edit())
        self.assertFalse(set(F.NOT_SHOWN.values()) & {k for k, _ in state(out)['kits'][1]})
        self.assertEqual(F.apply(out, edit()), (out, []))

    def test_read(self):
        b = save()
        self.assertEqual(F.read(b), {'on': True, 'problem': None, 'parts': {}})
        r = F.read(F.apply(b, edit({**FOX, 'head': {'kit': 'c69879c5', 'state': '04400361'}}))[0])
        self.assertEqual(r['parts']['head'], {'kit': 'c69879c5', 'state': '04400361', 'rows': None})
        self.assertEqual({p: x['rows'] for p, x in r['parts'].items() if p != 'head'},
                         {p: x['rows'] for p, x in FOX.items() if p != 'head'})

    def test_stock_colours(self):
        out, _ = F.apply(save(), edit({p: {} for p in F.KIT}))
        e = entries(out)
        for k in F.KIT.values():
            self.assertEqual(e[k], F.ENTRIES[k])

    def test_recolour_and_other_head(self):
        """A second edit: the worn suit's entries keep their place and change only their colours; the other head takes
        the first one's place."""
        one, _ = F.apply(save(), edit())
        two, _ = F.apply(one, edit({'body': {'rows': [1, 2, 3]}, 'head': {'kit': 'c69879c5'}}))
        self.assertEqual([k for k, _ in state(two)['kits'][1]], ['c69879c5', '6df7e091', SKIN])
        a, b = ([L._kitid(e) for e in state(x)['cache'][1]] for x in (one, two))
        self.assertEqual(a.index('6df7e091'), b.index('6df7e091'))
        self.assertEqual(F.colour_of(entries(two)['6df7e091']), (F.PALETTE, (1, 2, 3)))
        self.assertEqual(set(b), {'00000000', '%08x' % PROP, '%08x' % HAT, '6df7e091', 'c69879c5'})

    def test_no_room(self):
        """A full second zone: the entries go after the last one and nothing of the save's moves."""
        b = save(zone=tuple(range(0x100, 0x100 + L.CACHE_B)))
        out, _ = F.apply(b, edit())
        old, new = state(b)['cache'][1], state(out)['cache'][1]
        self.assertEqual(new[:len(old)], old)
        self.assertEqual(len(new), len(old) + len(FOX))
        self.assertEqual(F.apply(out, edit())[1], [])

    def test_slot(self):
        slot = '%08x' % sorted(outfiteditor.O.OUTFIT_SLOTS)[0]
        out, _ = F.apply(save(), edit({**FOX, 'head': {'state': '773228e0'}}, slot=slot))
        rec = json.loads(fl.Save(out).text(L.LOOKS))[fl.CODE][fl.key(L.LOOKS)][L.K_OUTFITS]
        rec = next(r for e in rec if e['$key'] == '0x072b3ff4' for r in e[L.K_SAVED] if r['$key'] == '0x' + slot)
        self.assertEqual([(k[L.K_KIT]['$data'][2:], k[L.K_STATE]['$data'][2:]) for k in rec[L.K_KITS]][0], ('b6f2da7a', '773228e0'))
        self.assertEqual(rec['$0xce95106e']['$data'], '0x' + F.LABEL)
        self.assertEqual(F.apply(out, edit({**FOX, 'head': {'state': '773228e0'}}, slot=slot)), (out, []))

    def test_savedit(self):
        out, log = savedit.apply(save(), {'fursuit': edit()})
        self.assertIn('6df7e091', entries(out))
        self.assertEqual([x['feature'] for x in log if x.get('feature') == 'fursuit'], ['fursuit'])

    def test_server_takes_the_edit(self):
        """POST /api/patch keeps only the edit kinds it knows (app.patch_edits)."""
        import app
        self.assertEqual(app.patch_edits({'fursuit': edit()})['fursuit'], edit())
        with self.assertRaises(ValueError):
            app.patch_edits({'fursuit': 'on'})

    def test_refusals(self):
        b = save()
        look = next(k for k in sorted(L.WORN_KITS) if F.npcdress.is_piece('jason', k))
        for want, src, e in [
                ('experimental_off', b, {**edit(), 'experimental': False}), ('bad_request', b, edit({'head': {}})),
                ('bad_request', b, edit({'body': {'rows': [0, 0, 256]}})), ('bad_request', b, edit({'body': {'rows': [0, 0]}})), ('bad_request', b, edit({'body': {}, 'head': {'rows': [1, 2]}})),
                ('bad_request', b, edit({'body': {'rows': [0, 0, True]}})), ('bad_request', b, edit({'body': {'kit': 'ecd49679'}})), ('bad_request', b, edit({'body': {}, 'head': {'rows': [1, 2, 3]}})),
                ('bad_request', b, edit({'body': {}, 'head': {'kit': '408405aa'}})), ('bad_request', b, edit({'body': {}, 'head': {'state': '12345678'}})),
                ('bad_request', b, {**edit(), 'lucia': {}}), ('bad_request', b, {**edit(), 'xbox': True}), ('bad_request', b, edit(slot='nope')), ('not_offered', b, edit(slot='12345678')),
                ('no_active_outfit', save(ptr=M.SAVED), edit()), ('npc_look_on', save(extra_kits=[look]), edit())]:
            with self.subTest(want=want, e=e), self.assertRaises(fl.FeatureError) as x:
                F.apply(src, e)
            self.assertEqual(str(x.exception), want)
        self.assertEqual(F.read(save(ptr=M.SAVED))['problem'], 'no_active_outfit')
        self.assertEqual(F.read(b'nonsense')['problem'], 'looks_layout')


if __name__ == '__main__':
    unittest.main()
