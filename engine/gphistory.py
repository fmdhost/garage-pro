# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Garage Pro's history of changes (Dec 2026): each time edits are saved into a save, and each send back, with what
changed in Save Garage's own words (app.py summarize: money from -> to, ammo, stats, cars added...).

Kept in <data>/garagepro-history.jsonl, one line a record, the newest last, at most KEEP records (the oldest go). Only
the save's title and file, the time and the changes: no account, console or address. Never stops an edit or a send: a
record that can't be written is skipped. GET /api/gp/history reads it; POST {"action": "clear"} empties it.
"""
import json
import threading
import time
from pathlib import Path

KEEP = 400
CHANGES_MAX = 150
_LOCK = threading.Lock()


def _path(data_dir):
    return Path(data_dir) / 'garagepro-history.jsonl'


def _clean(c):
    if not isinstance(c, dict):
        return None
    out = {}
    for k in ('kind', 'label', 'from', 'to', 'count'):
        v = c.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = v
        elif isinstance(v, str) and v:
            out[k] = v[:120]
    return out or None


def note(data_dir, kind, slots, changes=None):
    """kind 'edit' (one save, its changes) or 'sent' (the saves sent back). Returns the record, or None."""
    try:
        slots = slots if isinstance(slots, list) else [slots]
        rec = {'t': int(time.time()), 'kind': kind,
               'saves': [{'title': str(s.get('title') or '')[:80], 'file': str(s.get('file') or '')[:80]} for s in slots if isinstance(s, dict)][:12]}
        if changes:
            rec['changes'] = [c for c in (_clean(x) for x in changes[:CHANGES_MAX]) if c]
            if len(changes) > CHANGES_MAX:
                rec['more'] = len(changes) - CHANGES_MAX
        p = _path(data_dir)
        with _LOCK:
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            lines = p.read_text('utf-8').splitlines()
            if len(lines) > KEEP + 50:                  # trimmed now and then, not on every write
                tmp = p.with_suffix('.tmp')
                tmp.write_text('\n'.join(lines[-KEEP:]) + '\n', 'utf-8')
                tmp.replace(p)
        return rec
    except Exception:
        return None


def read(data_dir, limit=KEEP):
    """The records, newest first."""
    out = []
    try:
        for line in _path(data_dir).read_text('utf-8').splitlines()[-limit:]:
            try:
                r = json.loads(line)
                if isinstance(r, dict) and r.get('kind') in ('edit', 'sent'):
                    out.append(r)
            except ValueError:
                continue
    except OSError:
        pass
    return out[::-1]


def clear(data_dir):
    with _LOCK:
        try:
            _path(data_dir).unlink()
        except FileNotFoundError:
            pass
