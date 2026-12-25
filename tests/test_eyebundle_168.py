"""1.68.0 (GitHub #681): an eye-colour pick the save's own look records cannot take must not sink the OTHER edits in the
same save. Before this fix, a single eye-colour FeatureError (no_eye_kit, bad_state, looks_layout, no_cache_room,
verify_failed, all common after an NPC swap) propagated through savedit._step and aborted the whole patch, so a money,
car or outfit edit made in the same pass was lost too, and the user saw the save "do nothing".

What is checked here, against a copy of the local decrypted Lucia save (read only; skipped when it is not on this
machine), with eyecolour.apply mocked to force each failure mode:
* bundled with a real money edit, a failing eye-colour pick is SKIPPED (logged), the money edit is saved, nothing raises;
* on its own, a failing eye-colour pick still SURFACES the specific reason (bad_state), not a silent no-op;
* a request-shape error (experimental_off) is never swallowed, even when bundled with another edit.
"""
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine on sys.path)

import eyecolour
import featurelib as fl
import money
import savedit

SAVES = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/'
LUCIA = SAVES + 'sdimg_SAVEDATASARC0000/SARC0000'


def _cash_edit(b, to):
    it = next(i for i in money.scan(b)['items'] if i['kind'] == 'cash')
    return {'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'], 'newValue': to}


@unittest.skipUnless(os.path.exists(LUCIA), 'the local decrypted save is not on this machine')
class Bundle(unittest.TestCase):
    def setUp(self):
        with open(LUCIA, 'rb') as f:
            self.lb = f.read()
        self.eye = {'experimental': True, 'lucia': {'kit': '56fa904d'}}

    def _money(self):
        it = next(i for i in money.scan(self.lb)['items'] if i['kind'] == 'cash')
        return [_cash_edit(self.lb, it['value'] + 12345)]

    def test_failing_eye_does_not_sink_money(self):
        with mock.patch.object(eyecolour, 'apply', side_effect=fl.FeatureError('bad_state')):
            out, log = savedit.apply(self.lb, {'money': self._money(), 'eyeColour': self.eye})
        self.assertNotEqual(out, self.lb, 'the money edit must still be written')
        self.assertTrue(any(e.get('what') == 'money' for e in log), 'the money edit is in the log')
        skip = [e for e in log if e.get('feature') == 'eyecolour' and e.get('skipped')]
        self.assertTrue(skip, 'the eye-colour pick is logged as skipped')
        self.assertIn('bad_state', skip[0]['label'])

    def test_each_skippable_reason_is_deferred_when_bundled(self):
        for code in ('no_eye_kit', 'bad_state', 'looks_layout', 'no_cache_room', 'verify_failed'):
            with mock.patch.object(eyecolour, 'apply', side_effect=fl.FeatureError(code)):
                out, log = savedit.apply(self.lb, {'money': self._money(), 'eyeColour': self.eye})
            self.assertNotEqual(out, self.lb, code)
            self.assertTrue(any(e.get('feature') == 'eyecolour' and e.get('skipped') for e in log), code)

    def test_failing_eye_alone_still_surfaces_the_reason(self):
        with mock.patch.object(eyecolour, 'apply', side_effect=fl.FeatureError('bad_state')):
            with self.assertRaises(money.SaveError) as cm:
                savedit.apply(self.lb, {'eyeColour': self.eye})
        self.assertEqual(str(cm.exception), 'bad_state')

    def test_request_error_is_never_swallowed(self):
        with mock.patch.object(eyecolour, 'apply', side_effect=fl.FeatureError('experimental_off')):
            with self.assertRaises(money.SaveError) as cm:
                savedit.apply(self.lb, {'money': self._money(), 'eyeColour': self.eye})
        self.assertEqual(str(cm.exception), 'experimental_off')


if __name__ == '__main__':
    unittest.main()
