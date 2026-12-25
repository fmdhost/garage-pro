"""Find a feature, by the words players used on Discord on 23 and 24 Dec 2026 when they couldn't find a place ("where is
advanced options in outfit editor to put in code", "how do i move a car to another garage", "How do I import this"). Eye
colour and Add a character (Kerosene) had no entry at all. A plural finds the singular, and a sentence that finds nothing
is tried again without its small words. The search runs under Node."""
import json
import unittest
from pathlib import Path

import nodescript

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
WANT = {'advanced editor': 'Outfit editor', 'where do i put the outfit code': 'Outfit editor', 'insert code': 'Outfit editor',
        'how do i move a car to another garage': 'Your garages', 'how to import npc': 'Add a character (Kerosene)',
        'add a character': 'Add a character (Kerosene)', 'eye color': 'Eye colour', 'safe maximum': 'Bank account',
        'insufficient funds': 'Bank account', 'hair codes': 'Custom hash', 'bigger wheels': 'Car Editor Studio',
        'chains': 'Clothing & style', 'eyelashes': 'Barber', 'unlock whole map': 'Map', 'car code': 'Import a shared car'}


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i + len(a))]


def search(queries):
    src = 'const T = x => x, HELP = [];\n' + between("  const W_EDIT = 'Edit', W_WD", '  let findDlg = null')
    src += '\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(q => findResults(q).map(e => e.t))))'
    out = nodescript.run(['node', '-e', src, json.dumps(queries)], capture_output=True, text=True, check=True).stdout
    return dict(zip(queries, json.loads(out)))


class PlayersWords(unittest.TestCase):
    def test_each_finds_its_place(self):
        got = search(list(WANT))
        for q, title in WANT.items():
            self.assertIn(title, got[q][:3], q)

    def test_words_that_mean_nothing_still_find_nothing(self):
        got = search(['zzqx', 'how do i zzqx', 'where is the'])
        self.assertEqual((got['zzqx'], got['how do i zzqx']), ([], []))

    def test_the_new_entries_open_what_is_on_the_page(self):
        self.assertIn('data-keep="nsAddcFold"', JS)
        self.assertIn("{tab: 'npcswap', open: 'nsAddcFold', find: 'Add a character (Kerosene)'}", JS)
        self.assertIn("${esc('Eye colour')}</h3>", JS)
        self.assertIn('<div class="wd-eyes">${wdEyesStage(s, who)}</div>', JS)


if __name__ == '__main__':
    unittest.main()
