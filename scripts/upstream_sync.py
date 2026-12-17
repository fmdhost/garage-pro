#!/usr/bin/env python3
# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""After .github/workflows/upstream-sync.yml merged a new Save Garage into Garage Pro: say so where players read it.

    python3 scripts/upstream_sync.py --from 1.62.0 --to 1.64.0 --subjects subjects.txt

adds an entry to ui/whatsnew.json (English and Arabic; its items are the merged changes' subjects, as Save Garage
wrote them, up to MAX_ITEMS), moves the What's new badge on (WHATSNEW_VERSION in ui/garagepro.js, SEEN in
ui/whatsnew.js) and adds a section to CHANGES-GARAGE-PRO.md. The release notes of the next update are that entry."""
import argparse
import datetime
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_ITEMS = 12


def subjects(path):
    """One line per change: the merges' subjects when there are any (Save Garage merges each change: "Merge #472: ...",
    "Merge chains-164: ..."), else every commit's; version bumps, tests and empty merges left out."""
    merges, plain = [], []
    for line in Path(path).read_text('utf-8').splitlines():
        s = line.strip()
        m = re.match(r'^Merge (?:community PR )?#?[\w.-]+[:\s]*(.*)$', s)
        into, s = (merges, m.group(1)) if m else (plain, s)
        s = s.strip()
        if not s or re.match(r'^(Version \d|Merge |test[\s:(_]|Tests?:)', s, re.I) or s in into:
            continue
        into.append(s[0].upper() + s[1:])
    return merges or plain


def bump(path, pattern, new):
    p = ROOT / path
    s = p.read_text('utf-8')
    s2, n = re.subn(pattern, new, s, count=1)
    if n != 1:
        raise SystemExit('%s: no %s' % (path, pattern))
    p.write_text(s2, 'utf-8')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--from', dest='old', required=True)
    ap.add_argument('--to', dest='new', required=True)
    ap.add_argument('--subjects', required=True)
    a = ap.parse_args(argv)
    today = datetime.date.today().isoformat()
    items = subjects(a.subjects)[:MAX_ITEMS]
    entry = {'when': today, 'en': 'Save Garage %s merged' % a.new, 'ar': 'دمج Save Garage %s' % a.new, 'items':
             [{'en': 'Garage Pro now has everything new in Save Garage %s (from %s), by NotHGM and its contributors.' % (a.new, a.old),
               'ar': 'Garage Pro صار فيه كل جديد Save Garage %s (من %s)، من NotHGM والمساهمين معه.' % (a.new, a.old)}] +
             [{'en': s, 'ar': s} for s in items]}
    news_p = ROOT / 'ui' / 'whatsnew.json'
    news = json.loads(news_p.read_text('utf-8'))
    news.insert(0, entry)
    news_p.write_text(json.dumps(news, ensure_ascii=False, indent=1) + '\n', 'utf-8')
    seen = '%s.%s' % (today, ''.join(c for c in a.new if c.isdigit()))
    bump('ui/garagepro.js', r"const WHATSNEW_VERSION = '[^']*';", "const WHATSNEW_VERSION = '%s';" % seen)
    bump('ui/whatsnew.js', r"const SEEN = '[^']*';", "const SEEN = '%s';" % seen)
    ch = ROOT / 'CHANGES-GARAGE-PRO.md'
    ch.write_text(ch.read_text('utf-8').rstrip('\n') + '\n\n## %s (Save Garage %s merged)\n\n- Merged Save Garage %s from '
                  'NotHGM/save-garage (%s before), by .github/workflows/upstream-sync.yml once its tests passed.\n'
                  % (today, a.new, a.new, a.old), 'utf-8')
    print(json.dumps(entry, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
