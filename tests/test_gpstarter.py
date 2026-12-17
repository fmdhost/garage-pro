# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Ready-made saves (engine/gpstarter.py, POST /api/gp/starter, GET /api/gp/starters)."""
import gzip
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import gpstarter as S
import missions
import money
import savehealth
import xboxsave

ROOT = Path(__file__).resolve().parents[1]


class Starters(unittest.TestCase):
    def test_end_of_the_road(self):
        j = S.read('end-of-the-road')
        xboxsave.check_jsav(j)
        self.assertEqual(savehealth.check(j)['status'], 'ok')
        m = missions.read(j)
        self.assertEqual((m['percent'], m['chapter']), (100.0, 5))
        self.assertTrue(all(x['done'] for x in m['missions']))
        self.assertEqual(len(m['missions']), S.BY_ID['end-of-the-road']['missions'])
        bank = [i['value'] for i in money.scan(j)['items'] if i['kind'] == 'bank']
        self.assertEqual(bank, [999000000])                         # as its page says

    def test_listing(self):
        l = S.listing()
        self.assertEqual([x['id'] for x in l], ['end-of-the-road'])
        self.assertTrue(l[0]['available'])
        self.assertNotIn('sha256', l[0])
        self.assertIn('LibertyCity', l[0]['source']['site'])

    def test_damaged_and_missing(self):
        d = Path(tempfile.mkdtemp())
        (d / 'assets' / 'starter-saves').mkdir(parents=True)
        self.assertFalse(S.listing(d)[0]['available'])
        with self.assertRaises(S.StarterError) as e:
            S.read('end-of-the-road', d)
        self.assertEqual(e.exception.code, 'missing')
        (d / 'assets' / 'starter-saves' / 'end-of-the-road.jsav.gz').write_bytes(gzip.compress(b'JSAV not this'))
        with self.assertRaises(S.StarterError) as e:
            S.read('end-of-the-road', d)
        self.assertEqual(e.exception.code, 'damaged')
        with self.assertRaises(S.StarterError):
            S.read('nope')

    def test_packaged_layout(self):
        d = Path(tempfile.mkdtemp())
        (d / 'starter-saves').mkdir()
        src = ROOT / 'assets' / 'starter-saves' / 'end-of-the-road.jsav.gz'
        (d / 'starter-saves' / src.name).write_bytes(src.read_bytes())
        self.assertTrue(S.read('end-of-the-road', d).startswith(b'JSAV'))

    def test_the_xbox_steps_take_it(self):
        # Open a save from this computer (POST /api/platform/inspect) takes it as a save to put in a slot
        import platforms
        r = platforms.inspect('memory.dat', S.read('end-of-the-road'))
        self.assertTrue(r['supported'])
        self.assertTrue(any(x['supported'] for x in r['saves']))

    def test_xbox_button(self):
        js = (ROOT / 'ui' / 'xbox-download.js').read_text()
        self.assertIn('id="xbox-place-starter"', js)
        self.assertIn("fetch('/api/gp/starter-file?id=end-of-the-road'", js)
        self.assertIn("placeOpen(await r.blob(),'memory.dat')", js)
        self.assertIn("e.target.closest('#xbox-place-starter')", js)

    def test_wired_and_bundled(self):
        from appsource import app_source
        src = app_source()
        self.assertIn("if urlsplit(self.path).path == '/api/gp/starter':", src)
        self.assertIn("if path == '/api/gp/starters':", src)
        self.assertIn("if path == '/api/gp/starter-file':", src)
        for script, piece in (('build_macos.sh', 'assets/starter-saves:starter-saves'), ('build_linux.sh', 'assets/starter-saves:starter-saves'),
                              ('build_windows.bat', 'assets\\starter-saves;starter-saves')):
            text = (ROOT / 'scripts' / script).read_text()
            self.assertIn(piece, text, script)
            self.assertIn('--hidden-import gpstarter', text, script)


if __name__ == '__main__':
    unittest.main()
