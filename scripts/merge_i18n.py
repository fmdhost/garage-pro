#!/usr/bin/env python3
# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Settle a merge conflict in ui/i18n/*.json key by key, for the upstream sync (.github/workflows/upstream-sync.yml).

Both sides add strings to the same 15 files, so git often can't merge them line by line though no string is in dispute.
For each conflicted file: Save Garage's file as merged (stage 3), plus the strings Garage Pro added or changed where Save
Garage left them as they were; a string both changed keeps Save Garage's. The file's own layout and ending are kept.
Prints the files it settled; exits 1 (changing nothing) when a file is not valid JSON on some side."""
import json
import subprocess
import sys


def stage(n, path):
    return subprocess.run(['git', 'show', f':{n}:{path}'], capture_output=True, text=True, check=True).stdout


def merged(base, ours, theirs):
    out = dict(theirs)
    for k, v in ours.items():
        if k not in base:
            out.setdefault(k, v)
        elif base[k] != v and theirs.get(k) == base[k]:
            out[k] = v
    for k in base:
        if k not in ours and k in out and theirs.get(k) == base[k]:
            del out[k]
    return out


def main(paths):
    done = {}
    for p in paths:
        try:
            base, ours, raw = json.loads(stage(1, p)), json.loads(stage(2, p)), stage(3, p)
            theirs = json.loads(raw)
        except (subprocess.CalledProcessError, ValueError):
            print(f'cannot settle {p}', file=sys.stderr)
            return 1
        ind = 0 if raw.startswith('{\n"') else (1 if raw.startswith('{\n "') else 2)
        done[p] = json.dumps(merged(base, ours, theirs), ensure_ascii=False, indent=ind) + ('\n' if raw.endswith('\n') else '')
    for p, text in done.items():
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        subprocess.run(['git', 'add', p], check=True)
        print(p)
    return 0


if __name__ == '__main__':
    sys.exit(main([p for p in sys.argv[1:] if p.startswith('ui/i18n/') and p.endswith('.json')]))
