# Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE;
# see LICENSE. Compare two saves (Garage Pro): GET /api/compare. It is not imported on its own: app.py runs it in
# app's namespace (_include('app_compare')), so its names are app.<name> and it uses app's globals.

# ---------------- Compare two saves (Garage Pro; engine/savecompare.py, docs/API.md "GET /api/compare") ----------------
# Two saves of the open download, read side by side: which money rows, sections and values differ. Read only: nothing is
# written, sent or kept. Both saves have to be decrypted (slot_by_file), as for every other read of a save.
import savecompare


def compare_view(query):
    """GET /api/compare?a=<file>&b=<file>: (status, body) for H._send. 404 no_slot when either isn't an open,
    decrypted save of this session; 400 same_file when both name one; 422 not_comparable when one can't be read."""
    names = [(query.get(k) or [''])[0] for k in ('a', 'b')]
    if names[0] == names[1]:
        return 400, {'error': 'same_file'}
    slots = [slot_by_file(n) if STATE.get('session') else None for n in names]
    if not all(slots):
        return 404, {'error': 'no_slot', 'missing': [n for n, s in zip(names, slots) if not s]}
    try:
        out = savecompare.compare(slot_bytes(slots[0]), slot_bytes(slots[1]))
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_comparable', 'detail': str(e)[:200]}
    titles = [s.get('title') for s in slots]
    return 200, dict(out, a={'file': names[0], 'title': titles[0]}, b={'file': names[1], 'title': titles[1]})


# ---------------- Save health check (Garage Pro; engine/savehealth.py, docs/API.md "GET /api/health") ----------------
import savehealth


def health_view(query):
    """GET /api/health?file=<file>: (status, body). 404 no_slot when it isn't an open, decrypted save of this session."""
    name = (query.get('file') or [''])[0]
    slot = slot_by_file(name) if STATE.get('session') else None
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    out = savehealth.check(slot_bytes(slot))
    return 200, dict(out, file=name, title=slot.get('title'))


# ---------------- Search a save (Garage Pro; engine/savesearch.py, docs/API.md "GET /api/search") ----------------
import savesearch


def search_view(query):
    """GET /api/search?file=<file>&q=<text>: (status, body). 404 no_slot when it isn't an open, decrypted save of this
    session; 400 empty or too_short for a query that would match nearly everything; 422 not_searchable."""
    name = (query.get('file') or [''])[0]
    q = (query.get('q') or [''])[0][:200]
    slot = slot_by_file(name) if STATE.get('session') else None
    if not slot:
        return 404, {'error': 'no_slot', 'missing': [name]}
    try:
        out = savesearch.search(slot_bytes(slot), q)
    except savesearch.SearchError as e:
        return 400, {'error': e.code}
    except (money.SaveError, ValueError) as e:
        return 422, {'error': 'not_searchable', 'detail': str(e)[:200]}
    return 200, dict(out, file=name, title=slot.get('title'))
