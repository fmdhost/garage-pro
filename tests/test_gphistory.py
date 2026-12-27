# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""engine/gphistory.py: the history of changes."""
import tempfile
import unittest
from pathlib import Path

import synth  # noqa: F401  (puts engine/ on the path)
import gphistory as H


class History(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_note_read_clear(self):
        H.note(self.d, 'edit', {'title': 'Lucia save', 'file': 'sdimg_a', 'account': 'secret'},
               [{'kind': 'bank', 'from': 20000, 'to': 999000000}, {'kind': 'stat', 'label': 'Vehicle added: Furia', 'to': 'added', 'evil': {'x': 1}}])
        H.note(self.d, 'sent', [{'title': 'Lucia save', 'file': 'sdimg_a'}])
        got = H.read(self.d)
        self.assertEqual([r['kind'] for r in got], ['sent', 'edit'])                    # newest first
        self.assertEqual(got[1]['saves'], [{'title': 'Lucia save', 'file': 'sdimg_a'}])   # nothing else about the save
        self.assertEqual(got[1]['changes'], [{'kind': 'bank', 'from': 20000, 'to': 999000000},
                                             {'kind': 'stat', 'label': 'Vehicle added: Furia', 'to': 'added'}])
        H.clear(self.d)
        self.assertEqual(H.read(self.d), [])

    def test_kept_short_and_never_raises(self):
        for i in range(H.KEEP + 60):
            H.note(self.d, 'edit', {'file': str(i)}, [{'kind': 'cash', 'from': i, 'to': i + 1}] * (H.CHANGES_MAX + 5))
        got = H.read(self.d)
        self.assertLessEqual(len(got), H.KEEP + 50)
        self.assertEqual(got[0]['saves'][0]['file'], str(H.KEEP + 59))
        self.assertEqual((len(got[0]['changes']), got[0]['more']), (H.CHANGES_MAX, 5))
        self.assertIsNone(H.note(Path(self.d) / 'a-file' / 'x', 'edit', None) if (Path(self.d) / 'a-file').write_text('x') else None)


if __name__ == '__main__':
    unittest.main()


class HistoryRouteBadBodies(unittest.TestCase):
    """27 Dec 2026 audit: POST /api/gp/history with a JSON list, string or number answered 500."""
    def test_only_an_object_asking_to_clear(self):
        src = (Path(__file__).resolve().parents[1] / 'engine' / 'app.py').read_text('utf-8')
        i = src.index("if path == '/api/gp/history':               # Garage Pro: empty the history")
        self.assertIn("if not isinstance(body, dict) or body.get('action') != 'clear':", src[i:i + 400])
