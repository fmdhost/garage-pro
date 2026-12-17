# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Ready-made saves (Garage Pro): story saves shipped with the app, opened in the editor like Open a save file, so a
player can edit them and send them to their own PS5 or Xbox in place of a save of theirs.

Each one is a decrypted story save (JSAV) in assets/starter-saves, gzip'd, checked against its SHA-256 here before it
opens; it opens through open_decrypted (the same as POST /api/local-open) as memory.dat. A save from another platform
goes to a PS5 or an Xbox the same way as any save opened from a file (Save Garage's "saves from other platforms":
experimental, not tested on a console).

THE SAVES (each shared by its author, who allowed Garage Pro to include it; credited on the page)
  end-of-the-road   100%: the whole story done (all 101 missions, chapter 5), the last mission End of the Road.
                    From LibertyCity.net, "100% Completion Save - After the "End of the Road" Mission [VIctory]"
                    (7 Dec 2026), slot SARC0001 of the Xbox Series save it holds (VIctory layout). Its bank is
                    $999,000,000: the author edited it.
"""
import gzip
import hashlib
import sys
from pathlib import Path

ROOT = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)
DIR = 'starter-saves'
MAX = 8 << 20

STARTERS = [
    {'id': 'end-of-the-road', 'file': 'end-of-the-road.jsav.gz',
     'sha256': '592b02d979d09be3e13f3d1ca7704c8bd2201e570e1c54b3805aaef160f2126d',
     'percent': 100, 'missions': 101, 'chapter': 5, 'origin': 'xbox',
     'source': {'site': 'LibertyCity.net', 'title': '100% Completion Save — After the "End of the Road" Mission [VIctory]',
                'date': '2026-12-07'}},
]
BY_ID = {s['id']: s for s in STARTERS}


class StarterError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _path(s, root=None):
    base = Path(root or ROOT)
    for p in (base / 'assets' / DIR / s['file'], base / DIR / s['file']):    # a checkout, a packaged app
        if p.is_file():
            return p
    return None


def listing(root=None):
    return [dict({k: v for k, v in s.items() if k not in ('file', 'sha256')}, available=_path(s, root) is not None)
            for s in STARTERS]


def read(sid, root=None):
    """The save's JSAV, checked; no_starter, missing or damaged."""
    s = BY_ID.get(sid)
    if not s:
        raise StarterError('no_starter')
    p = _path(s, root)
    if not p:
        raise StarterError('missing')
    try:
        with gzip.open(p, 'rb') as f:
            data = f.read(MAX + 1)
    except (OSError, EOFError):
        raise StarterError('damaged')
    if len(data) > MAX or hashlib.sha256(data).hexdigest() != s['sha256']:
        raise StarterError('damaged')
    return data
