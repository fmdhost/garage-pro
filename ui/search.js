// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Search a save page (search.html): GET /api/search for one open save, listed as a table of places. Read only.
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
  const shown = v => v && typeof v === 'object' ? `${v.kind === 'list' ? '[…]' : '{…}'} ${num(v.size)}` :
    typeof v === 'number' ? num(v) : JSON.stringify(v);
  const pathText = h => h.labels.map(p => typeof p === 'number' ? `[${p}]` : p).join(' › ');

  async function loadSaves() {
    let st;
    try { st = await window.GP.getJSON('/api/state'); } catch { status(t('offline'), true); return; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    $('save').replaceChildren(...saves.map(s => el('option', {value: s.file}, (s.title && s.title !== s.file ? `${s.title} (${s.file})` : s.file))));
    $('go').disabled = !saves.length;
    status(saves.length ? t('sReady', {n: saves.length}) : t('needOne'));
    const q = new URLSearchParams(location.search).get('q');
    if (q && saves.length) { $('q').value = q; run(); }
  }

  async function run(ev) {
    ev?.preventDefault();
    const q = $('q').value.trim();
    if (!q) return;
    status(t('searching'));
    $('go').disabled = true;
    try {
      const r = await window.GP.getJSON(`/api/search?file=${encodeURIComponent($('save').value)}&q=${encodeURIComponent(q)}`);
      $('out').hidden = false;
      $('note').textContent = r.total ? t('sFound', {n: num(r.total)}) + (r.truncated ? t('firstN', {n: num(r.hits.length)}) : '') : '';
      if (!r.hits.length) { $('hits').replaceChildren(el('p', {className: 'empty'}, t('sNone'))); }
      else {
        const head = el('tr', {}, ...[t('where'), t('sMatch'), t('sValue')].map(h => el('th', {}, h)));
        const rows = r.hits.map(h => el('tr', {},
          el('td', {className: 'path', title: h.path.join(' / ')}, h.sectionName ? `${h.sectionName} › ` : '', pathText(h)),
          el('td', {}, el('span', {className: 'tag ' + h.match}, t(h.match === 'key' ? 'sKey' : 'sVal'))),
          el('td', {className: 'num'}, shown(h.value))));
        $('hits').replaceChildren(el('table', {}, el('thead', {}, head), el('tbody', {}, ...rows)));
      }
      status(r.title || r.file);
      try { history.replaceState(null, '', '?q=' + encodeURIComponent(q)); } catch { /* file page */ }
    } catch (e) {
      status(t({no_slot: 'noSlot', too_short: 'sShort', empty: 'sShort'}[e.code] || 'failed'), true);
    } finally {
      $('go').disabled = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => { $('pick').addEventListener('submit', run); loadSaves(); $('q').focus(); });
})();
