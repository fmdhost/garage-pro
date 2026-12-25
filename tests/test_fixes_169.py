"""1.69.0's smaller fixes, each with what a player saw:

  * GitHub #642: the street encounter reset could not be ticked (its action's name was the encrypted-save picker's too);
  * GitHub #666: a gun's Reset with an ammo or money change in the same edit was refused (save_stale_item);
  * GitHub #725: a transfer that ended before the PS5's list came was told as "No GTA VI save on this PS5";
  * GitHub #678: a data folder that can't be used ends with a sentence, not a traceback;
  * thegameburner: what's being sent said "0 body sliders", the summary having dropped the count."""
import pathlib
import re
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synth  # noqa: F401  (puts engine/ on the path)
import app
import featurelib as fl
import guns
import gungear
import items
import money
import savedit
from test_guns_copy_recipes import make_save
from test_variant_unlock_states import with_lists, POLYMER

JS = (pathlib.Path(__file__).resolve().parents[1] / 'ui' / 'app.js').read_text('utf-8')


class OneActionOneControl(unittest.TestCase):
    def test_the_encounter_switch_has_its_own_action(self):
        self.assertEqual(len(re.findall(r"if \(a === 'enc-pick'\)", JS)), 1)      # the encrypted-save picker's alone
        self.assertEqual(len(re.findall(r"if \(a === 'se-pick'\)", JS)), 1)
        self.assertIn('data-act="se-pick" data-family=', JS)
        self.assertNotIn('data-act="enc-pick" data-family=', JS)


class GunResetWithAnotherEdit(unittest.TestCase):
    def setUp(self):
        b = with_lists(make_save())
        gun = '%08x' % POLYMER
        b, _ = items.apply(b, {'add': [{'owner': 'lucia', 'item': gun}]})
        kits = [e['id'] for e in items.itemcatalog.ITEMS if e['k'] == 'weapon_kit' and not e.get('b') and gun in e.get('g', [])]
        self.b, _ = items.apply(b, {'add': [{'owner': 'lucia', 'item': k, 'gun': gun} for k in kits[:2]]})
        self.gun = gun

    def test_the_rows_named_by_index_are_edited_first(self):
        order = []
        real_core, real_gear = savedit._apply_core, gungear.apply
        with mock.patch.object(savedit, '_apply_core', side_effect=lambda *a: (order.append('core'), real_core(*a))[1]), \
                mock.patch.object(gungear, 'apply', side_effect=lambda *a, **k: (order.append('gear'), real_gear(*a, **k))[1]):
            out, _ = savedit.apply(self.b, {'gunGear': {'reset': [{'owner': 'lucia', 'gun': self.gun}]}})
        self.assertEqual(order, ['core', 'gear'])
        self.assertEqual(len(gungear.read(out)['lucia']['guns'][self.gun]['kits']), 1)

    def test_what_the_other_edit_loses_is_still_refused(self):
        with mock.patch.object(savedit, '_apply_core', side_effect=lambda b, e: (gungear.apply(b, {'reset': [{'owner': 'lucia', 'gun': self.gun}]})[0], [])):
            with self.assertRaises(Exception) as e:
                savedit.apply(self.b, {'gunGear': {'reset': [{'owner': 'lucia', 'gun': self.gun}]}})
        self.assertIn('weapons_lost', str(e.exception))


class TheListNeverCame(unittest.TestCase):
    """The end of download(): what is raised for a try that brought no list."""

    def run_it(self, r, cancelled=False):
        src = pathlib.Path(app.__file__).read_text('utf-8')
        at = src.index("    if r['nosave']:\n        raise Fail('no_gta_save')")
        block = src[at:src.index('    e = chosen_entry(entries, chosen', at)]
        ev = threading.Event()
        if cancelled:
            ev.set()
        scope = {'r': r, 'entries': r['entries'], 'Fail': app.Fail, 'CANCEL': ev}
        try:
            exec('if True:\n' + block, scope)
        except app.Fail as e:
            return e.args[0]
        return None

    def test_each_ending(self):
        self.assertEqual(self.run_it({'nosave': True, 'entries': []}), 'no_gta_save')
        self.assertEqual(self.run_it({'nosave': False, 'entries': []}, cancelled=True), 'cancelled')
        self.assertEqual(self.run_it({'nosave': False, 'entries': []}), 'download_failed')
        self.assertIsNone(self.run_it({'nosave': False, 'entries': [1]}))


class DataFolder(unittest.TestCase):
    def test_a_file_where_the_folder_belongs(self):
        with tempfile.NamedTemporaryFile() as f, mock.patch.object(app, 'DATA', pathlib.Path(f.name)), \
                mock.patch.object(app, 'already_running', return_value=False):
            with self.assertRaises(SystemExit) as e:
                app.main()
        self.assertIn("can't use its data folder " + f.name, str(e.exception))


class WorldReadsEachPartOnce(unittest.TestCase):
    """GitHub #691, #714: the armour values came from a walk of the whole looks section for every value."""

    def test_same_values_with_one_walk(self):
        import jsonedit as je
        import world
        src = pathlib.Path(world.__file__).read_text('utf-8')
        body = src[src.index('def read(b):'):src.index('def apply(b, edit):')]
        self.assertNotIn('je.get(looks,', body)
        self.assertTrue(je and world.read)


class Summary(unittest.TestCase):
    def test_the_counts_the_page_reads_are_kept(self):
        row = {'what': 'charlooks', 'label': 'x', 'sliders': 17, 'reset': True, 'confirmed': True, 'noDrawing': ['a'], 'custom': [{'hash': 'a'}]}
        got = app.summarize([row])[0]
        for k in ('sliders', 'reset', 'confirmed', 'noDrawing', 'custom'):
            self.assertEqual(got.get(k), row[k], k)


class UpdatesFollowTheDataFolder(unittest.TestCase):
    """GitHub #678: SAVEGARAGE_DATA moved the app's data folder but not the one the update step before it reads."""

    def test_one_folder_for_both(self):
        import updater
        with mock.patch.dict('os.environ', {'SAVEGARAGE_DATA': '/somewhere/else'}):
            for desktop in (False, True):
                self.assertEqual(updater.data_dir('/root/of/it', desktop, 'windows'), pathlib.Path('/somewhere/else'))
        with mock.patch.dict('os.environ'):
            import os
            os.environ.pop('SAVEGARAGE_DATA', None)
            self.assertEqual(updater.data_dir('/root/of/it', False), pathlib.Path('/root/of/it/data'))


if __name__ == '__main__':
    unittest.main()
