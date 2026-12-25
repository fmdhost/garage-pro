# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""CI check for the Windows app's own window (nativewindow.py): run as `GaragePro.exe --mod gpwincheck`, it loads what
the window needs inside the frozen app (pywebview, its Edge WebView2 platform, pythonnet) without opening a window, and
writes "window parts ok" to the file named after it (a windowed app has no console to print to). Nothing else uses it."""
import sys


def main():
    import webview
    import clr  # noqa: F401  (pythonnet: what the WebView2 platform runs on)
    from webview.platforms import edgechromium  # noqa: F401
    import nativewindow
    line = 'pywebview %s | WebView2 runtime here: %s | icon: %s\nwindow parts ok\n' % (
        getattr(webview, '__version__', '?'), nativewindow.webview2_installed(), nativewindow.icon_path())
    if len(sys.argv) > 1:
        with open(sys.argv[1], 'w', encoding='utf-8') as f:
            f.write(line)
    print(line, end='', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
