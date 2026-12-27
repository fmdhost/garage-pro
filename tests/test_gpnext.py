"""Garage Pro's What's next and Library panels (ui/gpnext.js, Dec 2026): they reach the page only through app.js's
window.GPHooks block, so a step they offer is picked by the same draft code the Completion and Trophies tabs use; every
100% line and every trophy has its Arabic words; the Tools bar opens both."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))


class GPNext(unittest.TestCase):
    js = (ROOT / 'ui' / 'gpnext.js').read_text('utf-8')
    app = (ROOT / 'ui' / 'app.js').read_text('utf-8')

    def keys(self, name):
        block = re.search(r'const %s = \{(.*?)\};' % name, self.js, re.S).group(1)
        return set(re.findall(r"(?:^|[\s,{])([a-z0-9_]+): '", block))

    def test_hooks_block_uses_the_tabs_own_picks(self):
        m = re.search(r'window\.GPHooks = Object\.freeze\(\{(.*?)\n  \}\);', self.app, re.S)
        self.assertTrue(m, 'GPHooks block')
        for call in ('setLine(file, key, on)', 'setStunts(file', 'setTrophy(file, t, on)', 'linePicked(file, key)', 'trophyPicked(file, t)',
                     'lineHeld(file, key)', 'EXP_LINES.has(key)', 'gaCarKey({model})', 'SGNpcFaces.url('):
            self.assertIn(call, m.group(1))
        self.assertLess(self.app.index('window.GPHooks'), self.app.rstrip().rindex('})();'))   # inside the page's own scope

    def test_every_line_has_arabic(self):
        picks = set(re.findall(r"^\s+([a-z0-9_]+): \['", re.search(r'const LINE_PICK = \{(.*?)\n  \};', self.app, re.S).group(1), re.M))
        self.assertTrue(picks)
        self.assertEqual(sorted(picks - self.keys('LINE_AR') - {'challenges2'}), [])

    def test_every_trophy_has_arabic(self):
        ids = set(re.findall(r"_[ns]\('([a-z0-9_]+)'", (ROOT / 'engine' / 'trophydata.py').read_text('utf-8')))
        self.assertEqual(len(ids), 55)
        self.assertEqual(sorted(ids - self.keys('TROPHY_AR')), [])

    def test_opened_from_the_tools_bar(self):
        gp = (ROOT / 'ui' / 'garagepro.js').read_text('utf-8')
        self.assertIn("['#gp-next',", gp)
        self.assertIn("['#gp-library',", gp)
        self.assertIn('<script defer src="gpnext.js"></script>', (ROOT / 'ui' / 'index.html').read_text('utf-8'))

    def test_no_inline_handlers(self):          # the page's CSP has no 'unsafe-inline' for scripts
        self.assertNotRegex(self.js, r'\son[a-z]+="')

    def test_nothing_is_written_by_the_panels(self):
        self.assertNotRegex(self.js, r"method:\s*'(POST|PUT|DELETE)'")   # reads only: Save edits writes, as always


if __name__ == '__main__':
    unittest.main()


class OwnClassNames(unittest.TestCase):
    def test_no_bare_class_save_garage_already_styles(self):
        # 27 Dec 2026, on the Mac: .people (a measure) and .round (a column of a disc and a label) are Save Garage's own,
        # so the Library's grid took two thirds of the sheet and its letters sat at the top of their circles
        js = (ROOT / 'ui' / 'gpnext.js').read_text('utf-8')
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        used = set()
        for attr in re.findall(r'class="([^"$]*)"', js):
            used.update(attr.split())
        for attr in re.findall(r"\? '([a-z-]+)' : '([a-z-]+)'", js):
            used.update(attr)
        allowed = {'btn', 'small', 'ghost', 'primary', 'pick', 'num', 'add', 'yes', 'is-picked'}   # the page's buttons and digits
        clash = sorted(c for c in used - allowed if not c.startswith('gpx') and re.search(r'(^|[\s,>+~(])\.%s([\s,:.{>\[)]|$)' % re.escape(c), css, re.M))
        self.assertEqual(clash, [])


class NoInlineHandlers(unittest.TestCase):
    def test_pages_have_no_inline_handlers(self):
        # the pages' CSP (script-src 'self') blocks them: packs.html's onsubmit="return false" only logged errors
        found = []
        for f in sorted((ROOT / 'ui').glob('*.html')):
            found += ['%s: %s' % (f.name, m) for m in re.findall(r'\son[a-z]+="[^"]*"', f.read_text('utf-8'))]
        self.assertEqual(found, [])
