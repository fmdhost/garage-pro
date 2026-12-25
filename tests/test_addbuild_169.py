# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""A car added from the Car Editor Studio (1.69.0; noah_of_arc on Discord: the '74 Youga set back to factory was added with
its graffiti livery). The record an added car gets is one of the game's own builds, not always the factory one:

- garage.added_build gives that build's parts, and the page's stBuildOf starts from it for a car tried on or being added,
  so the livery is seen (and "Back to factory" takes it off) before the car is added;
- a car moved into the garage takes every pick with it: slot picks without any other edit, stock picks, a paint;
- what the page sends, written by garage.py, leaves none of the build's other options of those lists in the record."""
import json
import os
import pathlib
import shutil
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(ROOT / 'tests'))
os.environ.setdefault('SAVEGARAGE_NO_BROWSER', '1')
import garage  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

UI = ROOT / 'ui' / 'app.js'
YOUGA2, LIVERY = 0x3d29cd2b, 0xf14e1fb3

SCRIPT = r"""
const js = require('node:fs').readFileSync(process.argv[2], 'utf8'), IN = JSON.parse(process.argv[3]);
const fn = n => { const a = js.indexOf(`\n  function ${n}(`); if (a < 0) throw new Error(n); return js.slice(a, js.indexOf('\n  }\n', a) + 5); };
const line = n => { const a = js.indexOf(`\n  const ${n} = `); if (a < 0) throw new Error(n); return js.slice(a, js.indexOf('\n', a + 1)); };
const part = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i); if (i < 0 || j < 0) throw new Error(a); return js.slice(i, j); };
const T = x => x, nf = new Intl.NumberFormat('en'), $$ = () => [], main = {querySelector: () => null}, setTimeout = () => {};
const M = IN.model, LIV = parseInt(IN.livery, 16) >>> 0, hex = x => (x >>> 0).toString(16).padStart(8, '0');
const joaat = t => { let h = 0; for (const ch of String(t).toLowerCase()) { h = (h + ch.charCodeAt(0)) >>> 0; h = (h + (h << 10)) >>> 0; h = (h ^ (h >>> 6)) >>> 0; }
  h = (h + (h << 3)) >>> 0; h = (h ^ (h >>> 11)) >>> 0; h = (h + (h << 15)) >>> 0; return hex(h); };
const cat = sl => parseInt(joaat(sl), 16) >>> 0, SLOTS = IN.slots;
const draft = {mods: {}, swaps: {}, mm: {}, add: {}};
const S = {slot: 'f', garage: {f: {}}, ga: {ge: {sel: 'm:' + M, look: {}, paint: {}, pm: {}, cfg: {}}}};
const asked = [], api = u => { asked.push(u); return Promise.resolve({model: M, words: IN.words, slots: IN.own}); };
const row = {model: M, tag: 'garage_seen', donor: {source: 'native', upgrades: []}};
const gaIndex = () => ({byId: new Map([[M, row]])}), slotOf = () => ({file: 'f'}), gaDraft = () => draft, gaTidy = () => {}, gaRender = () => {}, geRefresh = () => {};
const gaExpOn = () => true, geSlots = () => SLOTS, geCars = () => [], gaPlan = () => ({}), gaCanAdd = () => true;
const gaAdd = (f, model) => { draft.add.k1 = {model, record: 'donor'}; return true; };
const geCar = () => S.ga.ge.sel.startsWith('a:') ? {id: S.ga.ge.sel, kind: 'add', a: draft.add.k1, key: 'k1', model: M} : {id: 'm:' + M, kind: 'model', model: M};
// the studio's data of the car: each of its lists with the factory part (no livery), and a paint word the record has too
const PAINT = {[IN.paint]: 'pbc', [IN.paint2]: 'pbc'};
const opts = {categories: SLOTS.map(s => ({id: cat(s.slot), label: s.slot, group: 'body', options: s.options.map(x => parseInt(x, 16) >>> 0)})),
  factory: Object.fromEntries([['rims', parseInt(IN.rim, 16) >>> 0]].map(([s, w]) => [String(cat(s)), w]))};
const MMHQ = {data: IN.hq ? {y: {opts, parts: {labels: {}}, optCat: new Map(opts.categories.flatMap(c => c.options.map(o => [o, c.id])))}} : {}, game: {}, fitWords: {}};
const mmHqCar = () => IN.hq ? 'y' : null, stLightKind = w => PAINT[hex(w)] || null, ST_LIGHT_CAT = {}, ST_LIGHT_SLOT = {}, ST_HID_ELSE = new Set(), ST_HID = 'h', stDoorIs = () => false, stChTxt = x => String(x || ''), stChSec = () => 'body', stChDraws = () => true;
const mmHqSpec = () => ({merged: []}), mmFindNone = null, stLightOpts = () => [], ST = {hist: [], fut: []};
const E = S.ga.ge;
eval(part('  const GA_BUILD = {', '  // PARTS FROM OTHER CARS (1.55.0') + fn('geModsOk') + line('gaAutoRecord').replace(/$/, '') + js.slice(js.indexOf('\n', js.indexOf('\n  const gaAutoRecord = ') + 1), js.indexOf("  // a model's picture, by its model name"))
  + fn('mmFlat') + line('mmFlatAdd') + line('geSwapWrites') + fn('geSwaps') + line('stAddWrites') + line('pmWrites') + fn('pmStore') + fn('pmDropEmpty') + fn('mmHqWords') + fn('stChModel') + fn('stChPutHq') + fn('stFreshHq')
  + line('stLightSaved') + fn('stLightPick')
  + '\n  function geSelect(el) { const d = el.dataset, s = {file: "f"};\n' + part('      const car = geCar(), slot = d.geSlot,', '    E.want = true;').replace(/\n    }\n$/, '\n') + '\n  }\n'
  + "\n  function addCar() { const s = {file: 'f'}, stSay = t => { ST.toast = t; };\n" + part("      const car = geCar();\n      if (!car || car.kind !== 'model') return;\n      const g = gaDraft(s.file), had", "    if (a === 'st-fav')").replace(/\n    }\n$/, '\n') + '\n  }\n' + `
(async () => {
  const s = {file: 'f'}, out = {}, car0 = geCar();
  stBuildOf(car0); await Promise.resolve(); await Promise.resolve(); await Promise.resolve();
  out.asked = asked.slice(); stBuildOf(car0); out.askedOnce = asked.length === 1;
  const has = w => mmHqWords('f', geCar(), MMHQ.data.y).includes(w);
  if (IN.hq) out.shown = has(LIV);
  if (IN.do === 'fresh') { out.n = stFreshHq(s, car0); out.after = has(LIV); }
  if (IN.do === 'slot') geSelect({dataset: {geSlot: 'livery'}, value: ''});
  if (IN.do === 'paint') stLightPick(s, car0, 'pbc', parseInt(IN.paint2, 16) >>> 0);
  addCar();
  if (IN.do === 'later') { const c = geCar(), M1 = stChModel(s, c); stChPutHq(s, c, M1, cat('livery'), null); out.after = has(LIV); }
  out.toast = ST.toast; out.look = S.ga.ge.look; out.swap = mmFlatAdd(draft.add.k1);
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });`);
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js not installed')
class AddBuild(unittest.TestCase):
    def page(self, do, hq=True):
        build = garage.added_build(garage.fl.hexid(YOUGA2))
        words = build['words']
        shop = garage.gmods.slots(YOUGA2)
        slots = [{'slot': sl, 'label': sl, 'options': [garage.fl.hexid(w) for w in d['options']], 'nullable': d['nullable']} for sl, d in shop.items()]
        rim = next(w for w in shop['rims']['stock'] if garage.fl.hexid(w) not in words)
        other = [w for w in words if not any(w in s['options'] for s in slots)]
        arg = {'model': garage.fl.hexid(YOUGA2), 'livery': garage.fl.hexid(LIVERY), 'words': words, 'own': build['slots'], 'slots': slots, 'rim': garage.fl.hexid(rim),
               'paint': other[0], 'paint2': '1234abcd', 'do': do, 'hq': hq}
        r = nodescript.run(['node', '-e', SCRIPT, 'x', str(UI), json.dumps(arg)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-1000:])
        return json.loads(r.stdout), arg

    def written(self, swap):
        d = garage._donor(YOUGA2, False)
        if swap:
            d, _rows = garage._swap_for_build(YOUGA2, d, garage._swap_spec(swap, cap=garage.SWAP_MAX_ADD))
        return garage._build_words(d)

    def test_the_build_has_the_livery(self):
        self.assertIn(garage.fl.hexid(LIVERY), garage.added_build('3d29cd2b')['words'])
        self.assertNotIn(LIVERY, garage.gmods.slots(YOUGA2)['livery']['stock'])
        for mh in garage.MODELS:
            w = garage.added_build(garage.fl.hexid(mh))['words']
            self.assertFalse(set(w or ()) & {garage.fl.hexid(t) for t in garage.TRACKER_WORDS})
        with self.assertRaises(garage.fl.FeatureError):
            garage.added_build('00000001')

    def test_back_to_factory_then_add(self):
        o, a = self.page('fresh')
        self.assertTrue(o['shown'])                       # what will be written is what is shown
        self.assertFalse(o['after'])
        self.assertTrue(o['askedOnce'])
        self.assertIn('changes', o['toast'])
        w = self.written(o['swap'])
        self.assertNotIn(LIVERY, w)
        self.assertIn(int(a['rim'], 16), w)
        self.assertEqual([x for x in w if x in garage.gmods.slots(YOUGA2)['rims']['options']], [int(a['rim'], 16)])

    def test_a_stock_pick_alone_comes_with_it(self):
        for hq in (True, False):
            with self.subTest(hq=hq):
                o, _ = self.page('slot', hq)
                self.assertNotIn(LIVERY, self.written(o['swap']))
                self.assertEqual(o['look'], {})

    def test_a_paint_takes_the_place_of_the_builds(self):
        o, a = self.page('paint')
        w = self.written(o['swap'])
        self.assertIn(int(a['paint2'], 16), w)
        self.assertNotIn(int(a['paint'], 16), w)

    def test_a_pick_on_the_added_car(self):
        o, _ = self.page('later')
        self.assertFalse(o['after'])
        self.assertNotIn(LIVERY, self.written(o['swap']))

    def test_nothing_picked_writes_the_build_as_it_is(self):
        o, _ = self.page('')
        self.assertIsNone(o['swap'])
        self.assertEqual(o['toast'].count('changes'), 0)


if __name__ == '__main__':
    unittest.main()
