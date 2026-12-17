# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own sections of the engine (engine/app_*.py, run in app's namespace by _include) are each run once, in order,
and are packaged. engine/app.py itself follows Save Garage's word for word apart from Garage Pro's small changes."""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'engine'
sys.path.insert(0, str(ENGINE))
import app  # noqa: E402

SECTIONS = sorted(p.stem for p in ENGINE.glob('app_*.py'))
APP = (ENGINE / 'app.py').read_text('utf-8')


def defined(path):
    names = set()
    for n in ast.parse(path.read_text('utf-8')).body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            names.add(n.name)
        elif isinstance(n, ast.Assign):
            names |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return names


class Split(unittest.TestCase):
    def test_there_are_sections(self):
        self.assertGreater(len(SECTIONS), 0)

    def test_each_section_is_run_once_from_app(self):
        for name in SECTIONS:
            self.assertEqual(len(re.findall(r"^_include\('%s'\)$" % name, APP, re.M)), 1, name)
        for name in re.findall(r"^_include\('(\w+)'\)$", APP, re.M):
            self.assertIn(name, SECTIONS)

    def test_helper_comes_before_every_call(self):
        first_call = APP.index("\n_include('")
        self.assertLess(APP.index('\ndef _include(name):'), first_call)

    def test_each_section_is_in_every_build(self):
        for rel in ('scripts/build_windows.bat', 'scripts/build_linux.sh', 'scripts/build_macos.sh'):
            text = (ROOT / rel).read_text('utf-8')
            for name in SECTIONS:
                self.assertIn('--hidden-import %s ' % name, text, '%s misses %s' % (rel, name))

    def test_names_are_app_names(self):
        for name in SECTIONS:
            for n in defined(ENGINE / (name + '.py')):
                self.assertTrue(hasattr(app, n), 'app.%s (from %s)' % (n, name))

    def test_functions_use_app_globals(self):
        # run in app's namespace, not as modules of their own: their globals are app's
        for name in SECTIONS:
            fns = [n for n in ast.parse((ENGINE / (name + '.py')).read_text('utf-8')).body if isinstance(n, ast.FunctionDef)]
            if fns:
                self.assertIs(getattr(app, fns[0].name).__globals__, vars(app), name)

    def test_the_handler_and_start_up_stay_in_app(self):
        self.assertIn('\nclass H(BaseHTTPRequestHandler):', APP)
        self.assertIn('\ndef main():', APP)
        for name in SECTIONS:
            text = (ENGINE / (name + '.py')).read_text('utf-8')
            self.assertNotRegex(text, r'(?m)^(class H\(|def main\(|if __name__)', name)


if __name__ == '__main__':
    unittest.main()
