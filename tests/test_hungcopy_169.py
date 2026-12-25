"""hungcopy-169: a start while something that never answers holds Save Garage's port (Discord, 23 Dec 2026: a black page
that loaded for hours, on Windows, however often Save Garage was started again)."""
import json, os, pathlib, socket, subprocess, sys, tempfile, threading, time, types, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'vendor')]
import app

START = '''
import sys, threading, time, urllib.request
sys.path[:0] = [%(engine)r, %(vendor)r]
sys.argv = ['main.py', '--open']
import app
app.PORT, app.SLOW_COPY = %(port)d, 1
opened = []
app.open_browser = opened.append
app.UPDATER.start = lambda *a, **k: None
app.account_check = lambda *a, **k: None
threading.Thread(target=app.main, daemon=True).start()
for _ in range(200):
    if opened:
        break
    time.sleep(0.1)
with urllib.request.urlopen(opened[0] + '/api/state', timeout=10) as r:
    print('OPENED', opened[0], r.status, app.os.environ.get('SAVEGARAGE_PORT'), flush=True)
'''


def start(port):
    with tempfile.TemporaryDirectory() as home:
        env = {k: v for k, v in os.environ.items() if not k.startswith('SAVEGARAGE_')}
        env.update(HOME=home, XDG_DATA_HOME=home, SAVEGARAGE_DESKTOP='1')
        code = START % {'engine': str(ROOT / 'engine'), 'vendor': str(ROOT / 'vendor'), 'port': port}
        got = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, timeout=90)
        return got.stdout + got.stderr


