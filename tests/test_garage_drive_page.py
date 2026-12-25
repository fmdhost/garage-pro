# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""DRIVE SETS on the page (ui/app.js): the car panel's "Drive: front, all or rear", a slider from front-wheel drive (0%) over
half and half (50%) to rear-wheel drive (100%), its stops evenly spaced. The page's own functions run in Node on what
engine/garage.py reads from a synthetic save: the stops, the words that follow the knob, what is sent, what a tidy takes out, Experimental, the estimated bars, that
the page listens to the slider at all, and that what the explanation says about the game's cars is true."""
import json
import pathlib
import shutil
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import garage as g
import garagedrive as gdr
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)
from test_garage_upgrades import _make_garage_save

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'
J, hx = g.J, fl.hexid
RALLY = '5b653ef6'

PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, a); const j = js.indexOf(b, i); assert.ok(j > i, b); return js.slice(i, j).replace(/^  const /gm, '  var '); };
const {G, on, SUGOI, REAR, RALLY} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const K = '11112222', B = '33334444', T3 = '55556666', out = {};
const S = {garage: {}, ga: {exp: true}, drafts: {}}, SD = {};
var draftOf = file => S.drafts[file] || (S.drafts[file] = {});
var T = x => x, nf = new Intl.NumberFormat('en-GB'), esc = x => String(x).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
var riskTag = x => `[${x}]`, ic = () => '';
var gaIndex = Gx => ({byId: new Map((Gx.catalogue || []).map(m => [m.model, m])), props: new Map(), standouts: new Map(), police: [], models: Gx.catalogue || []});
var gaVariant = () => null, GA_EXP = new Set(), saved = true;
var gaParsePlate = () => ({error: true}), gaPlateNorm = x => x, gaPlateText = () => '', geModsOk = () => null, gaTrunkOut = x => x, gaCondOk = () => false;
eval(take('  const gaBare =', '  // the catalogue\'s classes') + take('  const gaPickExp =', '  // a model\'s picture'));
eval(take('  const gaDraft =', '  // a plate as read()') + take('  function gaNeedsExp(', '  const gaCap ='));
eval(take('  const gaCallOk =', '  const gaSlotDefault =') + take('  const gaCallWanted =', '  const GA_CALL_OFF'));
var gaPlan = () => ({bad: []}), gaCarAt = (file, id) => ({v: S.garage[file].vehicles.find(x => x.spotId === id)}), gaLooseCar = () => ({}), gaSlotDefault = () => '', gaSlotFor = () => '', gaExpSaved = () => saved, wdKey = () => '';
eval(take('  const gaExpOn =', '  function gaNeedsExp(') + take('  const gaSig =', '  // the save\'s data, indexed once'));
eval(take('  function gaTidy(file)', '  const gaTagChip') + take('  function gaLooseId(v)', '  // the Dominator Buggy'));
eval(take('  const GA_DRIVE_HOW =', '  // the character a parked car is registered to'));
eval(take('  const VS_ADD =', '  // BULLETPROOF (GitHub #370'));
const H = {mass: 1300, drag: 6, brake: 0.43, drive: 1, gears: 6, electric: false, torque: 268, rpm: 7200};
var CARS = {[SUGOI]: {h: H}, [REAR]: {h: {...H, mass: 1420, torque: 282, drive: 0}}, aaaaaaaa: {h: {...H, mass: 900}}, bbbbbbbb: {h: {...H, torque: 900, drive: 0.5}}};
SD.d = {cars: CARS};
var stData = () => SD.d, stCarData = m => CARS[m] || null;

S.garage.f = G; S.garage.on = on;
const v = G.vehicles.find(x => x.key === K), w = on.vehicles.find(x => x.key === K), g = gaDraft('f');
const slider = html => { const r = html.match(/<input type="range"([^>]*)>/)[1], at = n => (r.match(new RegExp(` ${n}="([^"]*)"`)) || [])[1];
  return {at: Number(at('value')), from: at('min'), to: at('max'), step: at('step'), held: / disabled/.test(r), key: at('data-ga-drive'), named: !!at('aria-label'), says: at('aria-valuetext'), told: html.includes(` id="${at('aria-describedby')}"`)}; };
const dots = html => [...html.matchAll(/<li style="--at:([\d.]+)" class="([^"]*)"><b data-no-i18n>([^<]*)<\/b>(?:<span>([^<]*)<\/span>)?<\/li>/g)].map(m => [Number(m[1]), m[2].trim(), m[3], m[4] || '']);
const stops = (file, car) => gaDriveStops(file, car).map(x => [x.rear, x.set, x.own]);

