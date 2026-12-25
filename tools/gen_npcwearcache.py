# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Write engine/npcwearcache.py: the 0xcabbe057 render-cache entries for the full npcwear EXPANSION set
(engine/npcweardata.py, 4,074 player-body pieces), built the same proven way as tools/gen_charlookscache.py but into a
SEPARATE cache that ONLY npcwear.py consults. It is deliberately NOT part of charlooks' GEN_CACHE / ALL_CACHE, so
charlooks presets and the playaswrite round-trip are unaffected (folding the expansion into ALL_CACHE made a preset
apply fill render-cache holes that restore does not clean up, reintroducing the render-cache bloat 1.67.0 fixed).

    python3 -I tools/gen_npcwearcache.py --pickle /home/helm/sandbox/gamefiles/work/playaswrite158/records.pkl [--check]

Reuses gen_charlookscache.records()/entry() (same rule, byte-proven against the game-written working saves). Entries are
stored exactly as charlookscache.py stores them ({kit: entry text}, zlib+base64), so npcwear places them the same way.
"""
import argparse
import base64
import json
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'engine'))
import gen_charlookscache as G
import npcweardata

OUT = ROOT / 'engine/npcwearcache.py'


def build(recs):
    ents, skipped = {}, {}
    for k in sorted(npcweardata.WEAR_PIECES):
        e, why = G.entry(recs, int(k, 16))
        if e:
            ents[k] = e
        else:
            skipped[k] = why
    z = base64.b64encode(zlib.compress(json.dumps(ents, separators=(',', ':'), sort_keys=True).encode(), 9)).decode()
    lines = ['# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.',
             '"""Render-cache entries ($0xcabbe057) for the npcwear expansion set (engine/npcweardata.py), built from the',
             "game's wardrobe records by tools/gen_npcwearcache.py; do not edit. SEPARATE from charlookscache.py on",
             'purpose: only npcwear.py reads this, so charlooks presets and the playaswrite round-trip are untouched.',
             '',
             ('cache(): {kit: entry text} for %d expansion pieces. SKIPPED is {kit: why}, empty since npcweardata only '
              'lists buildable kits.' % len(ents)),
             '"""',
             'import base64',
             'import json',
             'import zlib',
             '',
             'SKIPPED = %s' % json.dumps(skipped, sort_keys=True),
             '_Z = (']
    for i in range(0, len(z), 112):
        lines.append("    '%s'" % z[i:i + 112])
    lines += [')', '_C = None', '', '',
              'def cache():',
              '    global _C',
              '    if _C is None:',
              '        _C = json.loads(zlib.decompress(base64.b64decode(_Z)))',
              '    return _C', '']
    return '\n'.join(lines), len(ents), skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pickle', required=True)
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    recs = G.records('x', a.pickle)
    text, n, skipped = build(recs)
    if a.check:
        same = OUT.exists() and OUT.read_text(encoding='utf-8') == text
        print('same' if same else 'differs')
        return 0 if same else 1
    OUT.write_text(text, encoding='utf-8')
    print('wrote', OUT, n, 'entries,', len(skipped), 'skipped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
