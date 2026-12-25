"""1.69.0: the way back into VODKA after Save edits (Discord, snowentao, 24 Dec 2026: edits saved on the computer, VODKA's
folder never written). The bar says VODKA doesn't have the edits yet and leads to Put it in VODKA's saves; a VODKA save
keeps the editor for a file on this computer when Xbox is the console chosen; the Xbox page offers VODKA too."""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui/app.js').read_text('utf-8')
XBOX = (ROOT / 'ui/xbox-download.js').read_text('utf-8')
LINE = 'VODKA doesn’t have them yet. Close VODKA, then put the save in VODKA’s saves.'


def node(js):
    return subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True, timeout=30).stdout.strip()


class VodkaBack(unittest.TestCase):
    def test_a_vodka_save_never_takes_the_xbox_cloud_way(self):
        code = '\n'.join(re.search(r'  const %s = .*\n' % n, APP).group(0) for n in ('vodkaSave', 'xboxUI'))
        out = json.loads(node("""
let platform = 'xbox'; const window = {SGPlatformChoice: {getPlatform: () => platform}}; const S = {state: null};
%s
const r = [xboxUI()];
for (const st of [{localEdit: true, platform: {source: 'vodka'}}, {localEdit: true, platform: {source: 'xbox'}},
                  {localEdit: false, platform: {source: 'vodka'}}, {localEdit: true, platform: null}]) { S.state = st; r.push(xboxUI()); }
platform = 'playstation'; r.push(xboxUI());
console.log(JSON.stringify(r));""" % code))
        self.assertEqual(out, [True, False, True, True, True, False])

    def test_the_bar_says_where_the_edits_are_and_leads_on(self):
        self.assertGreaterEqual(APP.count(LINE), 2)            # the bar and the note that the edits are saved
        bar = APP.index("st.localEdit && !isDirty && vodkaSave()")
        self.assertLess(bar, APP.index('Export the file, or prepare to send it to the PS5.'))
        self.assertIn('data-act="vodka-goto"', APP[bar:bar + 1200])
        self.assertIn("if (a === 'vodka-goto') { vodkaGoto(); return; }", APP)
        go = APP[APP.index('function vodkaGoto()'):APP.index('async function vodkaOpen(b)')]
        self.assertIn("platState('local').dest = 'vodka'", go)

    def test_the_xbox_page_offers_vodka_with_its_key_file_known(self):
        self.assertIn('vodka: () => vodkaConnect()', APP)
        self.assertIn("bridge.vodka?.()||''", XBOX)
        load = APP[APP.index('function vodkaLoad(again)'):APP.index('const vodkaHere = ')]
        self.assertIn('platLoad();', load)
        self.assertIn('platStatus = s; vodkaRedraw();', APP)    # Open isn't left disabled once the key file is known

    def test_every_language_has_the_line(self):
        for p in sorted((ROOT / 'ui/i18n').glob('*.json')):
            d = json.loads(p.read_text('utf-8'))
            self.assertIn('VODKA', d.get(LINE, ''), p.name)
            self.assertNotEqual(d[LINE], LINE, p.name)


if __name__ == '__main__':
    unittest.main()
