"""Garage Pro (gp-ebadf, Dec 2026): on the Windows app, choosing a PS5 answered "internal / POST /api/console: OSError in
write_text: OSError(9, 'Bad file descriptor')". The write that failed only remembers the PS5 used last
(last_console.json), so it must never stop the console being chosen; descriptors 0, 1 and 2 are repaired on Windows too,
so no file the app opens lands on one of them; and the Windows updater starts the new version with no handle of its log."""
import errno
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import gpupdate
import stdfds

CONSOLE = {'hostId': 'C0151B94DE35', 'host': '192.0.2.10', 'name': 'PS5', 'firmware': '14230000'}


class LastConsole(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = mock.patch.object(app, 'DATA', Path(self.tmp.name))
        self.data.start()

    def tearDown(self):
        self.data.stop()
        self.tmp.cleanup()

    def test_written(self):
        self.assertTrue(app.remember_last_console('192.168.1.50'))
        self.assertEqual(json.loads((Path(self.tmp.name) / 'last_console.json').read_text('utf-8')), {'host': '192.168.1.50'})

    def test_tried_again_then_written(self):
        real = app.write_private
        calls = []

        def flaky(path, text):
            calls.append(path)
            if len(calls) == 1:
                raise OSError(errno.EBADF, 'Bad file descriptor')
            return real(path, text)
        with mock.patch.object(app, 'write_private', flaky), mock.patch.object(app.time, 'sleep'):
            self.assertTrue(app.remember_last_console('192.168.1.50'))
        self.assertEqual(len(calls), 2)

    def test_a_write_that_keeps_failing_never_stops_choosing_the_console(self):
        def bad(path, text):
            raise OSError(errno.EBADF, 'Bad file descriptor')
        with mock.patch.object(app, 'write_private', bad), mock.patch.object(app.time, 'sleep'), \
                mock.patch.object(app, 'refresh_paired'), mock.patch.object(app, 'restore_session'), \
                mock.patch.object(app, 'sweep_recoveries'), mock.patch.object(app, 'console_answer', lambda c: c):
            app._select_console(dict(CONSOLE))         # no OSError
        self.assertEqual(app.STATE['console']['host'], CONSOLE['host'])


class StdFds(unittest.TestCase):
    def test_repair_runs_on_windows_too(self):
        with mock.patch.object(stdfds.os, 'name', 'nt'), mock.patch.object(stdfds, 'broken', lambda fd: False):
            self.assertEqual(stdfds.repair(), [])     # nothing broken: nothing done, but it looked (no early return)
        src = Path(stdfds.__file__).read_text('utf-8')
        self.assertNotIn("if os.name == 'nt':\n        return []", src)

    @unittest.skipIf(os.name == 'nt', 'closes a real descriptor')
    def test_a_closed_descriptor_becomes_devnull(self):
        saved = os.dup(0)
        try:
            os.close(0)
            self.assertTrue(stdfds.broken(0))
            self.assertIn(0, stdfds.repair((0,)))
            self.assertFalse(stdfds.broken(0))
        finally:
            os.dup2(saved, 0)
            os.close(saved)


class Relaunch(unittest.TestCase):
    def test_new_version_starts_without_the_log_as_its_output(self):
        line = [l for l in gpupdate.INSTALL_CMD.splitlines() if 'GaragePro.exe' in l and l.lstrip().startswith('if')]
        self.assertEqual(len(line), 1)
        self.assertIn('<nul >nul 2>nul', line[0])


if __name__ == '__main__':
    unittest.main()
