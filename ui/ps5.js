// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The PS5 connection check page (ps5.html): GET /api/gp/ps5check (engine/gpps5check.py), one line per check with its
// fix. The one button fix is the Windows firewall rules: Save Garage's own POST /api/firewall/allow (a UAC prompt).
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const t = (k, v) => window.GP.t(k, v);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const MARK = {ok: '✓', warn: '!', fail: '✕', info: 'i', skip: '–'};
  const status = (text, kind) => { $('status').textContent = text; $('status').className = 'cmp-status ' + (kind || ''); };

  // error codes and addresses read left to right inside Arabic sentences
  const ltr = x => {
    const f = document.createDocumentFragment(), text = String(x == null ? '' : x);
    if (window.GP.lang() !== 'ar') { f.append(text); return f; }
    let at = 0;
    for (const m of text.matchAll(/[A-Za-z0-9(][A-Za-z0-9 .:()-]*[A-Za-z0-9)]|[A-Za-z0-9]/g)) {
      f.append(text.slice(at, m.index), Object.assign(document.createElement('bdi'), {dir: 'ltr', textContent: m[0]}));
      at = m.index + m[0].length;
    }
    f.append(text.slice(at));
    return f;
  };

  function words(c) {
    const d = c.data || {};
    const v = {name: d.name || 'PS5', host: d.host || '', ps5: d.ps5 || '', pc: d.pc || '?',
               names: (d.adapters || d.thirdParty || []).join(', ') || (d.proxy ? 'proxy' : '')};
    if (c.status === 'skip') return [t('k_' + c.id + '_ok', v) || c.id, t('k_skip')];
    if (c.id === 'ps5' && c.status === 'fail') return [t('k_ps5_fail'), t(d.known ? 'k_ps5_known_d' : 'k_ps5_fail_d', v)];
    if (c.id === 'firewall' && c.status === 'fail') return [t('k_firewall_fail'), t(d.public && !d.missing ? 'k_firewall_public_d' : 'k_firewall_fail_d')];
    const key = 'k_' + c.id + '_' + c.status;
    return [t(key, v), c.status === 'ok' ? '' : t(key + '_d', v)];
  }

  async function fixFirewall(btn) {
    btn.disabled = true; btn.textContent = t('kFixing');
    try { await window.GP.postJSON('/api/firewall/allow', {}); btn.textContent = t('kFixed'); setTimeout(run, 1500); }
    catch { btn.disabled = false; btn.textContent = t('kFix'); status(t('failed'), 'bad'); }
  }

  function draw(r) {
    const order = {fail: 0, warn: 1, info: 2, ok: 3, skip: 4};
    const list = r.checks.filter(c => c.status !== 'skip').sort((a, b) => order[a.status] - order[b.status]);
    last = list;
    $('checks').replaceChildren(...list.map(c => {
      const [head, detail] = words(c).map(ltr);
      const li = el('li', {className: 'ps5-check ' + c.status}, el('span', {className: 'ps5-mark'}, MARK[c.status]),
        el('div', {}, el('b', {}, head), detail.textContent ? el('p', {}, detail) : ''));
      if (c.fix === 'firewall') {
        const btn = el('button', {type: 'button', className: 'cmp-go small'}, t('kFix'));
        btn.addEventListener('click', () => fixFirewall(btn));
        li.lastChild.append(btn);
      }
      return li;
    }));
    status(t(r.status === 'ok' ? 'kAllOk' : r.status === 'warn' ? 'kSomeWarn' : 'kSomeFail'), r.status);
    if ($('code').value) code();
  }

  async function run() {
    $('go').disabled = true;
    status(t('kRunning'));
    try { draw(await window.GP.getJSON('/api/gp/ps5check')); }
    catch { status(t('offline'), 'bad'); }
    finally { $('go').disabled = false; }
  }

  // the code box: what a PS5 error code means and what to do (ps5codes.js), the matching check marked above
  let last = null;
  function code() {
    const q = $('code').value, out = $('code-out'), C = window.GP_PS5CODES;
    document.querySelectorAll('.ps5-check.is-code').forEach(n => n.classList.remove('is-code'));
    if (!C || !q.trim()) { out.replaceChildren(); return; }
    const hit = C.find(q);
    if (!hit) { out.replaceChildren(C.looksLikeCode(q) ? el('p', {className: 'ps5-code-none'}, t('kCodeUnknown')) : ''); return; }
    const w = hit[window.GP.lang() === 'ar' ? 'ar' : 'en'];
    out.replaceChildren(el('h3', {}, Object.assign(document.createElement('bdi'), {dir: 'ltr', textContent: hit.code})),
      el('p', {}, ltr(w.what)), el('b', {}, t('kCodeSteps')), el('ol', {}, ...w.steps.map(x => el('li', {}, ltr(x)))));
    const li = hit.check && last && document.querySelectorAll('#checks > li')[last.findIndex(c => c.id === hit.check)];
    if (li) li.classList.add('is-code');
  }

  document.addEventListener('DOMContentLoaded', () => {
    $('go').addEventListener('click', run);
    const C = window.GP_PS5CODES;
    if (C) $('codes').replaceChildren(...C.codes.map(c => el('option', {value: c})));
    $('code').addEventListener('input', code);
    const q = new URLSearchParams(location.search).get('code');       // ps5.html?code=NW-102264-5 (the Send banner)
    if (q) { $('code').value = q; code(); }
    run();
  });
})();
