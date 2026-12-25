# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Build a 3D wardrobe browser: one page that lists every player-body piece Save Garage can place (engine/npcweardata.py
plus the curated npcwear.PIECES), searchable by name or hash and filterable by character and category, and that renders
the REAL game model for every piece that has one exported, in a live spin-around viewer. It is the "browse everything
the game has, see it in 3D, grab the hash to use it" companion to the in-app wardrobe.

    python3 -I tools/gen_wardrobe3d.py [--manifest <web3d manifest.json>] [--out <dir>]

Writes <out>/index.html (data inlined, no build step) and a `models` symlink into the web3d export so the viewer can
load each piece's glb at /models/<file>. Serve the <out> dir over HTTP (python3 -m http.server) and open index.html.
A piece's model is the base LOD from the web3d manifest (small, fast); pieces with no exported model still list with
their name and hash (most NPC-worn ped-component pieces have no model, same as the flat preview)."""
import argparse
import html
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import npcweardata
import npcwear

DEFAULT_MANIFEST = Path('/home/helm/sandbox/gamefiles/web3d/manifest.json')
DEFAULT_OUT = ROOT / 'dev_scratch/wardrobe3d'


def model_map(manifest):
    """item id -> the base-LOD glb file path (relative to the web3d root), for every garment that has one exported."""
    try:
        m = json.loads(Path(manifest).read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for g in m.get('garments', []):
        iid, f = (g.get('item_id') or '').lower(), g.get('file')
        if iid and f and iid not in out:                # first (any body) wins; the viewer only needs one model
            out[iid] = f
    return out


def build(manifest):
    have = model_map(manifest)
    curated = set(npcwear.PIECES) - set(npcweardata.WEAR_PIECES)
    rows = []
    for h in sorted(npcwear.PIECES):
        meta = npcweardata.WEAR_PIECES.get(h)
        if meta:
            label, cat, who = meta['label'], meta['cat'], meta['who']
        else:
            p = npcwear.PIECES[h]
            label, cat, who = p.get('label', h), p.get('cat', 'other'), p.get('who', '')
        rows.append({'h': h, 'n': label, 'c': cat, 'w': who, 'cur': h in curated, 'm': have.get(h) or ''})
    data = json.dumps(rows, separators=(',', ':'))
    jn = sum(1 for r in rows if r['w'] == 'jason')
    ln = sum(1 for r in rows if r['w'] == 'lucia')
    models = sum(1 for r in rows if r['m'])
    return (PAGE.replace('__DATA__', data).replace('__TOTAL__', str(len(rows))).replace('__JN__', str(jn))
            .replace('__LN__', str(ln)).replace('__MODELS__', str(models)).replace('__CURATED__', str(len(curated))))


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Save Garage wardrobe in 3D</title>
<script type="module" src="https://cdn.jsdelivr.net/npm/@google/model-viewer@4.0.0/dist/model-viewer.min.js"></script>
<style>
  :root{
    --bg:#0e1014; --panel:#161922; --panel2:#1d212b; --line:#2a2f3b; --ink:#e8eaef; --soft:#98a2b3;
    --accent:#f2a33c; --jason:#5aa9e6; --lucia:#e06c9f; --chip:#232834; --ok:#8fe3a6;
  }
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,Segoe UI,Inter,sans-serif;display:flex;flex-direction:column}
  header{position:sticky;top:0;z-index:5;background:#12141c;border-bottom:1px solid var(--line);padding:14px 20px}
  h1{margin:0;font-size:18px;letter-spacing:-.01em}
  .counts{display:flex;gap:16px;flex-wrap:wrap;margin-top:6px;font-size:13px;color:var(--soft)}
  .counts b{color:var(--ink)}
  .controls{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:12px}
  input[type=search],select{background:var(--panel2);border:1px solid var(--line);color:var(--ink);padding:9px 12px;border-radius:8px;font-size:14px;outline:none}
  input[type=search]{min-width:240px;flex:1}
  input[type=search]:focus,select:focus{border-color:var(--accent)}
  .seg{display:inline-flex;border:1px solid var(--line);border-radius:8px;overflow:hidden}
  .seg button{background:var(--panel2);color:var(--soft);border:0;padding:9px 14px;font-size:13px;cursor:pointer}
  .seg button[aria-pressed=true]{background:var(--accent);color:#1a1205;font-weight:600}
  label.tag{cursor:pointer;display:inline-flex;align-items:center;gap:6px}
  main{flex:1;display:grid;grid-template-columns:1fr 420px;min-height:0}
  .list{overflow:auto;padding:16px 20px}
  .grid{display:grid;gap:10px;grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:11px 12px;display:flex;flex-direction:column;gap:7px;cursor:pointer}
  .card:hover{border-color:#3a4150}
  .card.sel{border-color:var(--accent)}
  .card.nomodel{cursor:default;opacity:.82}
  .name{font-weight:600;font-size:14px;line-height:1.3}
  .meta{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
  .t{font-size:11px;padding:2px 8px;border-radius:999px;background:var(--chip);color:var(--soft);border:1px solid var(--line)}
  .t.jason{color:var(--jason);border-color:#2b4a63}.t.lucia{color:var(--lucia);border-color:#5e3348}
  .t.model{color:var(--ok);border-color:#2f5a3c}.t.cur{color:var(--accent);border-color:#5e4620}
  .hash{font-family:ui-monospace,Menlo,monospace;font-size:12px;color:var(--soft)}
  aside{border-left:1px solid var(--line);background:#12141c;display:flex;flex-direction:column;min-height:0}
  model-viewer{width:100%;flex:1;min-height:320px;background:radial-gradient(circle at 50% 35%,#20242e,#0e1014)}
  .viewhead{padding:14px 18px;border-bottom:1px solid var(--line)}
  .viewhead .vn{font-size:16px;font-weight:600}
  .viewhead .vm{color:var(--soft);font-size:13px;margin-top:3px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
  .copy{margin-left:auto;background:var(--panel2);border:1px solid var(--line);color:var(--ink);border-radius:7px;padding:5px 10px;font-size:12px;cursor:pointer;font-family:ui-monospace,Menlo,monospace}
  .copy:hover{border-color:var(--accent)}
  .empty{color:var(--soft);display:flex;align-items:center;justify-content:center;flex:1;text-align:center;padding:30px}
  .note{background:#1a1407;border:1px solid #4a3a16;color:#f0d9a8;border-radius:8px;padding:9px 13px;font-size:13px;margin-bottom:12px}
  .shown{color:var(--soft);font-size:12px;margin:2px 0 10px}
  @media(max-width:900px){main{grid-template-columns:1fr}aside{display:none}}
</style>
</head>
<body>
<header>
  <h1>Save Garage wardrobe in 3D</h1>
  <div class="counts">
    <span><b>__TOTAL__</b> pieces</span><span><b>__JN__</b> Jason</span><span><b>__LN__</b> Lucia</span>
    <span><b>__MODELS__</b> with a 3D model</span><span><b>__CURATED__</b> console-reported</span>
  </div>
  <div class="controls">
    <input id="q" type="search" placeholder="Search name or hash (sneakers, chain, c3eec7e4)" autocomplete="off">
    <div class="seg" id="who">
      <button data-who="" aria-pressed="true">All</button>
      <button data-who="jason" aria-pressed="false">Jason</button>
      <button data-who="lucia" aria-pressed="false">Lucia</button>
    </div>
    <select id="cat"><option value="">All categories</option></select>
    <label class="tag t"><input type="checkbox" id="only3d"> 3D model only</label>
  </div>
</header>
<main>
  <div class="list">
    <div class="note">Click any piece with a <span class="t model">3D</span> tag to spin its real game model. Every piece is Experimental and fits only the body shown. Copy the hash to use it in Save Garage.</div>
    <div class="shown" id="shown"></div>
    <div class="grid" id="grid"></div>
    <div class="empty" id="empty" hidden>No pieces match.</div>
  </div>
  <aside>
    <div class="viewhead">
      <div class="vn" id="vn">Pick a piece</div>
      <div class="vm" id="vm"><span>Click a 3D piece on the left to view it here.</span></div>
    </div>
    <model-viewer id="mv" camera-controls auto-rotate touch-action="pan-y" shadow-intensity="1" exposure="1.05"
                  interaction-prompt="none" hidden></model-viewer>
    <div class="empty" id="noview">No 3D model for this piece.<br>Most NPC-worn pieces have no exported model yet.</div>
  </aside>
</main>
<script>
const DATA=__DATA__;
const CATS=[...new Set(DATA.map(d=>d.c))].sort();
const catSel=document.getElementById('cat');
for(const c of CATS){const o=document.createElement('option');o.value=c;o.textContent=c;catSel.appendChild(o);}
const grid=document.getElementById('grid'),empty=document.getElementById('empty'),shown=document.getElementById('shown'),q=document.getElementById('q');
const mv=document.getElementById('mv'),noview=document.getElementById('noview'),vn=document.getElementById('vn'),vm=document.getElementById('vm');
let who='',only3d=false,sel=null;
function esc(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function select(d,card){
  document.querySelectorAll('.card.sel').forEach(c=>c.classList.remove('sel'));
  if(card)card.classList.add('sel');
  sel=d; vn.textContent=d.n;
  vm.innerHTML=`<span class="t ${d.w}">${d.w||'player'}</span><span class="t">${esc(d.c)}</span>`+
    `<button class="copy" title="copy">0x${d.h}</button>`;
  vm.querySelector('.copy').onclick=()=>navigator.clipboard&&navigator.clipboard.writeText('0x'+d.h);
  if(d.m){ mv.src='/models/'+d.m; mv.hidden=false; noview.hidden=true; }
  else{ mv.hidden=true; mv.removeAttribute('src'); noview.hidden=false; }
}
function render(){
  const term=q.value.trim().toLowerCase(),cat=catSel.value,out=[];
  for(const d of DATA){
    if(who&&d.w!==who)continue; if(cat&&d.c!==cat)continue; if(only3d&&!d.m)continue;
    if(term&&!(d.n.toLowerCase().includes(term)||d.h.includes(term)))continue;
    out.push(d);
  }
  grid.innerHTML=out.slice(0,900).map((d,i)=>`<div class="card ${d.m?'':'nomodel'}" data-i="${i}">
    <div class="name">${esc(d.n)}</div>
    <div class="meta"><span class="t ${d.w}">${d.w||'player'}</span><span class="t">${esc(d.c)}</span>
      ${d.m?'<span class="t model">3D</span>':''}${d.cur?'<span class="t cur">curated</span>':''}</div>
    <span class="hash">0x${d.h}</span></div>`).join('');
  empty.hidden=out.length>0;
  shown.textContent=out.length+' shown'+(out.length>900?' (first 900)':'');
  [...grid.children].forEach((card,i)=>card.onclick=()=>select(out[i],card));
}
q.oninput=render; catSel.onchange=render;
document.getElementById('only3d').onchange=e=>{only3d=e.target.checked;render();};
document.querySelectorAll('#who button').forEach(b=>b.onclick=()=>{who=b.dataset.who;
  document.querySelectorAll('#who button').forEach(x=>x.setAttribute('aria-pressed',x===b));render();});
render();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', default=str(DEFAULT_MANIFEST))
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'index.html').write_text(build(a.manifest), encoding='utf-8')
    link = out / 'models'
    web3d = Path(a.manifest).resolve().parent
    if not link.exists():
        try:
            link.symlink_to(web3d)
        except OSError:
            pass
    print('wrote', out / 'index.html')
    print('models ->', link, '(exists:', link.exists(), ')')


if __name__ == '__main__':
    main()
