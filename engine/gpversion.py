# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's own version, apart from the Save Garage version it is based on (app.VERSION).

A packaged app carries garagepro-build.json (written by scripts/build_macos.sh from GP_VERSION, which CI sets to
<VERSION>.<run number>): {"version": "1.0.57", "arch": "arm64", "commit": "…"}. A source checkout has none and reads
as <VERSION>.0-dev. Versions compare as three numbers; "-dev" is older than any release of the same numbers."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(getattr(sys, '_MEIPASS', None) or Path(__file__).resolve().parent.parent)
_V = re.compile(r'^(\d{1,6})\.(\d{1,6})\.(\d{1,9})(-dev)?$')


def parse(v):
    """(major, minor, patch, released) or None; a -dev build sorts below the release of the same numbers."""
    m = _V.match(v or '') if isinstance(v, str) else None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if m.group(4) else 1) if m else None


def newer(a, b):
    """True when version a is newer than version b."""
    pa, pb = parse(a), parse(b)
    return bool(pa and pb and pa > pb)


def build_info(root=None):
    root = Path(root or ROOT)
    try:
        info = json.loads((root / 'garagepro-build.json').read_text('utf-8'))
        if isinstance(info, dict) and parse(info.get('version')):
            return info
    except (OSError, ValueError):
        pass
    try:
        base = (root / 'VERSION').read_text('utf-8').strip()
    except OSError:
        base = '1.0'
    if not re.fullmatch(r'\d{1,6}\.\d{1,6}', base):
        base = '1.0'
    return {'version': base + '.0-dev', 'arch': None, 'commit': None}


VERSION = build_info()['version']
