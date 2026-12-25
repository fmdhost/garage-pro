"""1.69.0's review before release, small faults in the page and the engine, each with what a player would have seen:

  * a garage saved with the Experimental switch on looked unsaved once the switch was put off again;
  * "Only the hair" of a look could take the whole look;
  * the relationship's repair went away without a word when the score was typed after it, and the page promised 4/4 where
    the save's own cap gives 3/4;
  * taking a waiting NPC outfit off did nothing with Experimental off, and Completion's switch left heist prep picked;
  * a higher BuckMe limit was lost when the edits were copied to another save, and with an amount above the new limit it
    brought the amount down;
  * edits that belong to one save (a look, the story homes) were left out of a copy without being counted;
  * a pasted look without a model got another id after a restart, so its draft was refused."""
import json
import pathlib
import re
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import charlooksadd
import copyedits
import money as M
import nodescript
import player
from test_money_black import bank, save, set_bank
from test_relationship_force import save_bytes

UI = pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js'
JS = UI.read_text('utf-8')

NODE = r"""
const fs = require('node:fs');
const js = fs.readFileSync(process.argv[1], 'utf8');
const take = (a, b) => { const i = js.indexOf(a); if (i < 0) throw new Error(a); return js.slice(i, js.indexOf(b, i)); };
const esc = x => String(x ?? ''), ERR = {save_relationship_locked: 'Locked.'}, barPct = () => 0;
const worldField = (name, risk, help, ctl) => `${help}\n${ctl}`, worldCell = o => `<cell value="${o.value}">`;
const pp3Problem = (what, fix) => `<problem>${what} ${fix}</problem>`, pp3Waiting = t => `<waiting>${t}</waiting>`;
const gaPlateNorm = x => x || '', S = {wd: {}};
eval(take('  function relationshipGroup(', '  // the criminal profile') + ';globalThis.rel = relationshipGroup;');
eval(take('  const gaSig = ', '\n  const ').replace('const gaSig', 'globalThis.gaSig'));
eval(take('  const nsBareOn = ', '\n').replace('const nsBareOn', 'globalThis.bareOn'));
const P = JSON.parse(process.argv[2]), piece = {custom: [{part: 'piece'}]}, out = {};
out.early = rel(P.early, {}); out.earlyPicked = rel(P.early, {relationshipForce: true});
out.high = rel(P.high, {}); out.highPicked = rel(P.high, {relationshipForce: true});
out.sig = [gaSig({experimental: true, remove: ['a']}) === gaSig({remove: ['a']}), gaSig({remove: ['a']}) === gaSig({remove: ['b']})];
out.bare = [bareOn(null), bareOn(piece), bareOn({...piece, bare: true})];
S.wd.nsBare = false; out.bare.push(bareOn(null), bareOn({...piece, bare: true}));
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {'early': player.read(save_bytes(value=52, cap=69, level=1, locked=True, disabled=False)),
                 'high': player.read(save_bytes(value=100, cap=100, level=4, locked=False, disabled=False))}
        r = nodescript.run(['node', '-e', NODE, str(UI), json.dumps(cases)], capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout.strip().splitlines()[-1])

    def test_the_level_promised_is_the_one_written(self):
        self.assertIn('>Max it out (3/4)</button>', self.out['early'])
        self.assertIn('<waiting>Will be maxed out to 3/4.</waiting>', self.out['earlyPicked'])
        self.assertNotIn('4/4', self.out['early'] + self.out['earlyPicked'])
        b, _ = player.apply(save_bytes(value=52, cap=69, level=1, locked=True), {'relationshipForce': True})
        self.assertEqual(player.read(b)['relationship']['level'], 2)            # the game shows it as 3 of 4

    def test_no_score_beside_a_waiting_repair(self):
        self.assertIn('<cell', self.out['high'])
        self.assertIn('<waiting>The relationship level will be repaired.</waiting>', self.out['highPicked'])
        self.assertNotIn('<cell', self.out['highPicked'])

    def test_the_switch_alone_is_no_garage_edit(self):
        self.assertEqual(self.out['sig'], [True, False])

    def test_the_box_shows_what_is_written(self):
        self.assertEqual(self.out['bare'], [True, False, True, False, True])


class PageCode(unittest.TestCase):
    def test_only_the_hair(self):
        self.assertIn("const parts = CL_FROM[b.dataset.one] && clHasPart(p, b.dataset.one) ? [b.dataset.one] : wanted;", JS)

    def test_a_pick_can_be_taken_out_with_experimental_off(self):
        self.assertIn("a !== 'cl-ah-x' && !(a === 'cl-ah-add' && b.ahEntries && !b.ahEntries.length)) return;", JS)
        self.assertIn('completion.heistPrep) { delete draftOf(S.slot).completion.heistPrep;', JS)

    def test_the_review_lists_the_level(self):
        self.assertRegex(JS, r"w\.relationshipForce && \{label: 'Relationship level'")

    def test_the_outfit_search_keeps_what_is_typed(self):
        part = JS[JS.index('if (el.dataset?.nsWearQ !== undefined)'):][:300]
        self.assertLess(part.index('S.wd.nsWearQ = el.value;'), part.index('setTimeout'))
        for i in ('ns-pierce', 'ns-wear-q', 'ns-bare'):                        # an id is what brings the focus back
            self.assertIn('id="%s" data-%s' % (i, i), JS)
        self.assertEqual(JS.count(' id="ns-pierce"'), 1)                    # the box around it had the same one


class BuckMeLimit(unittest.TestCase):
    def edit(self, b, value, **kw):
        x = bank(b)
        return {'money': [dict({'inv': 0, 'idx': x['idx'], 'value': x['value'], 'newValue': value, 'label': 'Bank account'}, **kw)]}

    def test_it_goes_along_to_another_save(self):
        src, dst = save(1, {0: [1000]}), save(2, {0: [5000]})
        out, skipped = copyedits.translate(src, dst, self.edit(src, 1000000, tier='black'))
        self.assertEqual((out['money'][0]['newValue'], out['money'][0]['tier'], skipped), (1000000, 'black', []))
        done, _ = M.patch(dst, out['money'])
        self.assertEqual((bank(done)['value'], bank(done)['max']), (1000000, 2000000))

    def test_the_limit_alone_goes_along(self):
        src, dst = save(1, {0: [1000]}), save(2, {0: [1000]})
        out, _ = copyedits.translate(src, dst, self.edit(src, 1000, tier='gold'))
        self.assertEqual([(c['newValue'], c.get('tier')) for c in out['money']], [(1000, 'gold')])

    def test_a_save_that_has_it_takes_the_amount_only(self):
        src, dst = save(1, {0: [1000]}), save(4, {0: [1000]})
        out, _ = copyedits.translate(src, dst, self.edit(src, 600000, tier='gold'))
        self.assertEqual([(c['newValue'], c.get('tier')) for c in out['money']], [(600000, None)])

    def test_an_amount_above_it_stays(self):
        b = set_bank(save(2, {0: [1000]}), 3000000, stacks=True)
        self.assertEqual(bank(b)['value'], 3000000)
        out = set_bank(b, 3000000, tier='gold')
        self.assertEqual((bank(out)['value'], bank(out)['tier']), (3000000, 'gold'))


class CopyCounts(unittest.TestCase):
    def test_what_belongs_to_one_save_is_reported(self):
        src, dst = save(1, {0: [1000]}), save(2, {0: [1000]})
        out, skipped = copyedits.translate(src, dst, {'restoreSafehouse': {'experimental': True}, 'charLooks': {'lucia': {}}, 'nails': None})
        self.assertEqual([(x['part'], x['why']) for x in skipped], [('restoreSafehouse', 'one_save'), ('charLooks', 'one_save')])
        self.assertEqual(copyedits.count(out), 0)


class AddedLook(unittest.TestCase):
    def test_the_id_stays_without_a_model(self):
        items = next(p for p in charlooksadd.L.PRESETS.values() if p['id'] == 'mandy')['face'][:3]
        a, _ = charlooksadd.build_entry('lucia', {'model': None, 'items': items}, 'X')
        b, _ = charlooksadd.build_entry('lucia', {'model': '', 'items': items}, 'X')
        self.assertEqual(a['id'], b['id'])


if __name__ == '__main__':
    unittest.main()
