# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Move one section of engine/app.py into engine/<module>.py without changing what it does.

    python scripts/split_app_block.py engine/app.py FIRST_LINE LAST_LINE app_<name> "Title"

The lines go to the new file word for word. In their place app.py gets one call, _include('<module>'), which runs that
file's code in app's own namespace at that point of the start-up: every name it defines is app.<name> as before, it sees
app's globals (and every test patch of them) as before, and module-level code runs in the same order. Only the place the
text lives changes. app.py gets the _include helper once, and the three PyInstaller build scripts get a
--hidden-import for the new module, so a packaged build carries it (tests/test_garagepro_split.py checks both).

The block must be whole top-level statements: the script refuses one that doesn't parse on its own.
"""
import ast
import re
import sys
from pathlib import Path

HELPER_MARK = 'def _include(name):'
HELPER = '''

def _include(name):
    """Garage Pro: run engine/<name>.py here, in this module's own namespace, as if its lines stood where the call is.
    Sections of this file moved there word for word (scripts/split_app_block.py); every name they define is still
    app.<name>, and they see this module's globals as before. The code is taken through the import system's loader, so
    a packaged build (each build script names the module with --hidden-import) runs its compiled copy."""
    import importlib.util
    spec = importlib.util.find_spec(name)
    code = spec.loader.get_code(name) if spec is not None and spec.loader is not None else None
    if code is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
        with open(path, encoding='utf-8') as f:
            code = compile(f.read(), path, 'exec')
    exec(code, globals())
'''
BUILD_SCRIPTS = ('scripts/build_windows.bat', 'scripts/build_linux.sh', 'scripts/build_macos.sh')


def main():
    app_path, first, last, modname, title = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
    if not re.fullmatch(r'app_[a-z0-9_]+', modname):
        sys.exit('module name must look like app_<name>')
    root = app_path.resolve().parent.parent
    lines = app_path.read_text(encoding='utf-8').split('\n')
    block = lines[first - 1:last]
    try:
        ast.parse('\n'.join(block))
    except SyntaxError as e:
        sys.exit('lines %d-%d are not whole statements: %s' % (first, last, e))
    for l in block:
        if re.match(r'(class H\(|def main\(|if __name__)', l):
            sys.exit('the block holds %r: the HTTP handler and the start-up stay in app.py' % l.strip())

    head = ('# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;\n'
            '# see LICENSE. %s: a section of engine/app.py, moved here word for word. It is not imported on its own:\n'
            "# app.py runs it in app's namespace (_include('%s')), so its names are app.<name> and it uses app's globals.\n\n"
            % (title, modname))
    out = root / 'engine' / (modname + '.py')
    if out.exists():
        sys.exit('%s exists already' % out)
    out.write_text(head + '\n'.join(block).rstrip() + '\n', encoding='utf-8')

    shim = ["# ---------------- %s: engine/%s.py, run here in app's namespace (moved there in Garage Pro) ----------------"
            % (title, modname), "_include('%s')" % modname]
    new = lines[:first - 1] + shim + lines[last:]
    src = '\n'.join(new)
    if HELPER_MARK not in src:
        # after the last top-level import of the opening import block
        at = max(i for i, l in enumerate(new[:60]) if re.match(r'(import|from) \S', l))
        new = new[:at + 1] + HELPER.split('\n') + new[at + 1:]
        src = '\n'.join(new)
    app_path.write_text(src, encoding='utf-8')

    for rel in BUILD_SCRIPTS:
        p = root / rel
        s = p.read_text(encoding='utf-8')
        if '--hidden-import %s ' % modname in s or s.rstrip().endswith('--hidden-import ' + modname):
            continue
        s2, n = re.subn(r'--hidden-import app ', '--hidden-import app --hidden-import %s ' % modname, s, count=1)
        if n != 1:
            sys.exit('%s: no "--hidden-import app " to add %s after' % (rel, modname))
        p.write_text(s2, encoding='utf-8')
    print('moved %d lines (%d-%d) to engine/%s.py' % (len(block), first, last, modname))


if __name__ == '__main__':
    main()
