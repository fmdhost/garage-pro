// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Packs and kits (packs.html): GET /api/gp/pack and /api/gp/kit work out a pack's or kit's edits for one open save (with
// the edits it has already: "send"), and Apply sends them with POST /api/patch, the Edit step's own request.
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const t = (k, v) => window.GP.t(k, v);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const num = n => Number(n).toLocaleString('en-US');
  const status = (text, bad) => { $('status').textContent = text; $('status').classList.toggle('bad', !!bad); };
  const err = e => { const k = 'e_' + (e.code || ''); const w = t(k); return w === k ? t('failed') : w; };
  const file = () => $('save').value;
  let PARTS = [];

  async function loadSaves() {
    let st;
    try { st = await window.GP.getJSON('/api/state'); } catch { status(t('offline'), true); return false; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    $('save').replaceChildren(...saves.map(s => el('option', {value: s.file}, s.title && s.title !== s.file ? `${s.title} (${s.file})` : s.file)));
    status(saves.length ? '' : t('needOne'));
    return saves.length > 0;
  }

  // one card: a pack or a kit, with Preview, then Apply
  function card({title, text, exp, url, extra}) {
    const out = el('div', {className: 'pk-out'});
    const go = el('button', {type: 'button', className: 'cmp-swap wide'}, t('preview'));
    const box = el('article', {className: 'pk-card' + (exp ? ' exp' : '')},
      el('h3', {}, title, exp ? el('span', {className: 'pk-exp'}, t('exp')) : ''), el('p', {}, text),
      exp ? el('p', {className: 'pk-warn'}, t('expWarn')) : '', el('div', {className: 'pk-actions'}, go, ...(extra || [])), out);
    go.addEventListener('click', async () => {
      go.disabled = true;
      out.replaceChildren(el('p', {className: 'cmp-note'}, '…'));
      try {
        const r = await window.GP.getJSON(url());
        if (!r.adds) { out.replaceChildren(el('p', {className: 'empty'}, t('nothingNew'))); return; }
        const apply = el('button', {type: 'button', className: 'cmp-go'}, t('apply'));
        const skipped = (r.skipped || []).length ? el('details', {}, el('summary', {}, `${t('left')} (${r.skipped.length})`),
          el('ul', {}, ...r.skipped.map(s => el('li', {}, `${s.label || s.part}: ${s.why}${s.count ? ` ×${s.count}` : ''}`)))) : '';
        out.replaceChildren(el('p', {className: 'pk-adds'}, t('adds', {n: num(r.adds)})),
          el('p', {className: 'cmp-note'}, Object.keys(r.edits).map(p => t('part_' + ({missingAmmo: 'ammo'}[p] || p))).filter((v, i, a) => a.indexOf(v) === i && !v.startsWith('part_')).join(' · ')),
          skipped, apply);
        apply.addEventListener('click', () => doApply(r, apply, out));
      } catch (e) {
        out.replaceChildren(el('p', {className: 'bad'}, err(e)));
      } finally { go.disabled = false; }
    });
    return box;
  }

  async function doApply(r, btn, out) {
    btn.disabled = true;
    btn.textContent = t('applying');
    try {
      const res = await window.GP.postJSON('/api/patch', Object.assign({}, r.send, {slot: r.file, selectionId: r.selectionId}));
      for (let i = 0; i < 120; i++) {
        await new Promise(ok => setTimeout(ok, 700));
        const st = await window.GP.getJSON('/api/state');
        const j = st.job || {};
        if (j.id === res.job && j.status !== 'running') {
          if (j.status === 'done') { out.replaceChildren(el('p', {className: 'pk-done'}, t('applied')), el('a', {className: 'cmp-go link-btn', href: './'}, t('back'))); return; }
          throw Object.assign(new Error(j.error || 'failed'), {code: j.error || ''});
        }
      }
    } catch (e) {
      out.append(el('p', {className: 'bad'}, err(e)));
      btn.disabled = false;
      btn.textContent = t('apply');
    }
  }

  // ready-made saves (engine/gpstarter.py): opened like Open a save file, then sent from the main page
  async function drawStarters() {
    let r;
    try { r = await window.GP.getJSON('/api/gp/starters'); } catch { return; }
    $('starters').replaceChildren(...(r.starters || []).filter(x => x.available).map(x => {
      const key = x.id === 'end-of-the-road' ? 'eotr' : x.id;
      const out = el('div', {className: 'pk-out'});
      const go = el('button', {type: 'button', className: 'cmp-go'}, t('st_open'));
      go.addEventListener('click', async () => {
        go.disabled = true;
        try {
          await window.GP.postJSON('/api/gp/starter', {id: x.id});
          out.replaceChildren(el('p', {className: 'pk-done'}, t('st_opened')), el('a', {className: 'cmp-go link-btn', href: './'}, t('st_go')));
        } catch (e) {
          out.replaceChildren(el('p', {className: 'bad'}, e.code === 'busy' || e.code === 'selection_changed' ? t('st_busy') : err(e)));
          go.disabled = false;
        }
      });
      return el('article', {className: 'pk-card st-card exp'},
        el('h3', {}, t('st_' + key), el('span', {className: 'pk-exp'}, `${x.percent}%`)),
        el('p', {}, t('st_' + key + '_d')),
        x.id === 'end-of-the-road' ? el('p', {}, t('st_bank')) : '',
        el('p', {className: 'pk-warn'}, t('st_warn')),
        el('p', {className: 'st-xbox'}, t('st_xbox')),
        el('p', {className: 'st-credit'}, t('st_credit', {site: x.source.site, title: x.source.title})),
        el('div', {className: 'pk-actions'}, go), out);
    }));
  }

  async function drawPacks() {
    const {packs} = await window.GP.getJSON('/api/gp/pack');
    $('packs').replaceChildren(...packs.map(p => card({title: t('pk_' + p.id), text: t('pkd_' + p.id), exp: p.experimental,
      url: () => `/api/gp/pack?file=${encodeURIComponent(file())}&id=${p.id}`})));
  }

  async function drawKits(list) {
    const r = list ? {kits: list, parts: PARTS} : await window.GP.getJSON('/api/gp/kit');
    PARTS = r.parts || PARTS;
    if (!$('kitparts').children.length) {
      $('kitparts').replaceChildren(...PARTS.map(p => el('label', {className: 'pk-part'},
        Object.assign(el('input', {type: 'checkbox', value: p}), {checked: true}), ' ', t('part_' + p))));
    }
    if (!r.kits.length) { $('kits').replaceChildren(el('p', {className: 'empty'}, t('kitNone'))); return; }
    $('kits').replaceChildren(...r.kits.map(k => {
      const del = el('button', {type: 'button', className: 'cmp-swap'}, t('del'));
      del.addEventListener('click', async () => {
        try { drawKits((await window.GP.postJSON('/api/gp/kits', {action: 'delete', id: k.id})).kits); } catch (e) { status(err(e), true); }
      });
      const share = el('button', {type: 'button', className: 'cmp-swap'}, t('kitShare'));
      share.addEventListener('click', async () => {
        try {
          const {code} = await window.GP.postJSON('/api/gp/kits', {action: 'export', id: k.id});
          let copied = false;
          try { await navigator.clipboard.writeText(code); copied = true; } catch { /* no clipboard: shown to copy */ }
          const box = el('textarea', {className: 'pk-code-out', readOnly: true, rows: 3, dir: 'ltr', value: code});
          share.closest('.pk-card').append(el('p', {className: 'cmp-note'}, t(copied ? 'kitCopied' : 'kitCodeShown')), box);
          box.select();
          share.disabled = true;
        } catch (e) { status(err(e), true); }
      });
      const sizes = Object.entries(k.sizes || {}).filter(([, n]) => n).map(([p, n]) => `${t('part_' + (p === 'cars' ? 'garage' : p))} ${num(n)}`).join(' · ');
      return card({title: k.name, text: [k.from ? t('kitFrom', {s: k.from}) : '', sizes].filter(Boolean).join(' — '),
        url: () => `/api/gp/kit?file=${encodeURIComponent(file())}&id=${k.id}`, extra: [share, del]});
    }));
  }

  async function saveKit(ev) {
    ev.preventDefault();
    const parts = [...$('kitparts').querySelectorAll('input:checked')].map(i => i.value);
    try {
      const r = await window.GP.postJSON('/api/gp/kits', {action: 'save', file: file(), name: $('kitname').value, parts});
      $('kitname').value = '';
      status(t('kitSaved'));
      drawKits(r.kits);
    } catch (e) { status(err(e), true); }
  }

  // community kits (GET /api/gp/gallery: only kits whose code checks out); Add stores one as a shared code
  async function drawGallery() {
    let r;
    try { r = await window.GP.getJSON('/api/gp/gallery'); } catch { return; }
    const ar = window.GP.lang() === 'ar';
    if (!r.kits.length) { $('gallery').replaceChildren(el('p', {className: 'empty'}, t('galNone'))); return; }
    $('gallery').replaceChildren(...r.kits.map(k => {
      const add = el('button', {type: 'button', className: 'cmp-go'}, t('galAdd'));
      add.addEventListener('click', async () => {
        add.disabled = true;
        try {
          const res = await window.GP.postJSON('/api/gp/kits', {action: 'import', code: k.code, name: (ar ? k.ar : k.en) || k.en});
          status(t('galAdded')); add.textContent = t('galAdded'); drawKits(res.kits);
        } catch (e) { add.disabled = false; status(err(e), true); }
      });
      const sizes = Object.entries(k.sizes || {}).filter(([, n]) => n).map(([p, n]) => `${t('part_' + (p === 'cars' ? 'garage' : p))} ${num(n)}`).join(' · ');
      return el('article', {className: 'pk-card'}, el('h3', {}, (ar ? k.ar : k.en) || k.en), el('p', {}, (ar ? k.dar : k.den) || k.den),
        el('p', {className: 'cmp-note'}, sizes), el('div', {className: 'pk-actions'}, add));
    }));
  }

  async function addKitCode(ev) {
    ev.preventDefault();
    try {
      const r = await window.GP.postJSON('/api/gp/kits', {action: 'import', code: $('kitcode').value});
      $('kitcode').value = '';
      status(t('kitAdded'));
      drawKits(r.kits);
    } catch (e) { status(err(e), true); }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    $('kitform').addEventListener('submit', saveKit);
    $('kitcodeform').addEventListener('submit', addKitCode);
    if (await loadSaves()) { drawPacks().catch(() => status(t('failed'), true)); }
    drawKits().catch(() => {});
    drawGallery();
    drawStarters();
  });
  // the save picker is a form only for its label: Enter in it does nothing (the page's CSP blocks an inline
  // onsubmit, and its form-action 'none' any real submit, which only filled the console with errors)
  $('pick').addEventListener('submit', stayHere);
  function stayHere(e) {
    e.preventDefault();
  }
})();
