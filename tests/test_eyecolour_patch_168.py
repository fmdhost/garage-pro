"""Regression (1.68.0, GitHub #694): the eye-colour save path was dropped server-side.

engine/savedit.apply consumes an 'eyeColour' edit (eyecolour.apply), and engine/app.py reads the save's eye colours into
the open bundle, but patch_edits never copied body['eyeColour'] into the edits it hands savedit. So saving an eye-colour
change on its own reached savedit with no eyeColour key and came back as no_change. This checks patch_edits now routes it
(plain, no xbox flag, since eyecolour._norm rejects any key but experimental and the characters), and still validates the
shape. npcWear is checked the same way, it shares the plain-passthrough pattern."""
import os
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app  # noqa: E402
import savedit  # noqa: E402

# A real story save with a worn eye kit that is in the curated list (its own eyes), so picking Blue is a genuine change.
# Read only; the end-to-end check is skipped when the save is not on this machine.
TEST_SAVE = '/home/helm/sandbox/release-148-tools/SARC0005-older-completion.dat'


class PatchEdits(unittest.TestCase):
    def test_eyecolour_routed(self):
        body = {'eyeColour': {'experimental': True, 'lucia': {'kit': 'deadbeef'}}}
        edits = app.patch_edits(body)
        self.assertEqual(edits.get('eyeColour'), body['eyeColour'])   # passed through verbatim, no xbox flag added

    def test_eyecolour_absent_when_not_sent(self):
        self.assertNotIn('eyeColour', app.patch_edits({'money': []}))

    def test_eyecolour_shape_validated(self):
        with self.assertRaises(ValueError):
            app.patch_edits({'eyeColour': ['lucia']})

    def test_npcwear_routed(self):
        body = {'npcWear': {'experimental': True, 'lucia': {'kits': [['10591fb9', '44e21c90']]}}}
        edits = app.patch_edits(body)
        self.assertEqual(edits.get('npcWear'), body['npcWear'])       # plain, no xbox flag
        self.assertNotIn('xbox', edits['npcWear'])


@unittest.skipUnless(os.path.exists(TEST_SAVE), 'the test save is not on this machine')
class EndToEnd(unittest.TestCase):
    """The whole no_change bug, end to end on a real save: the UI posts the eye-colour pick to /api/patch, app.patch_edits
    builds the edits, savedit.apply writes them. Before the #694 fix, patch_edits dropped eyeColour, so savedit saw no
    edit and the save came back no_change (empty log, no byte change). Here the pick (Lucia's own eyes -> Blue) must go
    all the way to a real write."""

    def setUp(self):
        with open(TEST_SAVE, 'rb') as f:
            self.b = f.read()

    def test_eyecolour_pick_writes_through_patch_edits(self):
        import eyecolour
        cur = eyecolour.read(self.b)['lucia']
        self.assertTrue(cur['on'])                                    # the save has a readable eye kit to change
        blue = '56fa904d'
        self.assertNotEqual(cur['current'], blue)                     # Blue is a genuine change from the worn kit
        # exactly what the Wardrobe posts when Blue is picked for Lucia
        body = {'eyeColour': {'experimental': True, 'lucia': {'kit': blue}}, 'money': [], 'ammo': [], 'stats': []}
        edits = app.patch_edits(body)
        self.assertEqual(edits.get('eyeColour'), body['eyeColour'])   # routed (the dropped step was the bug)
        out, log = savedit.apply(self.b, edits)
        self.assertNotEqual(out, self.b)                              # a real write, not no_change
        self.assertTrue(any(l.get('step') == 'eyecolour' for l in log))

    def test_dropping_eyecolour_reproduces_no_change(self):
        # the pre-fix shape: eyeColour never reached savedit -> empty log, no byte change -> no_change
        out, log = savedit.apply(self.b, {'money': [], 'ammo': [], 'stats': []})
        self.assertEqual(out, self.b)
        self.assertEqual(log, [])


if __name__ == '__main__':
    unittest.main()
