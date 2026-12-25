"""1.68.0 (GitHub #681 extended): an experimental LOOK edit the save cannot take (a charLooks swap or an npcWear piece
that fails the round-trip verify) must not sink the OTHER edits bundled in the same save.

Before this, a charLooks or npcWear SaveError('verify_failed') (and looks_layout, no_cache_room, no_active_outfit, the
"save cannot take it" set, all common after an NPC swap) propagated through savedit._step and aborted the whole patch,
surfaced as save_verify_failed. A body-slider, outfit or money edit made in the same pass was thrown away, and a user
who had already deleted the console save to send back was left stranded (dari.anis, 1.67.0). Now each such step is
deferred: skipped with a note, the rest saved; if it was the only edit, its reason is still surfaced. A request-shape
or wrong-pick error (experimental_off, not_compatible, ...) is never swallowed.

Checked against a copy of the local decrypted Lucia save (read only; skipped when it is not on this machine), with the
look module's apply mocked to force the failure.
"""
import os
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401

import charlooks
import featurelib as fl
import money
import npcwear
import savedit

SAVES = '/home/helm/projects/gta-6-save/research_scratch/local_save_structure/data/decrypted-original/'
LUCIA = SAVES + 'sdimg_SAVEDATASARC0000/SARC0000'


@unittest.skipUnless(os.path.exists(LUCIA), 'the local decrypted save is not on this machine')
class Bundle(unittest.TestCase):
    def setUp(self):
        with open(LUCIA, 'rb') as f:
            self.lb = f.read()

    def _money(self):
        it = next(i for i in money.scan(self.lb)['items'] if i['kind'] == 'cash')
        return [{'inv': it['inv'], 'idx': it['idx'], 'kind': it['kind'], 'value': it['value'], 'newValue': it['value'] + 54321}]

    def test_failing_charlooks_does_not_sink_money(self):
        for code in ('verify_failed', 'looks_layout', 'no_cache_room', 'bad_state', 'no_active_outfit'):
            with mock.patch.object(charlooks, 'apply', side_effect=fl.FeatureError(code)):
                out, log = savedit.apply(self.lb, {'money': self._money(),
                                                   'charLooks': {'experimental': True, 'lucia': {'preset': 'deadbeef'}}})
            self.assertNotEqual(out, self.lb, code)
            self.assertTrue(any(e.get('what') == 'money' for e in log), code)
            self.assertTrue(any(e.get('feature') == 'charlooks' and e.get('skipped') for e in log), code)

    def test_failing_npcwear_does_not_sink_money(self):
        with mock.patch.object(npcwear, 'apply', side_effect=fl.FeatureError('verify_failed')):
            out, log = savedit.apply(self.lb, {'money': self._money(),
                                               'npcWear': {'experimental': True, 'lucia': {'kits': [['10591fb9', '44e21c90']]}}})
        self.assertNotEqual(out, self.lb)
        self.assertTrue(any(e.get('what') == 'money' for e in log))
        skip = [e for e in log if e.get('feature') == 'npcwear' and e.get('skipped')]
        self.assertTrue(skip and 'verify_failed' in skip[0]['label'])

    def test_failing_look_alone_still_surfaces_reason(self):
        with mock.patch.object(charlooks, 'apply', side_effect=fl.FeatureError('verify_failed')):
            with self.assertRaises(money.SaveError) as cm:
                savedit.apply(self.lb, {'charLooks': {'experimental': True, 'lucia': {'preset': 'deadbeef'}}})
        self.assertEqual(str(cm.exception), 'verify_failed')

    def test_request_error_is_never_swallowed(self):
        with mock.patch.object(npcwear, 'apply', side_effect=fl.FeatureError('not_compatible')):
            with self.assertRaises(money.SaveError) as cm:
                savedit.apply(self.lb, {'money': self._money(),
                                        'npcWear': {'experimental': True, 'lucia': {'kits': [['10591fb9', '44e21c90']]}}})
        self.assertEqual(str(cm.exception), 'not_compatible')


if __name__ == '__main__':
    unittest.main()
