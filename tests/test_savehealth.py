# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Save health check (engine/savehealth.py) and GET /api/health (health_view in engine/app_compare.py). Synthetic saves."""
import json
import unittest
from unittest.mock import patch

import synth  # noqa: F401  (puts engine/ on the path)
import invrepair
import money
import savedit
import savehealth as H
from test_platforms import money_jsav


def by_id(r):
    return {c['id']: c for c in r['checks']}


class Health(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.save = money_jsav(cash=500, bank=15000)

    def test_a_good_save_passes(self):
        r = H.check(self.save)
        self.assertTrue(r['ok'])
        self.assertIn(r['status'], ('ok', 'info'))
        c = by_id(r)
        self.assertEqual([x['id'] for x in r['checks']], ['structure', 'sections', 'padding', 'size', 'inventory', 'money'])
        for k in ('structure', 'sections', 'padding', 'size', 'money'):
            self.assertEqual(c[k]['status'], 'ok', (k, c[k]))
        self.assertEqual(sum(r['counts'].values()), 6)

    def test_extra_zeros_are_a_note(self):
        c = by_id(H.check(self.save + b'\0' * 40))
        self.assertEqual(c['padding']['status'], 'info')
        self.assertGreater(c['padding']['zeros'], c['padding']['expected'])

    def test_a_save_cut_short_fails(self):
        r = H.check(self.save[:len(self.save) // 2])
        self.assertFalse(r['ok'])
        self.assertEqual(r['status'], 'fail')
        self.assertEqual(by_id(r)['structure']['status'], 'fail')

    def test_garbage_fails_without_raising(self):
        r = H.check(b'not a save at all')
        self.assertEqual(r['status'], 'fail')
        self.assertEqual(len(r['checks']), 6)

    def test_too_big_for_an_autosave_warns(self):
        with patch.object(savedit, 'AUTOSAVE_MAX', 10):
            c = by_id(H.check(self.save))
        self.assertEqual(c['size']['status'], 'warn')

    def test_inventory_states(self):
        for state, want in (('ok', 'ok'), ('repairable', 'warn'), ('damaged', 'fail'), ('layout', 'info')):
            fake = {'characters': [{'name': 'Lucia', 'state': state, 'problems': {'dupes': 2} if state != 'ok' else {}}]}
            with patch.object(invrepair, 'read', lambda b, f=fake: f):
                c = by_id(H.check(self.save))['inventory']
            self.assertEqual(c['status'], want, state)
            self.assertIn('Lucia', c['detail'])

    def test_a_check_that_crashes_is_only_a_note(self):
        def boom(b):
            raise RuntimeError('nope')
        with patch.object(invrepair, 'read', boom):
            c = by_id(H.check(self.save))['inventory']
        self.assertEqual(c['status'], 'info')

    def test_money_below_zero_fails(self):
        real = money.scan(self.save)
        items = [dict(i) for i in real['items']]
        items[0]['value'] = -5
        with patch.object(money, 'scan', lambda b: dict(real, items=items)):
            r = H.check(self.save)
        self.assertEqual(by_id(r)['money']['status'], 'fail')
        self.assertFalse(r['ok'])

    def test_result_is_json(self):
        json.dumps(H.check(self.save))


class Endpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app
        cls.save = money_jsav(cash=500, bank=15000)

    def view(self, query, slots, session='test'):
        app = self.app
        by_name = {s['file']: s for s in slots}
        with patch.dict(app.STATE, {'session': session}), \
                patch.object(app, 'slot_by_file', lambda n: by_name.get(n)), \
                patch.object(app, 'slot_bytes', lambda s: s['data']):
            return app.health_view(query)

    def test_open_save(self):
        status, body = self.view({'file': ['memory1.dat']}, [{'file': 'memory1.dat', 'title': 'One', 'data': self.save}])
        self.assertEqual(status, 200)
        self.assertEqual((body['file'], body['title']), ('memory1.dat', 'One'))
        self.assertTrue(body['ok'])

    def test_not_open(self):
        status, body = self.view({'file': ['memory9.dat']}, [])
        self.assertEqual((status, body['error']), (404, 'no_slot'))

    def test_no_session(self):
        status, body = self.view({'file': ['memory1.dat']}, [{'file': 'memory1.dat', 'data': self.save}], session=None)
        self.assertEqual(status, 404)

    def test_route_is_wired(self):
        from appsource import app_source
        self.assertIn("'/api/health'", app_source())
