# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The Outfit editor's save card and the outfit number (flag), 1.69.0 (#outfit-support, 23 December 2026): a player was told
to set the flag back to 0 under an outfit whose flag was 0. The check looks at every edited outfit, and the card put another
outfit's refusal on the open one. A flag also no longer goes along when a copied outfit is changed."""
import json
import pathlib
import shutil
import subprocess
import unittest

APP = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text(encoding='utf-8')
A, B = '11111111', '22222222'


def cut(start, end='\n  }\n'):
    i = APP.index(start)
    return APP[i:APP.index(end, i) + len(end)]


STUB = """
let DRAFT = {}, GONE = false;
const OE = {data: {}, sel: {}, check: {}, hist: {}}, S = {};
const draftOf = f => DRAFT[f] ||= {};
const oeStaged = () => null, ofClears = () => [], ofPlaces = () => ({}), ofPicks = () => [], ofSetDraft = () => {}, ofTrim = () => {};
const oeGone = () => GONE, oeAutoCheck = () => {}, toast = () => {};
"""
FNS = [cut('  const oeChar = (file, who) =>', ';\n'), cut('  const oeDraft = (file, who) =>', '{slots: {}}; };\n'),
       cut('  const oeOrig = (c, slot) =>', 'flag: x.flag}; };\n'),
       cut('  const oeNow = (file, who, c, slot) =>', 'oeOrig(c, slot); };\n'),
       cut('  const oeSnap = (file, reclear = null) =>', ';\n'), cut('  const oeSame = (a, b) =>', ';\n'),
       cut('  function oeSet(file, who, slot, target) {'), cut('  function oeCopyOf(c, from, to, t) {'),
       cut('  function oeErrWhere(e) {'), cut('  function oeBlockElsewhere(file, who, sel, code) {')]


@unittest.skipUnless(shutil.which('node'), 'node is not on this computer')
class Flag(unittest.TestCase):
    def js(self, body):
        slots = [{'slot': A, 'empty': False, 'label': 'cbe62f7c', 'flag': 2, 'kits': [{'id': 'aa', 'state': 's'}, {'id': 'bb', 'state': 's'}]},
                 {'slot': B, 'empty': True, 'label': '00000000', 'flag': 0, 'kits': []}]
        src = STUB + ''.join(FNS) + "OE.data.f = {characters: [{key: 'jason', slots: %s}]};\nconst c = oeChar('f', 'jason');\n" % json.dumps(slots) + \
            'const out = (() => {%s})(); console.log(JSON.stringify(out ?? null));' % body
        r = subprocess.run(['node', '-e', src], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_refusal_of_another_outfit_is_not_put_on_the_open_one(self):
        ch = "OE.check.f = {refused: 'unverified_flag', detail: null, field: 'jason:%s'};" % A
        e = self.js(ch + "return oeBlockElsewhere('f', 'jason', '%s', 'unverified_flag');" % B)
        self.assertEqual((e['code'], e['field'], e['slot']), ('save_unverified_flag', 'jason:' + A, 'f'))
        self.assertIsNone(self.js(ch + "return oeBlockElsewhere('f', 'jason', '%s', 'unverified_flag');" % A))
        self.assertIsNotNone(self.js(ch + "return oeBlockElsewhere('f', 'lucia', '%s', 'unverified_flag');" % A))   # the other character's
        self.assertIsNone(self.js("OE.check.f = {refused: 'request_failed'}; return oeBlockElsewhere('f', 'jason', '%s', 'request_failed');" % B))

    def test_findings_of_another_outfit(self):
        ch = "OE.check.f = {problems: {jason: {'%s': ['unknown_state'], '%s': []}}};" % (A, B)
        self.assertEqual(self.js(ch + "return oeBlockElsewhere('f', 'jason', '%s', 'unknown_state');" % B)['field'], 'jason:' + A)
        self.assertIsNone(self.js(ch + "return oeBlockElsewhere('f', 'jason', '%s', 'unknown_state');" % A))

    def test_the_flag_of_a_copy(self):
        copy = "const t = oeNow('f', 'jason', c, '%s'); oeSet('f', 'jason', '%s', oeCopyOf(c, '%s', '%s', t));" % (A, B, A, B)
        now = "return oeNow('f', 'jason', c, '%s');" % B
        self.assertEqual(self.js(copy + now)['flag'], 2)                    # the whole record: the engine takes it
        edit = "const x = oeNow('f', 'jason', c, '%s'); oeSet('f', 'jason', '%s', {...x, kits: x.kits.slice(1)});" % (B, B)
        self.assertEqual(self.js(copy + edit + now)['flag'], 0)
        first = "const y = oeNow('f', 'jason', c, '%s'); oeSet('f', 'jason', '%s', {...y, kits: y.kits.slice(1)});" % (A, A)
        self.assertEqual(self.js(first + "return oeNow('f', 'jason', c, '%s');" % A)['flag'], 2)     # its own slot keeps it
        self.assertEqual(self.js(first + copy + now)['flag'], 0)
        typed = "const z = oeNow('f', 'jason', c, '%s'); oeSet('f', 'jason', '%s', {...z, flag: 5});" % (A, A)
        self.assertEqual(self.js(typed + "return oeNow('f', 'jason', c, '%s');" % A)['flag'], 5)     # typed in: left to the check
        self.assertEqual(self.js("return oeCopyOf(undefined, null, '%s', oeNow('f', 'jason', c, '%s'));" % (A, A))['flag'], 0)   # into another save

    def test_the_card_uses_it(self):
        self.assertIn('${other ? oeElsewhereProblem(other) : oeSaveProblem(block[0]', APP)
        card = cut('  const oeElsewhereProblem = e =>', ';\n')
        self.assertIn('oeErrHtml(e)', card)
        self.assertIn('oeErrFix(e)', card)
        self.assertIn('oeCopyOf(c, sel, el.value, t)', APP)


if __name__ == '__main__':
    unittest.main()
