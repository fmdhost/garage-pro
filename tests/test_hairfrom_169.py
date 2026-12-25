# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""One person's face and body with another's hair in NPC swap (1.69.0; Discord, many players: "every time I pick the
hair, Jason's face comes back, and when I pick the face again the hair is gone"). The edits always go onto the save as
downloaded and held one look per character, so the second look took the first one out. Engine charlooks.apply
('hairFrom'), page clCombine (Only the hair on a card, or What to change with Hair alone). The face the same way
('faceFrom', Only the face; w3bz_., Discord, 24 Dec 2026: Briana's face on Valentina's body)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import featurelib as fl
import nodescript
import test_charlooks_157 as CL
import test_npcswap_159 as NS

BRAIDS = 'g_m_y_pttyoungins_00_hair13'


def kits(b, who):
    return [[k for k, _ in x] for _, _, x in L.records(fl.Save(b).text(L.LOOKS), who)]


class Engine(unittest.TestCase):
    def test_face_of_one_hair_of_another(self):
        b = CL.save()
        for who, a, h in (('jason', 'pooch', BRAIDS), ('lucia', 'mandy', 'vicki'), ('lucia', 'vicki', 'mandy')):
            with self.subTest(a=a, hair=h):
                out, log = CL.go(b, who, preset=a, parts=['face', 'body'], hairFrom=h)
                self.assertEqual([x['parts'] for x in log], [['face', 'body'], ['hair']])
                face = {k for k, _ in L._preset(who, a)['face']}
                hair = {k for k, _ in L._preset(who, h)['hair']}
                self.assertTrue(any(hair <= set(r) for r in kits(out, who)))   # (the synthetic save's short record holds no hair)
                self.assertTrue(all(any(L.is_head(who, k) and k in face for k in r) for r in kits(out, who)))
                # what the two picks give when they are written one after the other, and nothing more the second time
                one, _ = CL.go(b, who, preset=a, parts=['face', 'body'])
                two, _ = CL.go(one, who, preset=h, parts=['hair'])
                self.assertEqual(out, two)
                self.assertEqual(CL.go(out, who, preset=h, parts=['hair'])[1], [])

    def test_face_of_another(self):
        b = CL.save()
        for who, a, f, h in (('lucia', 'valentina', 'briana', None), ('lucia', 'briana', 'valentina', None),
                             ('lucia', 'valentina', 'briana', 'vicki'), ('lucia', 'mandy', 'vicki', 'vicki'), ('jason', 'pooch', BRAIDS, None)):
            with self.subTest(a=a, face=f, hair=h):
                parts = ['body'] if h else ['hair', 'body']
                out, log = CL.go(b, who, preset=a, parts=parts, faceFrom=f, **({'hairFrom': h} if h else {}))
                self.assertEqual([x['parts'] for x in log], [parts, ['face']] + ([['hair']] if h else []))
                face, body = {k for k, _ in L._preset(who, f)['face']}, {k for k, _ in L._preset(who, a)['body']}
                self.assertTrue(all(any(L.is_head(who, k) and k in face for k in r) for r in kits(out, who)))
                self.assertLessEqual(body, set(max(kits(out, who), key=len)))
                step = b                                        # as picked and written one after the other
                for pid, g in ((a, parts), (f, ['face']), (h, ['hair'])):
                    if pid:
                        step, _ = CL.go(step, who, preset=pid, parts=g)
                self.assertEqual(out, step)

    def test_with_a_custom_hash_and_the_other_character(self):
        b = CL.save()
        out, log = L.apply(b, {'experimental': True,
                               'jason': {'preset': 'pooch', 'parts': ['face', 'body'], 'hairFrom': BRAIDS,
                                         'custom': [{'part': 'tattoo', 'hash': 'deadbeef', 'anyway': True}]},
                               'lucia': {'preset': 'vicki', 'parts': ['face', 'hair']}})
        self.assertEqual([x['character'] for x in log], ['lucia', 'jason', 'jason', 'jason'])
        self.assertTrue(all('deadbeef' in r for r in kits(out, 'jason')))
        self.assertLessEqual({k for k, _ in L._preset('jason', BRAIDS)['hair']}, set(kits(out, 'jason')[0]))

    def test_refused(self):
        b = CL.save()
        whole = next(i for (w, i), p in L.PRESETS.items() if w == 'jason' and p.get('whole'))
        for c, why in (({'preset': 'pooch', 'parts': ['face', 'hair'], 'hairFrom': BRAIDS}, 'bad_request'),
                       ({'preset': 'pooch', 'parts': ['face'], 'hairFrom': 'pooch'}, 'bad_request'),
                       ({'preset': 'pooch', 'hairFrom': BRAIDS}, 'bad_request'),
                       ({'preset': 'own', 'parts': ['face'], 'hairFrom': BRAIDS}, 'bad_request'),
                       ({'preset': whole, 'parts': ['face'], 'hairFrom': BRAIDS}, 'bad_request'),
                       ({'parts': ['face'], 'hairFrom': BRAIDS}, 'bad_request'),
                       ({'preset': 'pooch', 'parts': ['face', 'body'], 'faceFrom': BRAIDS}, 'bad_request'),
                       ({'preset': 'pooch', 'parts': ['body'], 'faceFrom': 'own'}, 'bad_request'),
                       ({'preset': 'pooch', 'parts': ['body'], 'faceFrom': whole}, 'bad_request'),
                       ({'preset': 'pooch', 'parts': ['body'], 'faceFrom': 'nobody'}, 'not_offered'),
                       ({'preset': 'pooch', 'parts': ['face'], 'hairFrom': 'nobody'}, 'not_offered')):
            with self.subTest(c=c), self.assertRaises(fl.FeatureError) as e:
                CL.go(b, 'jason', **c)
            self.assertEqual(str(e.exception), why)