// 1. the stops, from the front to the rear, the car's own among them
let html = gaDriveCtl('f', v);
out.stops = stops('f', v);
out.plain = [slider(html), dots(html), html.includes('[experimental]'), html.includes('ga-drive-reset'), html.includes('ga-part-pill'), html.includes('Turn on Experimental')];
out.why = html.includes('Why is there nothing between 0% and 50%?');
out.none = G.vehicles.filter(x => x.key === T3).map(x => gaDriveCtl('f', x));
// 2. Experimental off: every stop shows, but the knob is held
saved = false;
html = gaDriveCtl('f', v);
out.held = [slider(html).held, dots(html).length, html.includes('is-held'), html.includes('Turn on Experimental at the top of this tab.')];
// a car already on another set can go back to its own without Experimental, and nowhere else: those two are its stops
html = gaDriveCtl('on', w);
out.heldOn = [stops('on', w), slider(html), dots(html), html.includes('is-held')];
saved = true;
// 3. the knob moves: the words and what a screen reader says follow it. Moving it is not picking it: letting go is
var said = {}, document = {getElementById: () => said};
S.slot = 1;
var slotOf = () => ({file: 'f'});
const lis = stops('f', v).map(() => ({on: false, classList: {toggle(c, x) { this.li.on = x; }}}));
lis.forEach(li => { li.classList.li = li; });
const knob = {id: 'x', dataset: {gaDrive: K}, value: '', now: '', setAttribute(n, x) { this.now = x; }, parentElement: {querySelectorAll: () => lis}};
out.moved = stops('f', v).map((x, i) => { knob.value = String(i); gaDriveSlide(knob); return [knob.now, said.innerHTML, lis.findIndex(li => li.on), lis.filter(li => li.on).length]; });
knob.value = '99';
gaDriveSlide(knob);                                        // no such stop: nothing happens
out.untouched = [{...g.drives}, knob.now === out.moved.at(-1)[0]];
// 4. a pick: what is sent, counted, and needs Experimental; the panel then has the numbers and Reset
g.drives[K] = RALLY;
out.sent = gaEdit(g);
out.count = [gaCount(g), gaCount({}), gaNeedsExp('f')];
gaTidy('f');
out.kept = {...g.drives};
html = gaDriveCtl('f', v);
out.picked = [slider(html).at, html.includes('ga-drive-reset'), [...html.matchAll(/ga-part-pill"><span>(.*?)<\/span><\/span><\/span>/g)].map(m => m[1].replace(/<[^>]*>/g, ''))];
out.stats = [gaDriveStats('f', v), gaDriveStats('f', G.vehicles.find(x => x.key === B)) ?? null];
out.bars = [vsBars(SUGOI, null).find(b => b.k === 'accel').now, vsBars(SUGOI, null, gaDriveStats('f', v)).find(b => b.k === 'accel').now];
// 5. back to its own on a car that is on another set: null, and no Experimental
const h = gaDraft('on');
h.drives[K] = null;
gaTidy('on');
out.backOn = gaEdit(h);                                     // the switch is on: the edit says so (1.69.0)
saved = false;
gaTidy('on');
out.back = gaEdit(h);
out.backExp = gaNeedsExp('on');
saved = true;
// 6. what a tidy takes out: the set it is on already, one not offered, a car that isn't there or goes, junk
const tidy = (file, drives, more) => { S.drafts[file] = {}; Object.assign(gaDraft(file), {drives}, more || {}); gaTidy(file); return {...gaDraft(file).drives}; };
out.tidy = [tidy('f', {[K]: null}), tidy('on', {[K]: RALLY}), tidy('f', {[K]: '12345678'}), tidy('f', {'99999999': RALLY}), tidy('f', {[K]: 'fast'}),
  tidy('f', {[K]: RALLY}, {remove: {[v.spotId]: {ident: v.spotId}}}), tidy('f', {[T3]: RALLY})];
// 7. saved edits, a copy or a draft from before the option
S.drafts = {};
const d = draftOf('f');
gaMerge(d, {experimental: true, drives: [{key: K, set: RALLY}, {key: B, set: null}, {key: 'x', set: RALLY}, {key: K, set: 5}]}, true);
out.merged = d.garage.drives;
const older = {add: {}, seq: 0};
out.older = [gaCount(older), gaEdit(older) ?? null];
out.same = [gaSig({drives: [{key: K, set: RALLY}]}) === gaSig({drives: [{key: K, set: RALLY}]}), gaSig({drives: [{key: K, set: RALLY}]}) === gaSig({drives: [{key: K, set: null}]})];
// 8. 1.69.0: letting go of the knob picks, Reset lets it go, Experimental off keeps nothing but the way back, and the police
// switch takes the pick out: the page's own lines, run
const line = (a, b) => { const i = js.indexOf(a); assert.ok(i >= 0, a); const j = js.indexOf(b, i); assert.ok(j > i, b); return js.slice(i, j); };
const letGo = new Function('d', 'el', 'G', 'g', 's', 'gaDriveStops', line("const k = d.gaDrive, v = (G.vehicles", "    } else if (d.gaPickPspec"));
const reset = new Function('a', 'b', 'g', 'gaTidy', 's', 'gaRender', line("if (a === 'ga-drive-reset')", '\n'));
const expOff = new Function('g', line("for (const [k, set] of Object.entries(g.drives || {})) if (set)", '\n'));
S.drafts = {};
const pick = gaDraft('f'), F = {file: 'f'}, last = stops('f', v).length - 1;
letGo({gaDrive: K}, {value: String(last)}, G, pick, F, gaDriveStops);
out.letGo = [{...pick.drives}, gaDriveCtl('f', v).includes('data-act="ga-drive-reset"')];
pick.specs[K] = true; letGo({gaDrive: K}, {value: String(last)}, G, pick, F, gaDriveStops); out.noSpec = K in pick.specs;
reset('ga-drive-reset', {dataset: {key: K}}, pick, gaTidy, F, () => {});
out.reset = {...pick.drives};
const both = {drives: {[K]: RALLY, [B]: null}}; expOff(both); out.expOff = both.drives;
out.tested = (pick.drives[K] = RALLY, gaDriveCtl('f', v).includes('[ps5Player]'));
delete pick.drives[K];
// a car on another car's set with the same share as its own keeps a stop for its own; one that can't be read has no section
const twin = {...v, driveSet: 'cccccccc'}, G2 = {...G, drives: {...G.drives, sets: {...G.drives.sets, cccccccc: {...G.drives.sets[v.model], label: 'Twin', model: 'cccccccc'}}}};
S.garage.t = G2;
out.twin = stops('t', twin).filter(x => x[1] === 'cccccccc' || x[2]).map(x => x[1]);
out.hidden = ['layout', 'shared'].map(w => gaDriveCtl('f', {...v, driveEdit: false, driveWhy: w}));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not on this computer')
class ThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = UI.read_text('utf-8')
        base = _make_garage_save([{'model': 'sugoi', 'spot': 0, 'key': 0x11112222}, {'model': 'bison1800', 'spot': 1, 'key': 0x33334444},
                                  {'model': 'raiden', 'spot': 2, 'key': 0x55556666}])
        on, _ = g.apply(base, {'experimental': True, 'drives': [{'key': '11112222', 'set': RALLY}]})
        cls.read = g.read(base)
        cls.offers = cls.read['drives']['offers'][hx(J('sugoi'))]
        p = nodescript.run(['node', '-e', PAGE, str(UI)],
                           input=json.dumps({'G': cls.read, 'on': g.read(on), 'SUGOI': hx(J('sugoi')), 'REAR': cls.offers[0], 'RALLY': RALLY}),
                           capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise AssertionError(p.stderr)
        cls.out = json.loads(p.stdout)

    def rears(self):
        return [0] + [100 - gdr.info(int(x, 16))['share'] / 10 for x in reversed(self.offers)]

    def test_the_page_picks_resets_and_lets_go(self):
        k = '11112222'
        self.assertEqual(self.out['letGo'], [{k: self.offers[0]}, True])
        self.assertFalse(self.out['noSpec'])                                  # one or the other in one save
        self.assertEqual(self.out['reset'], {})
        self.assertEqual(self.out['expOff'], {'33334444': None})
        self.assertTrue(self.out['tested'])                                   # only the Sugoi's rally set is called tested

    def test_the_way_back_always_has_a_stop(self):
        self.assertEqual(sorted(self.out['twin']), sorted(['cccccccc', hx(J('sugoi'))]))
        self.assertEqual(self.out['hidden'], ['', ''])

    def test_the_stops(self):
        rears, n = self.rears(), len(self.offers)
        self.assertEqual(self.out['stops'], [[r, x, x == hx(J('sugoi'))] for r, x in zip(rears, [hx(J('sugoi'))] + self.offers[::-1])])
        self.assertEqual((rears[1], rears[-1]), (50, 100))
        knob, dots, experimental, reset, numbers, turn_on = self.out['plain']
        self.assertEqual(knob, {'at': 0, 'from': '0', 'to': str(n), 'step': '1', 'held': False, 'key': '11112222', 'named': True,
                                'says': 'Front-wheel drive, this car’s own', 'told': True})
        self.assertEqual([d[0] for d in dots], [round(i * 100 / n, 2) for i in range(n + 1)])      # evenly spaced
        self.assertEqual([d[2] for d in dots], ['%d%%' % (r + .5) for r in rears])                 # the number under each: to the rear
        self.assertEqual([d[3] for d in dots], ['FWD', '50/50'] + [''] * (n - 2) + ['RWD'])
        self.assertEqual([d[1] for d in dots], ['is-own is-at'] + [''] * n)
        self.assertEqual((experimental, reset, numbers, turn_on), (True, False, False, False))
        self.assertEqual(self.out['none'], [''])                                             # nothing offered: no section

    def test_the_explanation_is_true(self):
        self.assertTrue(self.out['why'])
        between = [w for w in gdr.SETS if 500 < gdr.info(w)['share'] < 1000]                 # "only one electric van sits in between"
        self.assertEqual([gdr.info(w)['base'] for w in between], ['vivanite'])
        self.assertIn('vivanite', gdr.ELECTRIC)
        self.assertEqual(next(m['class'] for m in self.read['catalogue'] if m['model'] == hx(between[0])), 'Vans')

    def test_experimental_off(self):
        self.assertEqual(self.out['held'], [True, len(self.offers) + 1, True, True])
        two, knob, dots, held = self.out['heldOn']
        self.assertEqual(two, [[0, hx(J('sugoi')), True], [50, RALLY, False]])
        self.assertEqual((knob['at'], knob['to'], knob['held'], held), (1, '1', False, False))
        self.assertEqual(dots, [[0, 'is-own', '0%', 'FWD'], [100, 'is-at', '50%', '50/50']])

    def test_the_knob(self):
        moved = self.out['moved']
        self.assertEqual(moved[0][:2], ['Front-wheel drive, this car’s own', '<b>Front-wheel drive</b> <span>this car’s own</span>'])
        self.assertEqual(moved[self.rears().index(70)][:2], ['All-wheel drive, 70% rear / 30% front, Lowline',
                                                             '<b>All-wheel drive, 70% rear / 30% front</b> <span>Lowline</span>'])
        self.assertEqual([m[2:] for m in moved], [[i, 1] for i in range(len(moved))])
        self.assertEqual(self.out['untouched'], [{}, True])

    def test_a_pick(self):
        self.assertEqual(self.out['sent'], {'drives': [{'key': '11112222', 'set': RALLY}], 'experimental': True})
        self.assertEqual(self.out['count'], [1, 0, True])
        self.assertEqual(self.out['kept'], {'11112222': RALLY})
        self.assertEqual(self.out['picked'], [1, True, ['Weight 1,000 kg (1,300)', 'Engine 268 Nm', 'Top speed 233 km/h', 'Front brakes 62.6% (61.5)']])
        self.assertEqual({k: self.out['stats'][0][k] for k in ('mass', 'torque', 'drive')}, {'mass': 1000, 'torque': 268, 'drive': 0.5})
        self.assertIsNone(self.out['stats'][1])                                              # a car on its own set: the model's
        self.assertGreater(self.out['bars'][1], self.out['bars'][0])                         # lighter: quicker

    def test_back_to_its_own(self):
        self.assertEqual(self.out['back'], {'drives': [{'key': '11112222', 'set': None}]})
        self.assertFalse(self.out['backExp'])
        self.assertEqual(self.out['backOn'], {**self.out['back'], 'experimental': True})

    def test_what_is_taken_out(self):
        self.assertEqual(self.out['tidy'], [{}] * 7)

    def test_saved_edits(self):
        self.assertEqual(self.out['merged'], {'11112222': RALLY, '33334444': None})
        self.assertEqual(self.out['older'], [0, None])
        self.assertEqual(self.out['same'], [True, False])

    def test_the_page_listens_to_it(self):
        # a control whose data attribute isn't in the change listener's list does nothing at all
        listener = self.js[self.js.index("if (el.dataset.gaSpot !== undefined || el.dataset.gaRecord"):]
        self.assertIn('el.dataset.gaDrive !== undefined', listener[:listener.index('onGarage(el)')])
        self.assertIn("} else if (d.gaDrive !== undefined) {", self.js)
        moves = self.js[self.js.index('if (e.target?.dataset?.gaDrive !== undefined) { gaDriveSlide(e.target); return; }') - 400:]
        self.assertIn("document.addEventListener('input', e => {", moves[:400])

    def test_every_refusal_has_words(self):
        for code in ('no_drive_sets', 'bad_drive_set', 'drive_police_spec'):
            self.assertRegex(self.js, r'\n    save_%s: ' % code)
            self.assertRegex(self.js, r'\[/\^save_\([^)]*\b%s\b' % code)


if __name__ == '__main__':
    unittest.main()
