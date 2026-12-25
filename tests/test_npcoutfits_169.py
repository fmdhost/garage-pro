"""Clothes made for a character (1.69.0, npcoutfits): NPC swap offers the clothes a character wears in the game, and the
outfits of one mission (Mandy's Pipeworks outfit), staged as custom hashes; the player's own garments come off where the
outfit brings one ('bare'); "Put back" gives the file back byte for byte, also on a character in ordinary clothes, where
the custom hash write used to leave the drawing data of those clothes in the save."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import charlooks as L
import charlooksadd as A
import charlookshash as H
import featurelib as fl
import npcoutfits as N

JS = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
SAVE = pathlib.Path('/home/helm/projects/gta-6-save/saves/SARC0000 (3)')     # leggings, socks, bra and shoes on
MANDY = L.PRESETS[('lucia', 'mandy')]
PIPE = next(o for o in N.of(MANDY) if o['id'] == 'pipeworks')
HAT, TEE, PANTS, SHOES = 'a037e99f', '025dd593', '7b3af719', '85fc2386'


def garment(who, slot, n=0):
    code = H.items.WHO_CODE[who]
    return [e['id'] for e in H.items.ITEMS.values() if e.get('k') == 'clothing' and e.get('l') == 4 and e.get('s') == slot
            and code in e['c']][n]


class Outfits(unittest.TestCase):
    def test_mandys_pipeworks_outfit(self):
        self.assertEqual(PIPE['name'], 'Pipeworks outfit')
        self.assertEqual([(e['hash'], e['slot']) for e in PIPE['custom']],
                         [('662d9bf7', '3edc3c10'), ('191c995c', '75eb6957'), ('bcb9eef9', 'a94cdcc3'), ('9690a6d0', SHOES)])
        self.assertEqual(PIPE['missing'], [])
        self.assertTrue(all('anyway' not in e for e in PIPE['custom']))       # the repo knows them now
        self.assertEqual(H.verdict('jason', 'piece', '662d9bf7')[0], 'other_body')

    def test_every_outfit_is_one_the_engine_takes(self):
        n = 0
        for (who, _), p in L.PRESETS.items():
            for o in N.of(p):
                es = H.entries(who, o['custom'])                              # refuses a clash, a wrong part, a bad state
                self.assertTrue(all(e['kit'] in L.CUSTOM_CACHE for e in es), p['id'])
                self.assertTrue(any(N.area(e) in N.CLOTHES for e in es), p['id'])
                n += 1
        self.assertGreater(n, 900)

    def test_the_page_can_read_the_short_form(self):
        w = N.short(MANDY)
        self.assertTrue(w[-1].startswith('pipeworks|Pipeworks outfit|chillybinn||662d9bf7:3edc3c10 '))
        self.assertEqual(next(x for x in L.generated()['lucia'] if x.get('wears'))['wears'][0].count('|'), 4)

    def test_an_imported_character_keeps_its_clothes_for_the_list(self):
        line = 'npc.1=cs_mandy|look:1,=%s:%s,=9ACE2691:44E21C90,=191C995C:44E21C90' % (MANDY['face'][0][0], MANDY['face'][0][1])
        p, dropped = A.build('lucia', line)
        self.assertEqual(p['outfit'], [])                                     # the look itself writes no clothes
        self.assertIn('9ace2691', {d['kit'] for d in dropped})
        self.assertEqual({e['hash'] for e in N.of(p)[0]['custom']}, {'9ace2691', '191c995c'})


class Bare(unittest.TestCase):
    def off(self, custom, worn):
        kits = [(k, L.BASE) for k in worn]
        left = [k for k, _ in N.bare('lucia', kits, H.entries('lucia', custom))]
        return set(worn) - set(left)

    def test_a_bikini_takes_the_top_and_trousers_off_and_nothing_else(self):
        tee, pants, shoes, hat = (garment('lucia', s) for s in (TEE, PANTS, SHOES, HAT))
        self.assertEqual(self.off(PIPE['custom'], [tee, pants, shoes, hat, '0f041bfd']), {tee, pants, shoes})

    def test_what_the_outfit_lacks_stays_on(self):
        tee, pants = garment('lucia', TEE), garment('lucia', PANTS)
        self.assertEqual(self.off([PIPE['custom'][3]], [tee, pants]), set())  # slippers only

    def test_only_with_custom_pieces(self):
        for c in ({'bare': True}, {'preset': 'mandy', 'bare': True}, {'custom': PIPE['custom'], 'bare': False}):
            with self.assertRaises(fl.FeatureError):
                L._choice('lucia', c)


@unittest.skipUnless(SAVE.is_file(), "a save on the development machine")
class OnASaveInOrdinaryClothes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = SAVE.read_bytes()
        cls.own = L.read(cls.b, lazy=True)['characters']['lucia']['own']

    def worn(self, b):
        return [k for k, _ in L.worn_state(fl.Save(b).text(L.LOOKS), 'lucia')['kits'][1]]

    def back(self, out, custom):
        r = {k: v for k, v in self.own.items() if k in ('records', 'size', 'worn', 'barber', 'whole') and v is not None}
        r['hashes'] = [[e['hash'], 'piece', e['slot']] for e in custom]
        return L.apply(out, {'experimental': True, 'lucia': {'restore': r}})[0]

    def test_pipeworks_on_and_back_byte_for_byte(self):
        for extra in ({}, {'bare': True}, {'bare': True, 'preset': 'mandy', 'parts': ['face', 'hair', 'body']}):
            out, _ = L.apply(self.b, {'experimental': True, 'lucia': {'custom': PIPE['custom'], **extra}})
            now = self.worn(out)
            self.assertTrue({e['hash'] for e in PIPE['custom']} <= set(now))
            own = [k for k in self.worn(self.b) if k in now]
            self.assertEqual(bool(own), not extra)                            # bare: her leggings, socks and shoes are off
            self.assertEqual(self.back(out, PIPE['custom']), self.b)

    def test_only_the_hashes_get_drawing_data(self):
        out, _ = L.apply(self.b, {'experimental': True, 'lucia': {'custom': [PIPE['custom'][2]]}})
        ids = lambda b: {L._kitid(e) for e in L.worn_state(fl.Save(b).text(L.LOOKS), 'lucia')['cache'][1] if e != L.EMPTY_ENTRY}
        self.assertEqual(ids(out) - ids(self.b), {PIPE['custom'][2]['hash']})
        self.assertEqual(ids(self.b) - ids(out), set())


    # GitHub #439 and #636: Lucia gets Mandy's clothes by custom hash, saves them as an outfit in the game and changes
    def saved_with(self, custom):
        out, _ = L.apply(self.b, {'experimental': True, 'lucia': {'custom': custom}})
        t = fl.Save(out).text(L.LOOKS)
        m = L._entry(t, 'lucia')
        for ra, _ in fl.elements(t, m[L.K_SAVED][0]):
            rm = {k: (a, z) for k, a, z in fl.members(t, ra)}
            slot = int(bytes(t[slice(*rm['$key'])])[3:-1], 16)
            if slot in L.OUTFIT_SLOTS:
                kits = L._text([(e['hash'], L.BASE) for e in custom])
                a, z = rm[L.K_KITS]
                b = self.put(out, bytes(t[:a]) + kits + bytes(t[z:]))
                t = fl.Save(b).text(L.LOOKS)
                (a, z), worn = L.worn_state(t, 'lucia')['kits']
                mine = {e['hash'] for e in custom}
                return self.put(b, bytes(t[:a]) + L._text([x for x in worn if x[0] not in mine]) + bytes(t[z:]))
        self.fail('no saved outfit slot')

    @staticmethod
    def put(b, text):
        s = fl.Save(b)
        s.set_text(L.LOOKS, text)
        return s.build()

    def cached(self, b):
        return [L._kitid(e) for e in L.worn_state(fl.Save(b).text(L.LOOKS), 'lucia')['cache'][1]]

    def test_a_saved_outfit_keeps_its_drawing_data(self):
        first, then = PIPE['custom'], [{'part': 'piece', 'hash': '9ace2691', 'slot': '7b3af719', 'anyway': True}]
        mine = {e['hash'] for e in first}
        b = self.saved_with(first)
        self.assertTrue(mine <= L.saved_kits(fl.Save(b).text(L.LOOKS), 'lucia'))
        written = [[e['hash'], 'piece', e['slot']] for e in first]
        self.assertFalse(mine & set(self.worn(b)))                            # no longer worn, but the outfit has them
        out, _ = L.apply(b, {'experimental': True, 'lucia': {'custom': then, 'hashes': written}})
        self.assertTrue(mine <= set(self.cached(out)))
        self.assertTrue(mine <= set(self.cached(self.back(b, first))))        # Put back leaves them in too

    def test_without_a_saved_outfit_they_still_go(self):
        mine = {e['hash'] for e in PIPE['custom']}
        out, _ = L.apply(self.b, {'experimental': True, 'lucia': {'custom': PIPE['custom']}})
        self.assertFalse(mine & set(self.cached(self.back(out, PIPE['custom']))))

    def test_clothes_come_before_the_decals_of_the_look(self):
        p = next(p for (w, i), p in L.PRESETS.items() if w == 'lucia' and i == 'bailey')
        o = N.of(p)[0]
        out, _ = L.apply(self.b, {'experimental': True, 'lucia': {
            'custom': o['custom'], 'bare': True, 'preset': 'bailey', 'parts': ['face', 'hair', 'body']}})
        ids = self.cached(out)
        self.assertLess(max(ids.index(e['hash']) for e in o['custom']), L.CACHE_A + L.CACHE_B)
        # the same order as the clothes first and the look after them, which a PS5 drew (GitHub #636)
        one, _ = L.apply(self.b, {'experimental': True, 'lucia': {'custom': o['custom'], 'bare': True}})
        two, _ = L.apply(one, {'experimental': True, 'lucia': {'preset': 'bailey', 'parts': ['face', 'hair', 'body']}})
        self.assertEqual(ids, self.cached(two))


class Page(unittest.TestCase):
    def test_wired_in(self):
        for s in ('${nsWearHtml(who, list, pick, cw?.now, on)}', "if (a === 'ns-wear' || a === 'ns-wear-x')", "['Clothes made for a character', [W_EDIT, 'NPC swap']",
                  "...(v.bare === true ? {bare: true} : {})", 'data-ns-wear-q'):
            self.assertIn(s, JS)


if __name__ == '__main__':
    unittest.main()
