# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Import 3D models (engine/mmhq.py) and the Car Editor Studio's colour swatches (ui/app.js), after the security scan
of 24 December 2026.

A pack of car files is someone else's input: anyone can make one and hand it on. Two things it could do:

- Its colours reached the page as they were. The vehicle table's named colours and factory paint (gta6-table.json),
  or the ones of an index.json that came with the files, went into ui/mm-hq/index.json unchecked, and the studio wrote
  them into a style attribute. A "colour" that closed the attribute put markup of the pack's own into the page. Now the
  importer keeps a colour only as six hex digits (a bad one is dropped, the rest of the pack imports as before), and
  the studio writes a colour from the car files into a style attribute only after the same check (mmHex), which also
  covers an index.json imported before this and the colours of files that are copied whole (a car's swatches, game.json).
- The import took any folder. Pointed at Save Garage's data folder it put config.json, which holds the GarlicSaves
  sign-in, into ui/mm-hq, where the page can read it. Now the data folder, a folder or zip in it, and a folder whose
  files turn out to lie in it (a folder above it, a link into it) are refused as a folder that can't be read."""
import email.message
import io
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # nodescript.py, when run on its own
sys.path.insert(0, str(ROOT / 'engine'))
import app  # noqa: E402
import mmhq  # noqa: E402
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

NODE = shutil.which('node')
APP_JS = ROOT / 'ui' / 'app.js'
# what the scan's pack carried as a colour: it closes the attribute and the button, then adds a link over the whole page
MARKUP = ('000000" data-x="1"></button><a id="over" href="https://example.invalid/" style="position:fixed;inset:0">x</a>'
          '<img src="x" onerror="window.x=1"><button x="')
BAD = [MARKUP, 'f4f4f0;position:fixed', 'f4f4f0\n', ' f4f4f0', '#f4f4f0', 'f4f4f', 'f4f4f0f', 'gggggg', '', None, 0xf4f4f0, ['f4f4f0']]


def glb():
    j = json.dumps({'asset': {'version': '2.0'}, 'scenes': [{'nodes': []}], 'scene': 0}).encode()
    j += b' ' * (-len(j) % 4)
    return b'glTF' + struct.pack('<II', 2, 20 + len(j)) + struct.pack('<I', len(j)) + b'JSON' + j


def car_files(asset='growler'):
    """One car as a pack holds it: its body and its two lists."""
    return {asset + '.glb': glb(), asset + '.opts.json': json.dumps({'categories': [], 'factory': {}}).encode(),
            asset + '_parts.opts.json': json.dumps({'labels': {}, 'partGeometry': {}}).encode()}


def table(colours, palette=(), models=()):
    return json.dumps({'screens': [{'palette': list(palette), 'models': list(models), 'colours': list(colours)}]}).encode()


def write(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    return folder


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='sg-mmhq-'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ui = write(self.tmp / 'app' / 'ui', {'app.js': b''})
        self.data = write(self.tmp / 'user' / 'SaveGarage', {'config.json': b'{"garlicKey": "the sign-in"}'})
        self.addCleanup(mmhq.JOB.update, state='idle', stage='', done=0, total=0, error='', source='', result=None)

    def run_import(self, src, data=True):
        """Import src as the route does (data: the data folder is known, as it always is in the app) and wait for it."""
        mmhq.start(str(src), str(self.ui), self.data if data else None)
        for _ in range(1000):
            st = mmhq.status(str(self.ui))
            if st['state'] != 'running':
                return st
            time.sleep(0.01)
        self.fail('the import did not end')

    def index(self):
        return json.loads((self.ui / 'mm-hq' / 'index.json').read_text('utf-8'))

    def held(self):
        d = self.ui / 'mm-hq'
        return sorted(p.name for p in d.iterdir()) if d.is_dir() else []


class Colours(Import):
    GOOD = [{'id': 1, 'name': 'Alpine White', 'srgb': 'f4f4f0'}, {'id': 9, 'name': 'Red', 'srgb': 'C00000'}]

    def pack(self):
        colours = [self.GOOD[0]] + [{'id': 100 + i, 'name': 'Bad %d' % i, 'srgb': v} for i, v in enumerate(BAD)] + [self.GOOD[1]]
        palette = [{'i': 0, 'srgb': '101010'}, {'i': 1, 'srgb': MARKUP}, {'i': 2, 'srgb': 'f4f4f0;position:fixed'}]
        models = [{'asset': 'growler', 'factory': {'paint': {'P': {'palette': 0}, 'S': {'palette': 1}}}},
                  {'asset': 'other', 'factory': {'paint': {'P': {'palette': 2}}}}]
        return dict(car_files(), **{'gta6-table.json': table(colours, palette, models)})

    def check(self, st):
        self.assertEqual((st['state'], st['error']), ('done', ''), st)
        self.assertEqual(st['result']['cars'], 1, 'the pack imports: its car is there')
        idx = self.index()
        self.assertEqual(idx['colours'], self.GOOD, 'the two real colours, in their order; every other one dropped')
        self.assertEqual(idx['paint'], {'growler': {'P': '101010', 'S': ''}}, 'a bad layer is left empty, a car with no real one left out')
        text = (self.ui / 'mm-hq' / 'index.json').read_text('utf-8')
        for bit in ('<a ', 'onerror', 'position:fixed', 'example.invalid'):
            self.assertNotIn(bit, text)

    def test_a_bad_colour_is_dropped_and_the_rest_kept(self):
        self.check(self.run_import(write(self.tmp / 'pack', self.pack())))

    def test_the_same_from_a_zip(self):
        z = self.tmp / 'pack.zip'
        with zipfile.ZipFile(z, 'w') as zf:
            for name, data in self.pack().items():
                zf.writestr('pack/' + name, data)
        self.check(self.run_import(z))

    def test_an_index_that_came_with_the_files(self):
        seed = {'cars': {}, 'paint': {'growler': {'P': MARKUP, 'S': 'abcdef'}, 'other': {'P': MARKUP}, 'odd': 'f4f4f0'},
                'colours': [{'id': 1, 'name': 'Bad', 'srgb': MARKUP}, 'f4f4f0', {'id': 2, 'name': 'Good', 'srgb': '0a0B0c'}]}
        st = self.run_import(write(self.tmp / 'mm-hq', dict(car_files(), **{'index.json': json.dumps(seed).encode()})))
        self.assertEqual(st['state'], 'done', st)
        idx = self.index()
        self.assertEqual(idx['colours'], [{'id': 2, 'name': 'Good', 'srgb': '0a0B0c'}])
        self.assertEqual(idx['paint'], {'growler': {'P': '', 'S': 'abcdef'}})

    def test_an_earlier_imports_colours_are_checked_too(self):
        """A pack with no table keeps the colours of the import before it: the bad ones of an import made before this
        fix go at the next import."""
        write(self.ui / 'mm-hq', {'index.json': json.dumps({'cars': {}, 'paint': {'growler': {'P': MARKUP}},
                                                           'colours': [{'id': 1, 'name': 'Bad', 'srgb': MARKUP}, self.GOOD[0]]}).encode()})
        st = self.run_import(write(self.tmp / 'pack', car_files()))
        self.assertEqual(st['state'], 'done', st)
        self.assertEqual((self.index()['colours'], self.index()['paint']), ([self.GOOD[0]], {}))

    def test_what_a_colour_is(self):
        for v in ('f4f4f0', 'F4F4F0', '000000', 'AbCdEf'):
            self.assertEqual(mmhq._hex(v), v)
        for v in BAD:
            self.assertEqual(mmhq._hex(v), '', repr(v))
        self.assertEqual(mmhq._clean(None, None), ({}, []))
        self.assertEqual(mmhq._clean([1], {'a': 1}), ({}, []))


class DataFolder(Import):
    def refused(self, src):
        with self.assertRaises(mmhq.ImportError_) as e:
            mmhq.start(str(src), str(self.ui), self.data)
        self.assertEqual(str(e.exception), 'cant_read')
        self.assertEqual(mmhq.JOB['state'], 'idle', 'no import was started')
        self.assertEqual(self.held(), [])

    def test_the_data_folder_and_what_is_in_it(self):
        self.refused(self.data)
        self.refused(str(self.data) + os.sep)
        self.refused(self.data / '..' / 'SaveGarage')
        self.refused(write(self.data / 'packs' / 'cars', car_files()))
        z = self.data / 'pack.zip'
        with zipfile.ZipFile(z, 'w') as zf:
            for name, data in car_files().items():
                zf.writestr(name, data)
        self.refused(z)

    def test_through_a_link(self):
        link = self.tmp / 'elsewhere'
        try:
            os.symlink(self.data, link, target_is_directory=True)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest('no links here')
        self.refused(link)
        write(self.data / 'packs', car_files())
        self.refused(link / 'packs')

    def test_a_folder_above_it_gives_none_of_its_files(self):
        """<folder>/data is the data folder of a Save Garage run from its own folder, and <folder>/data/cars is one of the
        places the importer looks in."""
        root = self.tmp / 'SaveGarage'
        self.data = write(root / 'data', {'config.json': b'{"garlicKey": "the sign-in"}'})
        write(self.data / 'cars', dict(car_files(), **{'config.json': b'{"garlicKey": "the sign-in"}'}))
        st = self.run_import(root)
        self.assertEqual((st['state'], st['error']), ('error', 'cant_read'), st)
        self.assertEqual(self.held(), [])

    def test_a_folder_above_it_still_gives_its_own(self):
        """The Downloads folder with Save Garage unpacked in it and a pack next to it: the pack's files are not the data
        folder's, so this import works as it did."""
        down = self.tmp / 'Downloads'
        self.data = write(down / 'SaveGarage' / 'data', {'config.json': b'{"garlicKey": "the sign-in"}'})
        write(down / 'mm-hq', car_files())
        st = self.run_import(down)
        self.assertEqual((st['state'], st['result']['cars']), ('done', 1), st)
        self.assertNotIn('config.json', self.held())

    def test_a_link_into_it_is_refused(self):
        pack = write(self.tmp / 'pack', car_files())
        try:
            os.symlink(self.data / 'config.json', pack / 'config.json')
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest('no links here')
        st = self.run_import(pack)
        self.assertEqual((st['state'], st['error']), ('error', 'cant_read'), st)
        self.assertEqual(self.held(), [])

    def test_an_import_still_works(self):
        pack = write(self.tmp / 'Downloads' / 'pack', dict(car_files(), **{'part_1.glb': glb(), 'skin.webp': b'RIFF', 'notes.txt': b'x'}))
        st = self.run_import(pack)
        self.assertEqual((st['state'], st['error']), ('done', ''), st)
        self.assertEqual(st['result']['imported'], {'parts': 1, 'rims': 0, 'tyres': 0, 'plates': 0, 'textures': 1, 'cars': 1, 'files': 5})
        self.assertEqual(self.held(), ['growler.glb', 'growler.opts.json', 'growler_parts.opts.json', 'index.json', 'part_1.glb',
                                       'search.json', 'skin.webp'])
        self.assertEqual((self.ui / 'mm-hq' / 'growler.glb').read_bytes(), glb())
        again = self.run_import(self.ui / 'mm-hq')          # the web folder's own files, read again: nothing is copied
        self.assertEqual((again['state'], again['result']['kept']), ('done', 5), again)
        st = self.run_import(pack, data=False)              # mmhq.start without a data folder, as before
        self.assertEqual(st['state'], 'done', st)

    def request(self, body):
        data = json.dumps(body).encode()
        h = app.H.__new__(app.H)
        h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), '/api/mymods/hq/import', 'POST', 'HTTP/1.1'
        h.requestline = 'POST /api/mymods/hq/import HTTP/1.1'
        h.headers = email.message.Message()
        h.headers['Host'], h.headers['Content-Type'], h.headers['Content-Length'] = 'localhost', 'application/json', str(len(data))
        h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
        h.do_POST()
        head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
        return int(head.split()[1]), json.loads(answer)

    def test_the_route(self):
        pack = write(self.tmp / 'pack', car_files())
        with patch.object(app, 'UI', self.ui), patch.object(app, 'DATA', self.data), patch.object(app, 'TOKEN', ''):
            self.assertEqual(self.request({'path': str(self.data)}), (409, {'error': 'cant_read', 'detail': ''}))
            self.assertEqual(self.held(), [])
            status, answer = self.request({'path': str(pack)})
            self.assertEqual((status, answer['source']), (200, str(pack)))
            for _ in range(1000):
                if mmhq.status(str(self.ui))['state'] != 'running':
                    break
                time.sleep(0.01)
        self.assertEqual(mmhq.status(str(self.ui))['state'], 'done')
        self.assertIn('growler.glb', self.held())
        # the page has words for it already (ST_IMP_ERR): no new text
        self.assertIn("cant_read: 'That folder can’t be read.'", APP_JS.read_text('utf-8'))


# The studio's own code, cut out of ui/app.js and run with the colours a pack could hold.
PAGE = r"""
const assert = require('node:assert/strict');
const js = require('node:fs').readFileSync(process.argv[1], 'utf8');
const [MARKUP, BAD] = JSON.parse(process.argv[2]);
const take = (a, b) => { const i = js.indexOf(a), j = js.indexOf(b, i + a.length); assert.ok(i > 0 && j > i, a); return js.slice(i, j); };
const esc = new Function(take('const esc = v =>', '\n') + '; return esc;')();
const mmHex = new Function(take('const mmHex = c =>', '\n') + '; return mmHex;')();
const out = {};
// 1. what a colour is
for (const v of ['f4f4f0', 'F4F4F0', '000000', 'AbCdEf']) assert.equal(mmHex(v), v);
for (const v of BAD) assert.equal(mmHex(v), '', JSON.stringify(v));
// 2. the Paint tab's swatches (the sink of the report): only real colours are written, each with its own name
const T = x => x;
const MMHQ = {colours: [{name: 'Alpine White', srgb: 'f4f4f0'}, ...BAD.filter(v => !Array.isArray(v)).map((v, i) => ({name: 'Bad ' + i, srgb: v})),
  {name: 'Red', srgb: 'C00000'}]};
const paintTab = new Function('sw', 'paint', 'allSw', 'MMHQ', 'esc', 'mmHex', 'T', 'CH',
  'return `' + take('<div class="st-sw">${sw.map((c, i) =>', '</div>') + '</div>`;');
out.paint = paintTab(MMHQ.colours.map(c => '#' + c.srgb), '#C00000', true, MMHQ, esc, mmHex, T, null);
out.plain = paintTab(['#112233', 'red', '#11223', '#112233;x:y', MARKUP], null, false, MMHQ, esc, mmHex, T, null);
// 3. a swatch dot (a car's own swatches, game.json's tints): a bad colour never gets into the attribute
const dot = new Function('esc', 'mmHex', take('const dot = h =>', '\n') + '; return dot;')(esc, mmHex);
out.dots = [dot('aBc123'), ...BAD.map(v => dot(v))];
// 4. a list of colours as the studio draws it (stLightList: rows with a dot, or the grid of swatches)
const opts = [[1, 'Good', '00ff00'], ...BAD.filter(v => v).map((v, i) => [10 + i, 'Bad ' + i, v])];
while (opts.length < 8) opts.push([50 + opts.length, 'More', '123456']);
const stLightList = new Function('ST', 'ST_LIGHT', 'ST_PAINT_GRP', 'ST_DOOR_GRP', 'stLightNow', 'stLightFor', 'stLightSaved', 'stLightNone',
  'stLightOpts', 'stDoorIs', 'T', 'esc', 'mmHex', 'ic', 'nf', 'pmWrites',
  take('function stLightList(s, car, M) {', '\n  // ') + '; return stLightList;');
const draw = swList => stLightList({light: 'gA', swList}, [['Tints', 'A note.', [['gA', 'Glass tint']]]], ['', '', []], ['', '', []],
  () => ({w: 1}), () => opts, () => [1], () => 'Not set', () => opts, () => false, T, esc, mmHex, n => `<i-${n}>`, new Intl.NumberFormat('en'), () => true)
  ({file: 'f'}, {kind: 'car'}, {});
out.grid = draw(false);
out.rows = draw(true);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = nodescript.run([NODE, '-e', PAGE, str(APP_JS), json.dumps([MARKUP, BAD])], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-3000:]
        cls.out = json.loads(r.stdout)

    def clean(self, html):
        """No markup of a pack's own, and every style attribute holds one real colour (or none) and nothing else."""
        for bit in ('<a ', '<img', 'onerror', 'position:fixed', 'example.invalid', 'data-x='):
            self.assertNotIn(bit, html)
        styles = re.findall(r'style="([^"]*)"', html)
        for s in styles:
            self.assertRegex(s, r'^(--sw:#([0-9a-fA-F]{6})?|--n:\d+)$')
        return styles

    def test_the_paint_tab(self):
        h = self.out['paint']
        self.assertEqual(self.clean(h), ['--sw:#f4f4f0', '--sw:#C00000'])
        self.assertEqual(re.findall(r'data-rgb="([^"]*)"', h), ['#f4f4f0', '#C00000'])
        self.assertEqual(re.findall(r'title="([^"]*)"', h), ['Alpine White', 'Red'], 'each colour under its own name')
        self.assertEqual(h.count('<button'), 2)
        self.assertIn('st-swb is-on" data-act="ge-paint" data-rgb="#C00000"', h, 'the colour that is on is still marked')
        self.assertEqual(self.clean(self.out['plain']), ['--sw:#112233'], 'the 3D models\' own swatches go through the same check')

    def test_a_swatch_dot(self):
        dots = self.out['dots']
        self.assertEqual(dots[0], '<span class="st-swd" style="--sw:#aBc123"></span>')
        self.assertEqual(set(dots[1:]), {'', '<span class="st-swd" style="--sw:#"></span>'}, 'a colour that isn\'t one: a dot with no colour')

    def test_a_list_of_colours(self):
        for name in ('grid', 'rows'):
            h = self.out[name]
            styles = self.clean(h)
            self.assertIn('--sw:#00ff00', styles, name)
            self.assertIn('--sw:#', styles, 'a bad colour\'s swatch is drawn with no colour')
            self.assertIn('Bad 0', h, 'the option is still listed under its name')

    def test_every_swatch_of_the_car_files_goes_through_the_check(self):
        js = APP_JS.read_text('utf-8')
        sinks = re.findall(r'--sw:#\$\{([^}]*)\}', js)
        self.assertEqual(len(sinks), 9)
        for s in sinks:
            self.assertTrue(s.startswith('mmHex('), s)


if __name__ == '__main__':
    unittest.main()
