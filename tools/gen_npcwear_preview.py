# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Build a single self-contained HTML preview of the native NPC-wardrobe set (engine/npcweardata.py plus the curated
npcwear.PIECES), so the scope can be browsed and searched without the app: every piece with its readable label,
category, which player body it fits (Jason or Lucia) and its hash, filterable by character and category, searchable by
name or hash. A piece is tagged "3D" when the local web3d export has a model file for it (matched by item id).

    python3 -I tools/gen_npcwear_preview.py [--manifest <web3d manifest.json>] [--out <file.html>]

The page is one file with the data inlined as JSON, no external assets, so it opens anywhere (and can be uploaded for a
shareable link). It is a catalogue preview, not the in-app 3D viewer: most NPC-worn pieces have no exported model.
"""
import argparse
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import npcweardata
import npcwear

DEFAULT_MANIFEST = Path('/home/helm/sandbox/gamefiles/web3d/manifest.json')
OUT = ROOT / 'dev_scratch/npcwear_expansion/npcwear_preview.html'


def model_item_ids(manifest):
    """Item ids that have at least one exported garment model in the web3d manifest."""
    try:
        m = json.loads(Path(manifest).read_text())
    except (OSError, ValueError):
        return set()
    return {g['item_id'].lower() for g in m.get('garments', []) if g.get('item_id') and g.get('file')}


def build(manifest):
    have_model = model_item_ids(manifest)
    curated = set(npcwear.PIECES) - set(npcweardata.WEAR_PIECES)   # the 11 hand-added, console-reported pieces
    rows = []
    for h in sorted(npcwear.PIECES):
        meta = npcweardata.WEAR_PIECES.get(h)
        if meta:
            label, cat, who = meta['label'], meta['cat'], meta['who']
        else:                                               # a curated piece: read its label/who from npcwear.PIECES
            p = npcwear.PIECES[h]
            label, cat, who = p.get('label', h), p.get('cat', 'other'), p.get('who', '')
        rows.append({'h': h, 'n': label, 'c': cat, 'w': who,
                     'curated': h in curated, 'model': h in have_model})
    data = json.dumps(rows, separators=(',', ':'))
    jn = sum(1 for r in rows if r['w'] == 'jason')
    ln = sum(1 for r in rows if r['w'] == 'lucia')
    models = sum(1 for r in rows if r['model'])
    return PAGE.replace('__DATA__', data).replace('__TOTAL__', str(len(rows))) \
               .replace('__JN__', str(jn)).replace('__LN__', str(ln)) \
               .replace('__MODELS__', str(models)).replace('__CURATED__', str(len(curated)))


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Save Garage native wardrobe preview</title>
<style>
  :root{
    --bg:#0f1115; --panel:#171a21; --panel2:#1e222b; --line:#2a2f3a; --ink:#e7e9ee; --soft:#9aa3b2;
    --accent:#f2a33c; --jason:#5aa9e6; --lucia:#e06c9f; --chip:#232834; --radius:10px;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,Segoe UI,Inter,sans-serif}
  header{position:sticky;top:0;z-index:5;background:linear-gradient(#141720,#141720ee);backdrop-filter:blur(6px);
    border-bottom:1px solid var(--line);padding:16px 20px}
  h1{margin:0 0 4px;font-size:19px;letter-spacing:-.01em}
  .sub{color:var(--soft);font-size:13px}
  .counts{display:flex;gap:16px;flex-wrap:wrap;margin-top:10px;font-size:13px;color:var(--soft)}
  .counts b{color:var(--ink)}
  .controls{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:14px}
  input[type=search],select{background:var(--panel2);border:1px solid var(--line);color:var(--ink);
    padding:9px 12px;border-radius:8px;font-size:14px;outline:none}
  input[type=search]{min-width:260px;flex:1}
  input[type=search]:focus,select:focus{border-color:var(--accent)}
  .seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
  .seg button{background:var(--panel2);color:var(--soft);border:0;padding:9px 14px;font-size:13px;cursor:pointer}
  .seg button[aria-pressed=true]{background:var(--accent);color:#1a1205;font-weight:600}
  main{padding:18px 20px 60px;max-width:1400px;margin:0 auto}
  .grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(240px,1fr))}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:12px 13px;
    display:flex;flex-direction:column;gap:7px}
  .card .name{font-weight:600;font-size:14px;line-height:1.3}
  .meta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
  .tag{font-size:11px;padding:2px 8px;border-radius:999px;background:var(--chip);color:var(--soft);border:1px solid var(--line)}
  .tag.who-jason{color:var(--jason);border-color:#2b4a63}
  .tag.who-lucia{color:var(--lucia);border-color:#5e3348}
  .tag.model{color:#8fe3a6;border-color:#2f5a3c}
  .tag.cur{color:var(--accent);border-color:#5e4620}
  .hash{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;color:var(--soft);
    cursor:pointer;user-select:all}
  .hash:hover{color:var(--ink)}
  .empty{color:var(--soft);padding:40px 0;text-align:center}
  .note{background:#1a1407;border:1px solid #4a3a16;color:#f0d9a8;border-radius:8px;padding:10px 13px;
    font-size:13px;margin-top:14px}
  footer{color:var(--soft);font-size:12px;padding:0 20px 40px;max-width:1400px;margin:0 auto}
  .cat-foot{margin-top:8px;color:var(--soft);font-size:12px}
</style>
</head>
<body>
<header>
  <h1>Save Garage native wardrobe preview</h1>
  <div class="sub">Every clothing and accessory piece the editor can now place on a player body, built from the game's own wardrobe records. Experimental: a console may still not draw a given piece.</div>
  <div class="counts">
    <span><b>__TOTAL__</b> pieces</span>
    <span><b>__JN__</b> fit Jason</span>
    <span><b>__LN__</b> fit Lucia</span>
    <span><b>__MODELS__</b> have a 3D model in the export</span>
    <span><b>__CURATED__</b> console-reported (curated)</span>
  </div>
  <div class="controls">
    <input id="q" type="search" placeholder="Search name or hash (e.g. sneakers, chain, c3eec7e4)" autocomplete="off">
    <div class="seg" id="who">
      <button data-who="" aria-pressed="true">All</button>
      <button data-who="jason" aria-pressed="false">Jason</button>
      <button data-who="lucia" aria-pressed="false">Lucia</button>
    </div>
    <select id="cat"><option value="">All categories</option></select>
    <label class="tag" style="cursor:pointer"><input type="checkbox" id="onlyModel"> 3D model only</label>
  </div>
</header>
<main>
  <div class="note">This is a browse-and-search preview of the full set, not the in-app 3D viewer. Pieces tagged <span class="tag model">3D</span> have an exported model (a future in-app viewer can spin those). Every piece is Experimental and fits only the body shown (Jason or Lucia); click a hash to select it to copy.</div>
  <div class="cat-foot" id="shown"></div>
  <div class="grid" id="grid"></div>
  <div class="empty" id="empty" hidden>No pieces match.</div>
</main>
<footer>Generated by tools/gen_npcwear_preview.py from engine/npcweardata.py. Labels are the best available from the game model code or a community name; they are not official store names.</footer>
<script>
const DATA=__DATA__;
const CATS=[...new Set(DATA.map(d=>d.c))].sort();
const catSel=document.getElementById('cat');
for(const c of CATS){const o=document.createElement('option');o.value=c;o.textContent=c;catSel.appendChild(o);}
const grid=document.getElementById('grid'), empty=document.getElementById('empty'), shown=document.getElementById('shown');
const q=document.getElementById('q');
let who='', onlyModel=false;
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function render(){
  const term=q.value.trim().toLowerCase(), cat=catSel.value;
  const out=[];
  for(const d of DATA){
    if(who && d.w!==who) continue;
    if(cat && d.c!==cat) continue;
    if(onlyModel && !d.model) continue;
    if(term && !(d.n.toLowerCase().includes(term) || d.h.includes(term))) continue;
    out.push(d);
  }
  grid.innerHTML = out.slice(0,1200).map(d=>`<div class="card">
    <div class="name">${esc(d.n)}</div>
    <div class="meta">
      <span class="tag who-${d.w}">${d.w||'player'}</span>
      <span class="tag">${esc(d.c)}</span>
      ${d.model?'<span class="tag model">3D</span>':''}
      ${d.curated?'<span class="tag cur">curated</span>':''}
    </div>
    <span class="hash" title="click to select, then copy">0x${d.h}</span>
  </div>`).join('');
  empty.hidden = out.length>0;
  shown.textContent = out.length+' shown'+(out.length>1200?' (first 1200 rendered)':'');
}
q.addEventListener('input',render);
catSel.addEventListener('change',render);
document.getElementById('onlyModel').addEventListener('change',e=>{onlyModel=e.target.checked;render();});
document.querySelectorAll('#who button').forEach(b=>b.addEventListener('click',()=>{
  who=b.dataset.who;
  document.querySelectorAll('#who button').forEach(x=>x.setAttribute('aria-pressed', x===b));
  render();
}));
render();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', default=str(DEFAULT_MANIFEST))
    ap.add_argument('--out', default=str(OUT))
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(a.manifest), encoding='utf-8')
    print('wrote', out, '(%d bytes)' % out.stat().st_size)


if __name__ == '__main__':
    main()
