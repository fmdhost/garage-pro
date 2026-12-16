// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Compare saves page (compare.html): picks two saves of the open download from GET /api/state and shows what
// GET /api/compare says differs between them. Read only. Everything from the engine is put on the page as text.
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const t = (k, v) => window.GP.t(k, v);
  const ERR = {no_slot: 'noSlot', same_file: 'pickTwo', not_comparable: 'unreadable'};
  const errText = e => t(ERR[e.code] || 'failed');
  const KIND_AR = {'Bank account': 'الحساب البنكي', 'BuckMe pending': 'BuckMe المعلّق', 'Family Savings': 'مدخرات العائلة',
    'Bed stash': 'مخبأ السرير', 'Cash': 'الكاش'};
  const moneyLabel = s => window.GP.lang() === 'ar' ? String(s).replace(/^[A-Za-z ]+(?=[,(])/, w => KIND_AR[w.trim()] || w)
    .replace('Lucia', 'لوسيا').replace('Jason', 'جيسون') : s;
  let last = null;

  const status = (text, bad) => { $('status').textContent = text; $('status').classList.toggle('bad', !!bad); };
  const num = v => v == null ? '—' : typeof v === 'number' ? v.toLocaleString() : v;
  const shown = v => {
    if (v === undefined || v === null) return v === null ? 'null' : '—';
    if (typeof v === 'object') return `${v.kind === 'list' ? 'list' : 'object'} of ${v.size}`;
    return typeof v === 'string' ? JSON.stringify(v) : String(v);
  };

  const getJSON = url => window.GP.getJSON(url);

  async function loadSaves() {
    let st;
    try { st = await getJSON('/api/state'); }
    catch (e) { status(e.code ? errText(e) : t('offline'), true); return; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    for (const sel of [$('a'), $('b')]) {
      sel.replaceChildren(...saves.map(s => el('option', {value: s.file}, (s.title && s.title !== s.file ? `${s.title} (${s.file})` : s.file))));
    }
    if (saves.length > 1) $('b').selectedIndex = 1;
    $('go').disabled = saves.length < 2;
    status(saves.length < 2 ? t('needTwo') : t('saves', {n: saves.length}));
  }

  function table(head, rows) {
    return el('table', {}, el('thead', {}, el('tr', {}, ...head.map(h => el('th', {}, h)))),
      el('tbody', {}, ...rows));
  }

  function renderMoney(m) {
    const box = $('money');
    if (m === null || m === undefined) { box.replaceChildren(el('p', {className: 'empty'}, t('moneyUnread'))); return; }
    if (!m.length) { box.replaceChildren(el('p', {className: 'empty'}, t('noMoney'))); return; }
    box.replaceChildren(table([t('account'), t('saveA'), t('saveB'), t('difference')], m.map(r => el('tr', {},
      el('td', {}, moneyLabel(r.label)), el('td', {className: 'num'}, num(r.a)), el('td', {className: 'num'}, num(r.b)),
      el('td', {className: 'num ' + (r.difference > 0 ? 'up' : r.difference < 0 ? 'down' : '')},
        (r.difference > 0 ? '+' : '') + num(r.difference))))));
  }

  function renderSections(secs) {
    const differ = secs.filter(s => s.status !== 'same');
    $('secnote').textContent = t('nSections', {n: secs.length, d: differ.length});
    if (!differ.length) { $('sections').replaceChildren(el('p', {className: 'empty'}, t('allSame'))); return; }
    const label = {changed: t('changed'), onlyA: t('onlyA'), onlyB: t('onlyB')};
    $('sections').replaceChildren(table([t('section'), t('status'), t('bytesA'), t('bytesB'), t('values')], differ.map(s => el('tr', {},
      el('td', {}, s.name || s.hash, s.name ? el('span', {className: 'path'}, el('span', {className: 'raw'}, '  ' + s.hash)) : ''),
      el('td', {}, el('span', {className: 'tag ' + s.status}, label[s.status])),
      el('td', {className: 'num'}, num(s.bytesA)), el('td', {className: 'num'}, num(s.bytesB)),
      el('td', {className: 'num'}, num(s.changes))))));
  }

  function renderChanges() {
    if (!last) return;
    const q = $('filter').value.trim().toLowerCase();
    const what = {value: t('changed'), onlyA: t('onlyA'), onlyB: t('onlyB'), length: t('length')};
    const rows = last.changes.filter(c => !q || c.labels.concat(c.path).some(p => String(p).toLowerCase().includes(q)));
    $('chgnote').textContent = last.total === 0 ? '' :
      t('nValues', {n: num(last.total)}) + (last.truncated ? t('firstN', {n: num(last.changes.length)}) : '.') +
      (q ? t('nMatch', {n: rows.length}) : '');
    if (!rows.length) { $('changes').replaceChildren(el('p', {className: 'empty'}, last.total ? t('noMatch') : t('noValues'))); return; }
    $('changes').replaceChildren(table([t('where'), t('what'), t('saveA'), t('saveB')], rows.map(c => el('tr', {},
      el('td', {className: 'path'}, c.labels.slice(2).map(String).join(' › ') || c.section,
        el('div', {className: 'raw'}, c.section)),
      el('td', {}, el('span', {className: 'tag'}, what[c.change] || c.change)),
      el('td', {className: 'path'}, shown(c.a)), el('td', {className: 'path'}, shown(c.b))))));
  }

  async function compare(ev) {
    ev.preventDefault();
    const a = $('a').value, b = $('b').value;
    if (a === b) { status(t('pickTwo'), true); return; }
    status(t('comparing'));
    $('go').disabled = true;
    try {
      last = await getJSON(`/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      $('out').hidden = false;
      renderMoney(last.money);
      renderSections(last.sections);
      renderChanges();
      status(last.same ? t('sameSaves') : t('ab', {a: last.a.title || a, b: last.b.title || b}));
    } catch (e) {
      status(errText(e), true);
    } finally {
      $('go').disabled = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('pick').addEventListener('submit', compare);
    $('swap').addEventListener('click', () => { const t = $('a').value; $('a').value = $('b').value; $('b').value = t; });
    $('filter').addEventListener('input', renderChanges);
    loadSaves();
  });
})();
