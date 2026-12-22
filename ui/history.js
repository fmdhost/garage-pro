// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The history of changes page (history.html): GET /api/gp/history (engine/gphistory.py), newest first, by day.
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const t = (k, v) => window.GP.t(k, v);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const AR = () => window.GP.lang() === 'ar';
  const loc = () => AR() ? 'ar-SA-u-nu-latn-ca-gregory' : 'en-GB';
  const fmt = v => typeof v === 'number' ? v.toLocaleString('en-US') : String(v);
  const KIND = {bank: 'hiBank', cash: 'hiCash', stash: 'hiStash'};

  // one change in Save Garage's words (app.py summarize): {kind, label, from, to, count}
  function line(c) {
    const what = c.label || (KIND[c.kind] ? t(KIND[c.kind]) : c.kind || '');
    const from = c.from === '' || c.from == null ? '' : fmt(c.from);
    let to = c.to == null ? '' : fmt(c.to);
    if (!from && /^(added|done)$/i.test(to)) to = '';            // "Vehicle added: …" says it already
    const text = what + (from && to ? `: ${from} → ${to}` : to ? `: ${to}` : '') + (c.count > 1 ? ` ×${c.count}` : '');
    // Save Garage words its changes in English: each line on its own, left to right, in an Arabic page too
    return el('li', {}, el('bdi', {dir: 'ltr', className: 'hi-line'}, text));
  }

  async function load() {
    let r;
    try { r = await window.GP.getJSON('/api/gp/history'); } catch { $('status').textContent = t('offline'); return; }
    const items = r.history || [];
    $('clear').hidden = !items.length;
    if (!items.length) { $('list').replaceChildren(); $('status').textContent = t('hiNone'); return; }
    $('status').textContent = '';
    let day = '';
    const out = [];
    for (const h of items) {
      const d = new Date(h.t * 1000);
      const dk = d.toLocaleDateString(loc(), {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
      if (dk !== day) { day = dk; out.push(el('li', {className: 'hi-day'}, dk)); }
      const names = (h.saves || []).map(s => s.title && s.title !== s.file ? s.title : s.file).filter(Boolean).join('، ');
      const head = el('div', {className: 'hi-head'},
        el('span', {className: 'hi-badge ' + h.kind}, t(h.kind === 'sent' ? 'hiSent' : 'hiEdit')),
        el('time', {dateTime: d.toISOString()}, d.toLocaleTimeString(loc(), {hour: 'numeric', minute: '2-digit'})),
        el('span', {className: 'hi-save'}, names));
      const box = el('li', {className: 'hi-item ' + h.kind}, head);
      if (h.changes && h.changes.length) {
        box.append(el('ul', {className: 'hi-changes'}, ...h.changes.map(line)));
        if (h.more) box.append(el('p', {className: 'cmp-note'}, t('hiMore', {n: h.more})));
      } else if (h.kind === 'sent') {
        box.append(el('p', {className: 'cmp-note'}, t('hiSentD')));
      }
      out.push(box);
    }
    $('list').replaceChildren(...out);
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('clear').addEventListener('click', async () => {
      if (!confirm(t('hiClearAsk'))) return;
      try { await window.GP.postJSON('/api/gp/history', {action: 'clear'}); } catch { /* shown on reload */ }
      load();
    });
    load();
  });
})();
