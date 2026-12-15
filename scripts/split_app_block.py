# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
# Usage: python scripts/split_app_block.py engine/app.py FIRST_LINE LAST_LINE MODULE_NAME "Title"
"""Move a contiguous block of top-level code out of engine/app.py into its own module, keeping every name reachable
as app.<name> and keeping app's globals live for the moved code (it reads them as A.<name>, A being the app module)."""
import ast, builtins, sys
from pathlib import Path

app_path, first, last, modname, title = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
lines = app_path.read_text(encoding='utf-8').split('\n')
block = lines[first - 1:last]
rest = lines[:first - 1] + lines[last:]
blk_src = '\n'.join(block)
tree = ast.parse(blk_src)

def top_names(body):
    out = set()
    for n in body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for tg in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                for x in ast.walk(tg):
                    if isinstance(x, ast.Name):
                        out.add(x.id)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add((a.asname or a.name).split('.')[0])
        elif isinstance(n, (ast.If, ast.Try, ast.With, ast.For)):
            out |= top_names(getattr(n, 'body', []) + getattr(n, 'orelse', []) + getattr(n, 'finalbody', []) +
                             [h for x in getattr(n, 'handlers', []) for h in x.body])
    return out

moved = top_names(tree.body)
app_globals = top_names(ast.parse('\n'.join(rest)).body) - moved
for n in tree.body:
    for x in ast.walk(n):
        if isinstance(x, ast.Global):
            sys.exit('global statement in block: %r' % x.names)

def bound_in(fn):
    """Names local to a function (Python's rule: assigned anywhere in it, or a parameter)."""
    out = set()
    a = fn.args
    for arg in a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]:
        if arg is not None:
            out.add(arg.arg)
    for x in ast.walk(fn):
        if x is fn:
            continue
        if isinstance(x, ast.Name) and isinstance(x.ctx, (ast.Store, ast.Del)):
            out.add(x.id)
        elif isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(x.name)
        elif isinstance(x, (ast.Import, ast.ImportFrom)):
            for al in x.names:
                out.add((al.asname or al.name).split('.')[0])
        elif isinstance(x, ast.ExceptHandler) and x.name:
            out.add(x.name)
        elif isinstance(x, ast.arg):
            out.add(x.arg)                      # lambdas and nested functions: their params shadow too
    return out

edits = []                                   # (line, col, name)
def visit(node, local):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        local = local | (bound_in(node) if not isinstance(node, ast.Lambda) else {a.arg for a in node.args.args})
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in app_globals and node.id not in local:
        edits.append((node.lineno, node.col_offset, node.id))
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in app_globals and node.id not in local:
        sys.exit('block assigns app global %s at line %d' % (node.id, node.lineno + first - 1))
    for c in ast.iter_child_nodes(node):
        visit(c, local)
for n in tree.body:
    visit(n, set())

blines = blk_src.split('\n')
for ln, col, name in sorted(edits, reverse=True):
    s = blines[ln - 1]
    assert s[col:col + len(name)] == name, (ln, col, name, s)
    blines[ln - 1] = s[:col] + 'A.' + name + s[col + len(name):]

names = sorted(moved)
header = '''# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""%s

Moved out of engine/app.py unchanged in Garage Pro (phase 2), except that every name it uses from app is read as
A.<name>, A being the app module itself: app's settings and state (DATA, CFG, G, ...), and test patches of them, stay
the ones this code sees. app.py imports every name here back (app.%s), so callers and tests use them as before.
"""
import sys

A = sys.modules['app']                      # app.py imports this module part-way through; see the note above
''' % (title, names[0])
body = '\n'.join(blines).rstrip() + '\n'
footer = '\n\n__all__ = %s\n' % repr(names)
mod = app_path.parent / (modname + '.py')
mod.write_text(header + '\n\n' + body + footer, encoding='utf-8')

shim = ['# ---------------- %s: engine/%s.py (moved there in Garage Pro; every name is still app.<name>) ----------------'
        % (title, modname),
        "sys.modules.setdefault('app', sys.modules[__name__])   # run as a script, this module is __main__",
        'from %s import *  # noqa: E402,F401,F403' % modname,
        '']
new = lines[:first - 1] + shim + lines[last:]
src = '\n'.join(new)
import re
if not any(re.match(r'import\b.*\bsys\b', l) for l in new):
    sys.exit('app.py has no top-level import sys')
app_path.write_text(src, encoding='utf-8')
print('moved', len(block), 'lines,', len(names), 'names,', len(edits), 'references rewritten to A.<name>')
