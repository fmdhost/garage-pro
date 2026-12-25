# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""GitHub #744 (gshehehsvehehsh, Xbox Series, 1.67.0): in Edit, Vehicles and garages, the Add a car picker's category
nav showed the off-road classes you never meet on a normal road (Emergency, aircraft/planes, Military, and the rest of
the garage_unseen classes) with a count, but clicking one gave an empty list, while the on-road classes (SUVs and so on)
filled. The reporter confirmed the same save filled those classes on 1.63.1 and came up empty on 1.67.0.

Root cause: the class nav's per-category counts were built from a looser rule (the old `vis`) than the model list
(`gaFiltered`). The list honoured the "Only models seen in a game garage" switch (garage_seen only) and dropped the
no-record/edition-missing models, but the counts did not. So with that switch on, every garage_unseen-only class showed
a count the list could not deliver (0 cars), and even with it off the on-road counts were a touch higher than the list.

Fix: one shared eligibility rule, gaPickable(m, expOn, seen), used by both the counts and the list (the class filter and
the search are applied on top of it by each caller). A class then only appears when it actually has cars to show under
the current switches, its count equals its list, and with Experimental on the off-road classes appear AND fill.

This test runs the real app.js predicates (gaBare, gaClassSpecial, gaPickable, GA_CLASSES) in Node against the catalogue
garage.read builds, for every combination of the two switches, and asserts: the count equals the list for every shown
class (no empty category ever), the on-road classes fill, and with Experimental on (the gate these cars already need)
the Emergency, aircraft, Military and other off-road classes are offered and non-empty."""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (adds engine/ to sys.path)
import garage as g  # noqa: E402
import nodescript  # noqa: E402
import test_garage_upgrades as tu  # noqa: E402
from test_garage_addcar_157 import with_compendium  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / 'ui' / 'app.js'

# the garage_unseen-only classes the reporter saw empty: the ones you cannot find on a normal road. Each is offered only
# with Experimental on (they have no story-mode way to own them), but once offered the class must fill, not come up empty.
OFFROAD_CLASSES = ['Emergency', 'Military', 'Aircraft', 'Watercraft', 'Off-Road Vehicles', 'Trucks', 'Utility',
                   'Industrial', 'Transport Vehicles', 'Other land vehicles', 'Trains', 'Trailers']

SCRIPT = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const cat = JSON.parse(require('node:fs').readFileSync(process.argv[2], 'utf8'));
const offroad = JSON.parse(process.argv[3]);
const take = (a, b) => js.slice(js.indexOf(a), js.indexOf(b));
const GA_CLASSES = eval(js.match(/const GA_CLASSES = (\[[^\]]*\])/)[1]);
// the real predicates, lifted straight from app.js (gaBare, gaClassSpecial and the shared gaPickable), then the checks
// in the same eval so the predicates' consts are in scope
eval(take('  const gaBare = m =>', '  // a pick the edit sends with "record": "none"') + `
  // how gaAddCar builds the class nav's counts, and how gaFiltered builds the list, now sharing gaPickable
  const countsFor = (expOn, seen) => { const c = {}; for (const m of cat.filter(x => gaPickable(x, expOn, seen))) c[m.class] = (c[m.class] || 0) + 1; return c; };
  const listFor = (expOn, seen, cls) => cat.filter(m => gaPickable(m, expOn, seen) && (!cls || m.class === cls)).length;

  for (const [expOn, seen] of [[false, false], [false, true], [true, false], [true, true]]) {
    const counts = countsFor(expOn, seen);
    // the class nav shows exactly the GA_CLASSES with a count, and every shown class fills (count === list): no empty tab
    for (const cls of GA_CLASSES) {
      if (!counts[cls]) continue;
      assert.equal(counts[cls], listFor(expOn, seen, cls),
        'exp=' + expOn + ' seen=' + seen + ': ' + cls + ' count ' + counts[cls] + ' != list ' + listFor(expOn, seen, cls));
    }
    // the on-road classes always fill when offered
    for (const cls of ['SUVs', 'Sports', 'Sedans']) if (counts[cls]) assert.ok(listFor(expOn, seen, cls) > 0, cls + ' empty exp=' + expOn + ' seen=' + seen);
  }

  // with Experimental on and the "only seen" switch off, the off-road classes are offered and full (the #744 fix)
  const on = countsFor(true, false);
  for (const cls of offroad) {
    assert.ok(on[cls] > 0, cls + ' not offered with Experimental on');
    assert.equal(on[cls], listFor(true, false, cls), cls + ' count != list with Experimental on');
  }
  // and the "only models seen in a game garage" switch leaves them out cleanly rather than showing an empty tab
  const seenOnly = countsFor(true, true);
  for (const cls of offroad) assert.ok(!seenOnly[cls], cls + ' should not be offered under "only seen" (garage_unseen)');

  // with Experimental off the off-road classes are hidden (unchanged gating), and on-road still fills
  const off = countsFor(false, false);
  for (const cls of offroad) assert.ok(!off[cls], cls + ' should be hidden with Experimental off');
  assert.ok(off['SUVs'] > 0 && listFor(false, false, 'SUVs') > 0, 'SUVs empty with Experimental off');

  console.log('ok');
`);
"""


def catalogue():
    r = g.read(with_compendium(tu._make_garage_save([])))
    return r['catalogue']


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Picker(unittest.TestCase):
    def test_classes_fill_in_node(self):
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(catalogue(), f)
            cat_path = f.name
        try:
            r = nodescript.run(['node', '-e', SCRIPT, str(UI), cat_path, json.dumps(OFFROAD_CLASSES)],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:] + r.stdout[-2000:])
            self.assertEqual(r.stdout.strip().splitlines()[-1], 'ok')
        finally:
            os.unlink(cat_path)


class Wiring(unittest.TestCase):
    """The counts and the list share one eligibility rule, so they can never drift apart again."""

    @classmethod
    def setUpClass(cls):
        cls.app = UI.read_text('utf-8')

    def test_shared_predicate_defined(self):
        self.assertIn('const gaPickable = (m, expOn, seen) =>', self.app)
        self.assertIn("&& (!seen || m.tag === 'garage_seen')", self.app)

    def test_counts_use_gaPickable(self):
        # the class nav's counts (gaAddCar) build from gaPickable with the active switches
        self.assertIn('const browse = X.models.filter(m => gaPickable(m, expOn, W.seen));', self.app)

    def test_list_uses_gaPickable(self):
        # the model list (gaFiltered) builds from the same gaPickable, then the class and the search on top
        self.assertIn('return X.models.filter(m => gaPickable(m, expOn, W.seen) && (!W.cls || m.class === W.cls)', self.app)


if __name__ == '__main__':
    unittest.main()
