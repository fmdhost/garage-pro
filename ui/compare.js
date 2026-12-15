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
  const ERR = {
    no_slot: 'One of these saves is not open or not decrypted yet. Open the download in Garage Pro first.',
    same_file: 'Pick two different saves.',
    not_comparable: 'One of these saves could not be read as a story save.',
    forbidden: 'This page has to be opened from Garage Pro on this computer.',
  };
  let last = null;

  const status = (text, bad) => { $('status').textContent = text; $('status').classList.toggle('bad', !!bad); };
  const num = v => v == null ? '—' : typeof v === 'number' ? v.toLocaleString() : v;
  const shown = v => {
    if (v === undefined || v === null) return v === null ? 'null' : '—';
    if (typeof v === 'object') return `${v.kind === 'list' ? 'list' : 'object'} of ${v.size}`;
    return typeof v === 'string' ? JSON.stringify(v) : String(v);
  };

  async function getJSON(url) {
    const r = await fetch(url, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
    let body = null;
    try { body = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) { const e = new Error((body && body.error) || 'http_' + r.status); e.code = (body && body.error) || ''; throw e; }
    return body;
  }

  async function loadSaves() {
    let st;
    try { st = await getJSON('/api/state'); }
    catch (e) { status(ERR[e.code] || 'Garage Pro is not answering. Is it running?', true); return; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    for (const sel of [$('a'), $('b')]) {
      sel.replaceChildren(...saves.map(s => el('option', {value: s.file}, `${s.title || s.file} (${s.file})`)));
    }
    if (saves.length > 1) $('b').selectedIndex = 1;
    $('go').disabled = saves.length < 2;
    status(saves.length < 2 ? 'Open a download with at least two decrypted saves in Garage Pro, then reload this page.'
                            : `${saves.length} saves open. Pick two and press Compare.`);
  }

  function table(head, rows) {
    return el('table', {}, el('thead', {}, el('tr', {}, ...head.map(h => el('th', {}, h)))),
      el('tbody', {}, ...rows));
  }

  function renderMoney(m) {
    const box = $('money');
    if (m === null || m === undefined) { box.replaceChildren(el('p', {className: 'empty'}, 'Money rows could not be read in one of the saves.')); return; }
    if (!m.length) { box.replaceChildren(el('p', {className: 'empty'}, 'No money differs.')); return; }
    box.replaceChildren(table(['Account', 'Save A', 'Save B', 'Difference'], m.map(r => el('tr', {},
      el('td', {}, r.label), el('td', {className: 'num'}, num(r.a)), el('td', {className: 'num'}, num(r.b)),
      el('td', {className: 'num ' + (r.difference > 0 ? 'up' : r.difference < 0 ? 'down' : '')},
        (r.difference > 0 ? '+' : '') + num(r.difference))))));
  }

  function renderSections(secs) {
    const differ = secs.filter(s => s.status !== 'same');
    $('secnote').textContent = `${secs.length} sections, ${differ.length} ${differ.length === 1 ? 'differs' : 'differ'}.`;
    if (!differ.length) { $('sections').replaceChildren(el('p', {className: 'empty'}, 'Every section is the same.')); return; }
    const label = {changed: 'changed', onlyA: 'only in A', onlyB: 'only in B'};
    $('sections').replaceChildren(table(['Section', 'Status', 'Bytes A', 'Bytes B', 'Values'], differ.map(s => el('tr', {},
      el('td', {}, s.name || s.hash, s.name ? el('span', {className: 'path'}, el('span', {className: 'raw'}, '  ' + s.hash)) : ''),
      el('td', {}, el('span', {className: 'tag ' + s.status}, label[s.status])),
      el('td', {className: 'num'}, num(s.bytesA)), el('td', {className: 'num'}, num(s.bytesB)),
      el('td', {className: 'num'}, num(s.changes))))));
  }

  function renderChanges() {
    if (!last) return;
    const q = $('filter').value.trim().toLowerCase();
    const what = {value: 'changed', onlyA: 'only in A', onlyB: 'only in B', length: 'length'};
    const rows = last.changes.filter(c => !q || c.labels.concat(c.path).some(p => String(p).toLowerCase().includes(q)));
    $('chgnote').textContent = last.total === 0 ? '' :
      `${num(last.total)} ${last.total === 1 ? 'value differs' : 'values differ'}` + (last.truncated ? `; the first ${num(last.changes.length)} are listed.` : '.') +
      (q ? ` ${rows.length} match the filter.` : '');
    if (!rows.length) { $('changes').replaceChildren(el('p', {className: 'empty'}, last.total ? 'Nothing matches the filter.' : 'No values differ.')); return; }
    $('changes').replaceChildren(table(['Where', 'What', 'Save A', 'Save B'], rows.map(c => el('tr', {},
      el('td', {className: 'path'}, c.labels.slice(2).map(String).join(' › ') || c.section,
        el('div', {className: 'raw'}, c.section)),
      el('td', {}, el('span', {className: 'tag'}, what[c.change] || c.change)),
      el('td', {className: 'path'}, shown(c.a)), el('td', {className: 'path'}, shown(c.b))))));
  }

  async function compare(ev) {
    ev.preventDefault();
    const a = $('a').value, b = $('b').value;
    if (a === b) { status(ERR.same_file, true); return; }
    status('Comparing…');
    $('go').disabled = true;
    try {
      last = await getJSON(`/api/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      $('out').hidden = false;
      renderMoney(last.money);
      renderSections(last.sections);
      renderChanges();
      status(last.same ? 'These two saves are the same.' : `A: ${last.a.title || a}. B: ${last.b.title || b}.`);
    } catch (e) {
      status(ERR[e.code] || 'The comparison failed. Try again.', true);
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