class PortTaken(unittest.TestCase):
    def test_a_copy_that_hangs_is_left_alone_and_the_page_opens(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            s.listen(5)                                     # accepts, never answers
            port = s.getsockname()[1]
            out = start(port)
        line = next((x for x in out.splitlines() if x.startswith('OPENED')), out)
        self.assertRegex(line, r'^OPENED http://127\.0\.0\.1:\d+ 200 \d+$')
        used = int(line.split()[1].rsplit(':', 1)[1])
        self.assertTrue(port < used <= port + 16, line)
        self.assertEqual(line.split()[3], str(used))        # Restart now comes back there
        self.assertIn('Port %d is taken' % port, out)

    def test_a_slow_copy_is_waited_for_and_its_page_opened(self):
        opened, waits = [], []

        def running(wait=2):
            waits.append(wait)
            return wait > 2
        with mock.patch.object(app, 'already_running', running), mock.patch.object(app, 'open_browser', opened.append), \
                mock.patch.object(app.bootstrap, 'port_free', return_value=False), mock.patch.object(app, 'TOKEN', ''), \
                mock.patch.object(app, 'BIND', '127.0.0.1'), mock.patch.object(sys, 'argv', ['main.py', '--open']), \
                mock.patch.dict(os.environ):
            for k in ('SAVEGARAGE_PORT', 'SAVEGARAGE_NO_BROWSER'):
                os.environ.pop(k, None)
            app.main()
        self.assertEqual(waits, [2, app.SLOW_COPY])
        self.assertEqual(opened, ['http://127.0.0.1:%d' % app.PORT])

    def test_a_second_start_opens_the_copy_on_the_spare_port(self):
        opened = []
        base = app.PORT
        with mock.patch.object(app, 'already_running', lambda wait=2, port=None: port == base + 2), \
                mock.patch.object(app, 'open_browser', opened.append), mock.patch.object(app, 'TOKEN', ''), \
                mock.patch.object(app.bootstrap, 'port_free', lambda host, port: port == base + 1), \
                mock.patch.object(app, 'BIND', '127.0.0.1'), mock.patch.object(sys, 'argv', ['main.py', '--open']), \
                mock.patch.object(app, 'ThreadingHTTPServer', side_effect=AssertionError('a second engine')), \
                mock.patch.dict(os.environ):
            for k in ('SAVEGARAGE_PORT', 'SAVEGARAGE_NO_BROWSER'):
                os.environ.pop(k, None)
            app.main()
        self.assertEqual(opened, ['http://127.0.0.1:%d' % (base + 2)])
        self.assertEqual(app.PORT, base)


class MacWindow(unittest.TestCase):
    """macwindow.py, the packaged macOS app's window: the same, before it starts the engine."""
    def setUp(self):
        with mock.patch('os.makedirs', side_effect=OSError):        # no log file in this user's Library
            import macwindow
        self.mw = macwindow
        for x in (mock.patch.object(macwindow, 'SLOW_COPY', 0.2), mock.patch.dict(os.environ), mock.patch.object(macwindow, '_say')):
            x.start()
            self.addCleanup(x.stop)
        os.environ.pop('SAVEGARAGE_PORT', None)

    def pick(self, free, answers=()):
        with mock.patch.object(app.bootstrap, 'port_free', lambda host, port: port in free), \
                mock.patch.object(self.mw, '_answers', lambda port, timeout=3: port in answers):
            return self.mw._pick_port(100), os.environ.get('SAVEGARAGE_PORT')

    def test_the_usual_port(self):
        self.assertEqual(self.pick({100}), (100, None))
        self.assertEqual(self.pick(set(), {100}), (100, None))      # a Save Garage that answers: its page is shown

    def test_a_taken_port(self):
        self.assertEqual(self.pick({102, 103}), (102, '102'))

    def test_a_copy_on_a_spare_port_is_used_again(self):
        self.assertEqual(self.pick({101}, {103}), (103, '103'))

    def test_a_chosen_port_stays(self):
        os.environ['SAVEGARAGE_PORT'] = '100'
        self.assertEqual(self.pick({101}), (100, '100'))

    def test_an_engine_that_ends_is_not_waited_for(self):
        t = threading.Thread(target=lambda: None)
        t.start()
        t.join()
        at = time.time()
        with mock.patch.object(self.mw, '_answers', lambda port, timeout=3: False):
            self.assertFalse(self.mw._wait_for_server(100, engine=t))
        self.assertLess(time.time() - at, 5)

    def test_the_browser_takes_over_when_the_engine_ends(self):
        with mock.patch.dict(sys.modules, webview=types.ModuleType('webview')), mock.patch.object(app, 'main', lambda: None), \
                mock.patch.object(self.mw, '_pick_port', lambda p: p), mock.patch.object(self.mw, '_answers', lambda port, timeout=3: False):
            self.assertRaises(RuntimeError, self.mw.run, 100)
        self.assertNotIn('SAVEGARAGE_NO_BROWSER', os.environ)


class ConsoleClicks(unittest.TestCase):
    def test_not_windows(self):
        with mock.patch.object(app.os, 'name', 'posix'):
            self.assertFalse(app.keep_console_live())

    def run_with(self, mode, has_console=True):
        """keep_console_live() against a stand-in kernel32: (its answer, the mode it set or None)."""
        import ctypes
        put = []

        class Call:
            def __init__(self, fn):
                self.fn = fn

            def __call__(self, *a):
                return self.fn(*a)

        def get(h, ref):
            ref._obj.value = mode
            return int(has_console)
        k = types.SimpleNamespace(GetStdHandle=Call(lambda n: 7), GetConsoleMode=Call(get),
                                  SetConsoleMode=Call(lambda h, m: put.append(m) or 1))
        with mock.patch.object(ctypes, 'WinDLL', lambda *a, **kw: k, create=True), mock.patch.object(app.os, 'name', 'nt'):
            got = app.keep_console_live()
        return got, (put[0] if put else None)

    def test_quick_edit_goes_off_and_the_rest_stays(self):
        self.assertEqual(self.run_with(0x1F7), (True, 0x1B7))
        self.assertEqual(self.run_with(0x67), (True, 0xA7))     # the extended flag is what makes Windows take it

    def test_left_alone(self):
        self.assertEqual(self.run_with(0x1B7), (False, None))
        self.assertEqual(self.run_with(0x1F7, has_console=False), (False, None))


if __name__ == '__main__':
    unittest.main()