STEPS = r"""
  ctx.S.wd.exp = true; ctx.S.wd.who = 'jason';
  const page = () => A.panelNpcSwap({file: 'f', applied: null}), use = (id, hair) => A.onNpcSwap('ns-use', {dataset: {who: 'jason', id, ...(hair ? {one: hair === true ? 'hair' : hair} : {})}});
  const now = () => { const p = A.clEdit(ctx.D.charLooks).jason || null; return p && {preset: p.preset, parts: p.parts, hairFrom: p.hairFrom, faceFrom: p.faceFrom}; };
  const part = (p, on) => A.onCharLooksPart({dataset: {who: 'jason', clPart: p}, checked: on});
  const card = (h, id) => ids(h).find(c => c.id === id)?.body || '';
  const B = 'g_m_y_pttyoungins_00_hair13';
  ctx.S.wd.nsLimit = 5000;
  out.before = card(page(), B).includes('data-one="hair"');
  await use('pooch');
  out.offered = card(page(), B).includes('data-one="hair"');
  out.hint = page().includes('press Only the face or Only the hair');
  await use(B, true);                                             // the card's button
  out.button = now(); out.toast = ctx.last;
  const h = page();
  out.card = card(h, B); out.who = h.includes('Hair from:');
  out.review = A.clReview(ctx.D.charLooks, 'f').map(x => x.label);
  await A.onNpcSwap('ns-from-x', {dataset: {who: 'jason', id: B, one: 'hair'}});
  out.removed = now();
  ctx.D = {}; ctx.S.wd.clParts = {};                              // the boxes: a whole look, then Hair alone and another person
  await use('pooch'); part('face', false); part('body', false); part('outfit', false);
  out.cut = now();
  await use(B);
  out.boxes = now();
  part('hair', true);                                             // Hair ticked again: the first look's own
  out.ticked = now();
  ctx.D = {}; ctx.S.wd.clParts = {}; ctx.S.wd.clHad = {};         // the other way round: hair first, then a face
  part('face', false); part('body', false); part('outfit', false);
  await use(B); out.hairOnly = now();
  part('hair', true); ctx.D = {}; ctx.S.wd.clParts = {jason: ['hair']}; await use(B);
  ctx.S.wd.clParts = {jason: ['face', 'body']};
  await use('pooch'); out.faceAfter = now();
  ctx.S.wd.clParts = {jason: ['face', 'hair', 'body']};           // every part ticked: a new look takes the place of both
  await use('sandy'); out.replaced = now();
  ctx.D = {}; ctx.S.wd.clHad = {};                                // the face: the button, with the hair of a third person
  await use('pooch'); await use(B, 'face'); out.face = now();
  const h2 = page(); out.faceCard = card(h2, B); out.faceWho = h2.includes('Face from:') && !h2.includes('Hair from:');
  await use('sandy', 'hair'); out.three = now();
  out.threeReview = A.clReview(ctx.D.charLooks, 'f').map(x => x.label);
  await A.onNpcSwap('ns-from-x', {dataset: {who: 'jason', id: B, one: 'face'}}); out.faceOut = now();
  await A.onNpcSwap('ns-from-x', {dataset: {who: 'jason', id: 'sandy', one: 'hair'}}); out.bothOut = now();
  part('hair', false); part('body', false); part('outfit', false); await use(B); out.faceBoxes = now();   // Face alone ticked
  ctx.D = {}; ctx.S.wd.clHad = {}; ctx.S.wd.clParts = {jason: ['face']};
  await use(B); await use('sandy'); out.faces = now();            // looking through faces: one takes the other's place
  ctx.S.wd.clParts = {jason: ['body']}; await use('pooch'); out.bodyAfter = now();
  await use(B, 'hair'); out.sameBoth = now();
  out.sentFace = A.clSent({feature: 'charlooks', character: 'jason', label: 'Sandy look (Jason)', look: 'sandy', parts: ['face']}).label;
  out.sent = A.clSent({feature: 'charlooks', character: 'jason', label: 'Sandy look (Jason)', look: 'sandy', parts: ['hair']}).label;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = NS.PAGE_JS[:NS.PAGE_JS.index('  // Experimental options off: the switch')].replace('onCharLooks, nsShown', 'onCharLooks, onCharLooksPart, nsShown') + STEPS
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, 'read.json')
            with open(f, 'w') as fh:
                json.dump(L.read(CL.save()), fh)
            proc = nodescript.run(['node', '-e', js, str(NS.ROOT / 'ui' / 'app.js'), f], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr
        cls.r = json.loads(proc.stdout)

    def test_only_the_hair(self):
        r = self.r
        both = {'preset': 'pooch', 'parts': ['face', 'body'], 'hairFrom': BRAIDS}
        self.assertFalse(r['before'])                              # nothing to combine with yet
        self.assertTrue(r['offered'] and r['hint'])
        self.assertEqual(r['button'], both)
        self.assertTrue(r['toast'].startswith('The looks are combined'))
        self.assertIn('Hair picked', r['card'])
        self.assertIn('data-act="ns-from-x"', r['card'])
        self.assertTrue(r['who'])
        self.assertEqual(r['review'], ['Jason will look like Pooch', 'Jason gets the hair of PTT Youngin$ (M), Asap Rocky Braids'])
        self.assertEqual(r['removed'], {'preset': 'pooch', 'parts': ['face', 'hair', 'body']})
        self.assertEqual(r['sent'], 'Jason gets the hair of Sandy')

    def test_the_boxes(self):
        r = self.r
        self.assertEqual(r['cut'], {'preset': 'pooch', 'parts': ['hair']})
        self.assertEqual(r['boxes'], {'preset': 'pooch', 'parts': ['face', 'body'], 'hairFrom': BRAIDS})
        self.assertEqual(r['ticked'], {'preset': 'pooch', 'parts': ['face', 'hair', 'body']})
        self.assertEqual(r['hairOnly'], {'preset': BRAIDS, 'parts': ['hair']})
        self.assertEqual(r['faceAfter'], {'preset': 'pooch', 'parts': ['face', 'body'], 'hairFrom': BRAIDS})
        self.assertEqual(r['replaced'], {'preset': 'sandy', 'parts': ['face', 'hair', 'body']})

    def test_only_the_face(self):
        r = self.r
        self.assertEqual(r['face'], {'preset': 'pooch', 'parts': ['hair', 'body'], 'faceFrom': BRAIDS})
        self.assertIn('Face picked', r['faceCard'])
        self.assertIn('data-one="hair"', r['faceCard'])            # its hair can still be added
        self.assertTrue(r['faceWho'])
        self.assertEqual(r['three'], {'preset': 'pooch', 'parts': ['body'], 'faceFrom': BRAIDS, 'hairFrom': 'sandy'})
        self.assertEqual(r['threeReview'], ['Jason will look like Pooch', 'Jason gets the face of PTT Youngin$ (M), Asap Rocky Braids',
                                            'Jason gets the hair of Sandy'])
        self.assertEqual(r['faceOut'], {'preset': 'pooch', 'parts': ['face', 'body'], 'hairFrom': 'sandy'})
        self.assertEqual(r['bothOut'], {'preset': 'pooch', 'parts': ['face', 'hair', 'body']})
        self.assertEqual(r['faceBoxes'], {'preset': 'pooch', 'parts': ['hair', 'body'], 'faceFrom': BRAIDS})
        self.assertEqual(r['faces'], {'preset': 'sandy', 'parts': ['face']})
        self.assertEqual(r['bodyAfter'], {'preset': 'pooch', 'parts': ['body'], 'faceFrom': 'sandy'})
        self.assertEqual(r['sameBoth'], {'preset': 'pooch', 'parts': ['body'], 'faceFrom': 'sandy', 'hairFrom': BRAIDS})
        self.assertEqual(r['sentFace'], 'Jason gets the face of Sandy')

    def test_what_is_picked_is_what_the_engine_takes(self):
        for k, n in (('button', 2), ('boxes', 2), ('faceAfter', 2), ('face', 2), ('three', 3), ('bodyAfter', 2), ('sameBoth', 3)):
            out, log = CL.go(CL.save(), 'jason', **self.r[k])
            self.assertEqual(len(log), n, k)


if __name__ == '__main__':
    unittest.main()
