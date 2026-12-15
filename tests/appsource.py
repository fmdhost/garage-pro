# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""The engine's app source for tests that read it as text.

Garage Pro moves sections of engine/app.py into engine/app_*.py modules (scripts/split_app_block.py). The code is the
same, but a test that looked for a line in app.py would no longer find it, so those tests read app.py followed by every
engine/app_*.py instead. Each file's own order is kept, so a test that looks between two markers of one section still
finds them in order."""
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / 'engine'


def app_source():
    parts = [ENGINE / 'app.py'] + sorted(ENGINE.glob('app_*.py'))
    return '\n'.join(p.read_text('utf-8') for p in parts)
