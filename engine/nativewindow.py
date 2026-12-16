# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own window on a Mac: the page in a native macOS window (WebKit, through pywebview) instead of a tab in
the browser, with a Dock icon and the app's menu. Closing the window quits Garage Pro.

Used only by the packaged Mac app (main.py asks wanted()). Everything else is unchanged: app.main() still serves the
page on 127.0.0.1 and runs every job; this module runs it on a thread, waits for the page to answer and shows it.
GARAGE_PRO_WINDOW=0 turns the window off (the page opens in the browser as before), and a Mac without pywebview's
parts falls back to the browser too.
"""
import os
import sys
import threading
import time
import urllib.request

TITLE = 'Garage Pro'
BACKGROUND = '#0d0a1f'            # the theme's night navy, so the window never flashes white while the page loads
SIZE, MIN_SIZE = (1320, 880), (960, 640)
READY_TIMEOUT = 90                 # seconds for the service to answer before the window says it didn't start


def wanted():
    """The packaged Mac app, window not turned off, and pywebview importable."""
    if sys.platform != 'darwin' or not getattr(sys, 'frozen', False) or os.environ.get('GARAGE_PRO_WINDOW') == '0':
        return False
    try:
        import webview  # noqa: F401
    except Exception:
        return False
    return True


def page_url(app):
    host = app.BIND if app.BIND not in ('', '0.0.0.0') else '127.0.0.1'
    return 'http://%s:%d/' % (host, app.PORT)


def answering(url, timeout=1.5):
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(url + 'api/state', timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def wait_until_up(url, alive, limit=READY_TIMEOUT):
    """True once the page answers; False when the service thread ended first or the time ran out."""
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if answering(url):
            return True
        if not alive():
            return answering(url)          # app.main() returns at once when another Garage Pro already serves the page
        time.sleep(0.25)
    return False


def busy_now(app):
    """A job that closing would cut off half way (a transfer to or from the PS5, a decrypt, a send)."""
    try:
        return app.JOB.get('status') == 'running'
    except Exception:
        return False


def quit_app(app):
    for step in ('kill_proc', 'cleanup_session_pairings', 'awake_off', 'gp_install_on_quit'):
        try:
            getattr(app, step)()
        except Exception:
            pass
    os._exit(0)


def run(app):
    import webview

    os.environ['SAVEGARAGE_NO_BROWSER'] = '1'       # the window shows the page; app.main() mustn't open a browser tab
    server = threading.Thread(target=app.main, name='garagepro-service', daemon=True)
    server.start()
    url = page_url(app)
    up = wait_until_up(url, server.is_alive)

    print('Garage Pro window: %s (%s)' % ('opening ' + url if up else 'service did not answer', webview.__version__
                                         if hasattr(webview, '__version__') else 'pywebview'), flush=True)
    if up:
        window = webview.create_window(TITLE, url, width=SIZE[0], height=SIZE[1], min_size=MIN_SIZE,
                                       background_color=BACKGROUND, text_select=True)
    else:
        window = webview.create_window(TITLE, html=(
            '<body style="background:%s;color:#f6f1ff;font:15px -apple-system,sans-serif;padding:40px">'
            '<h2>Garage Pro didn\'t start</h2><p>The service behind the window didn\'t answer on %s. Quit and open '
            'Garage Pro again; if it keeps happening, another app may be using that port.</p></body>' % (BACKGROUND, url)),
            width=640, height=320, background_color=BACKGROUND)

    def closing():
        if busy_now(app):
            return window.create_confirmation_dialog(
                'Quit Garage Pro?', 'A job is still running (a transfer, a decrypt or a send). Quitting now stops it '
                'part way. Quit anyway?')
        return True

    def follow_service():
        # Quit in the page, or Restart to install an update, ends the service: the window goes with it
        server.join()
        if not answering(url):
            try:
                window.destroy()
            except Exception:
                pass

    window.events.closing += closing
    threading.Thread(target=follow_service, name='garagepro-follow', daemon=True).start()
    storage = os.path.join(str(app.DATA), 'window')
    try:
        os.makedirs(storage, exist_ok=True)
    except OSError:
        storage = None
    webview.settings['ALLOW_DOWNLOADS'] = True             # exported saves and backups ask where to save them
    webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = True
    webview.start(private_mode=False, storage_path=storage)
    quit_app(app)
