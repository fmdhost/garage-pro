"""The World card must stage the time shown in both inputs, or no time at all."""
import pathlib
import shutil
import unittest

import nodescript


@unittest.skipUnless(shutil.which('node'), 'requires Node')
class ClockInputs(unittest.TestCase):
    def test_invalid_pair_and_correction(self):
        src = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')
        start = src.index('  function onWorld(el) {')
        handler = src[start:src.index('\n  }', start) + len('\n  }')]
        script = r"""
const assert = require('node:assert/strict');
const S = {slot:'sample', world:{sample:{clock:{hour:9, minute:35}}}};
const draft = {world:{health:80}}, draftOf = () => draft, slotOf = file => ({file});
const renderPending = () => {}, renderCounts = () => {};
const input = (world, value) => ({dataset:{world}, value,
  get valueAsNumber() { return this.value === '' ? NaN : Number(this.value); },
  setAttribute(k,v) { this[k] = v; }, closest() { return null; }});
const hour = input('hour','9'), minute = input('minute','35');
const $ = id => ({'#w-hour':hour, '#w-min':minute})[id], $$ = () => [hour,minute];
function edit(field, value) { field.value = value; onWorld(field); }
edit(hour,'12');
assert.deepEqual(draft.world.time, {hour:12,minute:35});
edit(hour,'24');
assert.equal(draft.world.time, undefined);
edit(minute,'17');
assert.equal(draft.world.time, undefined);
assert.equal(hour['aria-invalid'], 'true');
edit(hour,'23');
assert.deepEqual(draft.world.time, {hour:23,minute:17});
assert.equal(hour['aria-invalid'], 'false');
for (const value of ['', '-1', '2.5']) {
  edit(hour,value);
  edit(minute,'59');
  assert.equal(draft.world.time, undefined);
  assert.equal(hour['aria-invalid'], 'true');
}
edit(hour,'23');
assert.deepEqual(draft.world.time, {hour:23,minute:59});
for (const value of ['', '60', '-1', '1.5']) {
  edit(minute,value);
  edit(hour,'0');
  assert.equal(draft.world.time, undefined);
  assert.equal(minute['aria-invalid'], 'true');
}
edit(minute,'00');
assert.equal(minute['aria-invalid'], 'false');
assert.deepEqual(draft.world.time, {hour:0,minute:0});
edit(hour,'9');
edit(minute,'35');
assert.deepEqual(draft.world, {health:80});
"""
        result = nodescript.run(['node', '-e', handler + '\n' + script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
