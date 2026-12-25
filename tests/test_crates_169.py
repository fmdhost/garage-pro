"""1.69.0 (GitHub #123, Joori's finding): Company Property's crates (engine/heistprep.py). A player who lost crates there
lacks the bank unlock a36b473f, and The Cartel Heist's vault stays short. The option adds it right after 7835c38e, only
while the heist is under way. Synthetic saves, and copies (read only, in memory) of decrypted game-written saves when
they are on this computer."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_monty_156 as M  # noqa: E402

HP, fl, savedit = M.HP, M.fl, M.savedit
BANK, ALL, SOME, OTHER = M.BANK, 0xa36b473f, 0x8cafa4ca, 0xe16f897c
HAVE = [(BANK, u) for u in M.BANK_UNLOCKS] + M.TOWER_PAIRS
LOST = [r for r in HAVE if r != (BANK, ALL)]
OFFER = {'have': False, 'canAdd': True, 'why': None}


class Synthetic(unittest.TestCase):
    def test_added_where_the_game_writes_it(self):
        b = M._save(LOST)
        self.assertEqual(HP.read(b)['crates'], OFFER)
        out, log = HP.apply(b, {'crates': True})
        self.assertEqual(out, M._save(HAVE))
        self.assertEqual([(x['what'], x['added']) for x in log], [('heist_crates', ['a36b473f'])])
        self.assertEqual(HP.read(out)['crates'], {'have': True, 'canAdd': False, 'why': 'has_crates'})
        self.assertEqual(HP.apply(out, {'crates': True}), (out, []))
        self.assertEqual(M._sec_diff(b, out), {HP.SEC})
        for c in ({'crates': False}, {'crates': None}, {}):
            self.assertEqual(HP.apply(b, c), (b, []))

    def test_all_three_in_one_edit(self):
        b = M._save([(BANK, u) for u in M.BANK_UNLOCKS if u != ALL] + [(0, 0x57837023), (BANK, 0x57837023)])
        out, log = savedit.apply(b, {'completion': {'heistPrep': {'crates': True, 'intel': True, 'towers': 3}}})
        r = HP.read(out)
        self.assertEqual((r['crates']['have'], r['intel']['have'], r['towers']['count']), (True, True, 3))
        self.assertTrue(any(x.get('step') == 'heist_crates' for x in log))

    def test_refused_otherwise(self):
        cases = {'heist_done': M._save(LOST + [(BANK, HP.COMPLETE)], active=(0,)),
                 'not_active': M._save(LOST, active=(0,)),
                 'no_company': M._save([(BANK, 0x82a7d7b1)]),
                 'other_outcome': M._save([(BANK, OTHER) if r == (BANK, SOME) else r for r in LOST]),
                 'out_of_step': M._save(LOST + [(0, ALL)])}
        for why, b in cases.items():
            with self.subTest(why=why):
                self.assertEqual(HP.read(b)['crates'], {'have': False, 'canAdd': False, 'why': why})
                with self.assertRaises(fl.FeatureError) as c:
                    HP.apply(b, {'crates': True})
                self.assertEqual((str(c.exception), c.exception.detail), ('crates_not_now', why))
        with self.assertRaises(fl.FeatureError) as c:
            HP.apply(M._save(LOST), {'crates': 1})
        self.assertEqual(str(c.exception), 'bad_request')


@unittest.skipUnless(M.HERE, 'the decrypted saves are not on this computer')
class RealSaves(unittest.TestCase):
    def test_round_trip_is_the_games_own_file(self):
        saves = [M._load(M.ACTIVE3)] + ([M._from_zip(*M.ACTIVE_ZIP)] if os.path.exists(M.ACTIVE_ZIP[0]) else [])
        for b in saves:
            lacking = M._drop(b, ALL)
            self.assertEqual(HP.read(lacking)['crates'], OFFER)
            self.assertEqual(HP.apply(lacking, {'crates': True})[0], b)

    def test_a_game_written_save_that_lacks_it(self):
        b = M._load(M.EARLY)                    # 8cafa4ca alone, written by the game, the heist under way
        self.assertEqual(HP.read(b)['crates'], OFFER)
        out, _ = HP.apply(b, {'crates': True})
        self.assertEqual(M._sec_diff(b, out), {HP.SEC})
        self.assertEqual([p for p in M._pairs(out) if p != (BANK, ALL)], M._pairs(b))


class Page(unittest.TestCase):
    JS = (M.ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')

    @unittest.skipUnless(shutil.which('node'), 'node is not here')
    def test_what_the_card_says(self):
        part = self.JS[self.JS.index('  const HP_CRATES_WHY'):self.JS.index('  function heistPrep(s) {')]
        run = ('const esc = x => String(x), riskTag = () => "", compExpBtn = () => "[on]", cp3Problem = (a, b) => `${a} ${b}`;'
               'let hp; const draftOf = () => ({completion: {heistPrep: hp}});' + part +
               'const c = (crates, exp, p) => { hp = p; return heistCrates({file: "f"}, {crates}, exp); };'
               'const can = {have: false, canAdd: true, why: null};'
               'console.log(JSON.stringify([c(can, true), c(can, true, {crates: true}), c(can, false),'
               ' c({have: true, canAdd: false, why: "has_crates"}, true), c({have: false, canAdd: false, why: "other_outcome"}, true), c(undefined, true)]))')
        got = json.loads(subprocess.run(['node', '-e', run], capture_output=True, text=True, check=True).stdout)
        self.assertIn('data-act="hp-crates" >', got[0])
        self.assertIn('data-act="hp-crates" checked>', got[1])
        self.assertIn('The crates mark will be added.', got[1])
        self.assertNotIn('hp-crates" ', got[2].replace('class="field hp-crates" ', ''))
        self.assertIn('already has the crates mark', got[3])
        self.assertIn('another outcome', got[4])
        self.assertEqual(got[5], '')

    def test_wired_in(self):
        for s in ('${heistCrates(s, C, exp)}', "a === 'hp-crates'", 'save_crates_not_now:', '(c?.heistPrep?.crates ? 1 : 0)',
                  "label: 'Company Property crates (The Cartel Heist)'"):
            self.assertIn(s, self.JS)

    def test_in_every_language(self):
        part = self.JS[self.JS.index('  const HP_CRATES_WHY'):self.JS.index('  function heistPrep(s) {')]
        texts = [x for t in re.findall(r"'([A-Z][^'\n]{8,})'", part) for x in re.split(r'(?<=\.) ', t)]
        self.assertGreater(len(texts), 15)
        for f in sorted((M.ROOT / 'ui' / 'i18n').glob('*.json')):
            d = json.loads(f.read_text(encoding='utf-8'))
            self.assertEqual([t for t in texts if not d.get(t) or d[t] == t], [], f.stem)


if __name__ == '__main__':
    unittest.main()
