// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The Save health check page (health.html): GET /api/health for one open save, shown as one line per check. Read only.
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const t = (k, v) => window.GP.t(k, v);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const status = (text, bad) => { $('status').textContent = text; $('status').classList.toggle('bad', !!bad); };

  async function loadSaves() {
    let st;
    try { st = await window.GP.getJSON('/api/state'); } catch { status(t('offline'), true); return; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    $('save').replaceChildren(...saves.map(s => el('option', {value: s.file}, (s.title && s.title !== s.file ? `${s.title} (${s.file})` : s.file))));
    $('go').disabled = !saves.length;
    status(saves.length ? t('saveOne', {n: saves.length}) : t('needOne'));
    const want = new URLSearchParams(location.search).get('file');
    if (want && saves.some(s => s.file === want)) { $('save').value = want; check(); }
  }

  let last = null;
  // the result as a small text file: what someone helping with a broken save needs, nothing personal (no account, no IDs)
  function report() {
    if (!last) return;
    const lines = [`Garage Pro save health report`, `Save: ${last.title || ''} (${last.file})`, `Checked: ${new Date().toISOString()}`,
      `Result: ${last.status}`, ''];
    for (const c of last.checks) lines.push(`[${c.status.toUpperCase()}] ${c.id}: ${c.detail}`);
    const a = Object.assign(document.createElement('a'), {download: `garagepro-health-${String(last.file).replace(/[^\w.-]+/g, '_')}.txt`,
      href: URL.createObjectURL(new Blob([lines.join('\n') + '\n'], {type: 'text/plain'}))});
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }

  async function check(ev) {
    ev?.preventDefault();
    status(t('checking'));
    $('go').disabled = true;
    try {
      const r = await window.GP.getJSON('/api/health?file=' + encodeURIComponent($('save').value));
      last = r;
      $('out').hidden = false;
      $('verdict').className = 'verdict ' + r.status;
      $('verdict').textContent = t('v_' + r.status);
      $('checks').replaceChildren(...r.checks.map((c, i) => {
        const box = el('div', {className: 'check ' + c.status}, el('span', {className: 'dot', title: c.status}),
          el('h3', {}, t('c_' + c.id)), el('p', {dir: 'auto'}, c.detail));   // the engine's English detail keeps its order on the Arabic page
        box.style.animationDelay = (i * 60) + 'ms';
        return box;
      }));
      status(r.title || r.file);
    } catch (e) {
      status(t(e.code === 'no_slot' ? 'noSlot' : 'failed'), true);
    } finally {
      $('go').disabled = false;
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('pick').addEventListener('submit', check);
    $('report').addEventListener('click', report);
    loadSaves();
  });
})();
