// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Garage Pro on the main page: the opening logo (once per session), views coming in with a short rise, the "New" badge
// on What's new until it has been opened for this version, the Tools bar under the steps, keyboard shortcuts, and the
// check before Send back (GET /api/health for each open save). Nothing here changes a save.
'use strict';
(() => {
  const WHATSNEW_VERSION = '2026-12-26.1';         // the newest entry in whatsnew.js (its SEEN)
  const reduced = () => (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) ||
    document.documentElement.getAttribute('data-motion') === 'reduce';
  // the language menu's choice (it changes before i18n.js has loaded and saved the new language), else the saved one
  // (the menu's own value only after a change: until i18n.js has filled it in, it reads 'en' whatever was saved)
  let chosen = null;
  const lang = () => {
    if (chosen) return chosen;
    try { return localStorage.getItem('save-garage-language') || 'en'; } catch { return 'en'; }
  };
  const store = {
    get(k) { try { return sessionStorage.getItem(k) || localStorage.getItem(k); } catch { return null; } },
    session(k, v) { try { sessionStorage.setItem(k, v); } catch { /* private mode */ } },
  };

  function splash() {
    if (reduced() || store.get('garagepro-splash')) return;
    store.session('garagepro-splash', '1');
    const s = document.createElement('div');
    s.className = 'gp-splash';
    s.setAttribute('aria-hidden', 'true');
    const img = Object.assign(document.createElement('img'), {src: 'art/garagepro-wordmark.svg', alt: ''});
    const p = document.createElement('p');
    p.append(lang() === 'ar' ? 'من تطوير ' : 'by ', Object.assign(document.createElement('b'), {textContent: 'Fahad'}));
    s.append(img, p);
    document.body.append(s);
    setTimeout(() => s.remove(), 2400);
  }

  // Car Editor Studio: put a word on its way out (the bare x becomes "Back"), and on the Back buttons of its part lists
  function studioBack() {
    const main = document.getElementById('main');
    if (!main || !window.MutationObserver) return;
    const word = () => lang() === 'ar' ? 'رجوع' : 'Back';
    const set = () => {
      if (!document.body.classList.contains('st-open')) return;
      for (const b of main.querySelectorAll('.st .st-top .st-icon[data-act="st-exit"], .st .st-back')) {
        const cls = b.matches('.st-back') ? 'st-back-t' : 'st-exit-t';
        let t = b.querySelector('.' + cls);
        if (!t) { t = document.createElement('span'); t.className = cls; t.setAttribute('data-no-i18n', ''); b.append(t); }
        if (t.textContent !== word()) t.textContent = word();
      }
    };
    new MutationObserver(set).observe(main, {childList: true, subtree: true});
    new MutationObserver(set).observe(document.body, {attributes: true, attributeFilter: ['class']});
    set();
    // Escape always gets you out: it first closes an open part list (the studio's own handler), and with none open it
    // leaves the studio, as its Back button does. Looked at before the studio's handler runs (capture on window).
    window.addEventListener('keydown', e => {
      if (e.key !== 'Escape' || e.defaultPrevented || !document.body.classList.contains('st-open')) return;
      const t = e.target;
      if (t && (t.isContentEditable || (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) && t.value))) return;   // Escape clears a search first
      if (document.querySelector('dialog[open], .modal.is-open, [role="dialog"]:not(.st)')) return;
      if (main.querySelector('.st .st-ph .st-back')) return;            // a list is open: the studio closes it
      const out = main.querySelector('.st .st-top .st-icon[data-act="st-exit"]');
      if (out) { e.preventDefault(); out.click(); }
    }, true);
  }

  function rises() {
    const main = document.getElementById('main');
    if (!main || !window.MutationObserver) return;
    new MutationObserver(list => {
      if (reduced()) return;
      for (const m of list) {
        let n = 0;
        for (const el of m.addedNodes) {
          if (el.nodeType === 1 && n++ < 6) {
            el.classList.remove('gp-enter');
            void el.offsetWidth;                       // restart the animation when a view is drawn again
            el.classList.add('gp-enter');
          }
        }
      }
    }).observe(main, {childList: true});
  }

  function badge() {
    const a = document.getElementById('gp-whatsnew');
    if (!a) return;
    let seen = null;
    try { seen = localStorage.getItem('garagepro-whatsnew-seen'); } catch { /* private mode */ }
    if (seen !== WHATSNEW_VERSION) {
      for (const x of [a, document.getElementById('gp-whatsnew-bar')]) if (x) x.setAttribute('data-fresh', lang() === 'ar' ? 'جديد' : 'New');
    }
    credit();
  }

  // the footer's Garage Pro line in the page's language
  const CREDIT = {
    en: {by: [' by '], links: {'packs.html': 'Packs and kits', 'search.html': 'Search a save', 'compare.html': 'Compare saves', 'health.html': 'Save health check', 'ps5.html': 'PS5 connection check', 'profile.html': 'Save card', 'history.html': 'History of changes', 'whatsnew.html': 'What\'s new in Garage Pro'}},
    ar: {by: [' من تطوير '], links: {'packs.html': 'الباكات والأطقم', 'search.html': 'البحث في الحفظ', 'compare.html': 'مقارنة حفظين', 'health.html': 'فحص سلامة الحفظ', 'ps5.html': 'فحص الاتصال بالـPS5', 'profile.html': 'بطاقة الحفظ', 'history.html': 'سجل التعديلات', 'whatsnew.html': 'وش الجديد في Garage Pro'}},
  };
  function credit() {
    const c = CREDIT[lang() === 'ar' ? 'ar' : 'en'];
    for (const link of document.querySelectorAll('.gp-credit a')) link.textContent = c.links[link.getAttribute('href')] || link.textContent;
    const by = document.querySelector('.gp-credit > span');
    if (by) by.replaceChildren(Object.assign(document.createElement('b'), {textContent: 'Garage Pro'}), c.by[0],
      Object.assign(document.createElement('span'), {className: 'gp-by', textContent: 'Fahad'}));
  }

  // ------------------------------------------------------------------ the Tools bar
  const ar = () => lang() === 'ar';
  const TOOLS = [
    ['#gp-next', 'i-check', "What's next", 'الخطوة الجاية'],          // gpnext.js: over this page, not a page of its own
    ['#gp-library', 'i-search', 'Library', 'المكتبة'],
    ['packs.html', 'i-gun', 'Packs and kits', 'الباكات والأطقم'],
    ['search.html', 'i-search', 'Search a save', 'البحث في الحفظ'],
    ['compare.html', 'i-copy', 'Compare saves', 'مقارنة حفظين'],
    ['health.html', 'i-health', 'Health check', 'فحص السلامة'],
    ['ps5.html', 'i-pair', 'PS5 check', 'فحص الـPS5'],
    ['profile.html', 'i-cash', 'Save card', 'بطاقة الحفظ'],
    ['history.html', 'i-check', 'History', 'السجل'],
    ['whatsnew.html', 'i-sparkles', 'What\'s new', 'وش الجديد'],
  ];
  const icon = id => {
    const known = document.getElementById(id) ? id : 'i-search';
    return `<svg class="icon" aria-hidden="true"><use href="#${known}"/></svg>`;
  };
  function toolsBar() {
    const route = document.getElementById('route');
    document.getElementById('gp-tools')?.remove();
    if (!route) return;
    const nav = document.createElement('nav');
    nav.id = 'gp-tools';
    nav.className = 'gp-tools';
    nav.setAttribute('aria-label', ar() ? 'أدوات Garage Pro' : 'Garage Pro tools');
    nav.setAttribute('data-no-i18n', '');
    nav.innerHTML = `<span class="gp-tools-title">${ar() ? 'الأدوات' : 'Tools'}</span>` +
      TOOLS.map(([href, ic, en, a]) => `<a class="gp-tool${href === 'whatsnew.html' ? ' gp-new' : ''}" href="${href}"${href === 'whatsnew.html' ? ' id="gp-whatsnew-bar"' : ''}>${icon(ic)}<span>${ar() ? a : en}</span></a>`).join('') +
      `<span class="gp-tools-keys" title="${ar() ? 'اختصارات' : 'Shortcuts'}"><kbd>Alt</kbd>+<kbd>1</kbd>–<kbd>6</kbd> ${ar() ? 'الخطوات' : 'steps'} · <kbd>Alt</kbd>+<kbd>K</kbd> ${ar() ? 'الأدوات' : 'tools'}</span>`;
    // above the footer (Save Garage 1.67.0's masthead is one sticky bar, already at its height limit on small screens):
    // out of the sticky bar, so it never covers the page or slides under it; on a wide screen with the new look it
    // stands in the side bar instead (garagepro.css)
    const foot = document.querySelector('.shell-main > .foot') || document.querySelector('.foot');
    if (foot) foot.before(nav); else route.after(nav);
    lookButton(nav);
  }

  // ------------------------------------------------------------------ Garage Pro's version and its own updates
  // GET /api/gp/update (engine/gpupdate.py): the version in the Tools bar, and while a newer one is on its way or ready,
  // a button: Restart to update (POST {"action": "restart"}). An older engine without the route shows nothing.
  let upd = null, asked = 0, checking = false;      // asked: when Check for updates was pressed, for its answer
  const UPD = {
    en: {ready: v => `Restart to update to ${v}`, dl: (v, p) => `Downloading ${v}… ${p}`, avail: v => `Update ${v} is out`,
      move: 'Move Garage Pro to Applications to update it automatically', ro: 'Garage Pro can\'t write to its folder: download the update',
      restarting: 'Restarting…', current: 'Up to date', check: 'Check for updates', checking: 'Checking…', failed: 'Update check failed',
      offline: 'No connection: try again later'},
    ar: {ready: v => `أعد التشغيل للتحديث إلى ${v}`, dl: (v, p) => `جاري تنزيل ${v}… ${p}`, avail: v => `نزل تحديث ${v}`,
      move: 'انقل Garage Pro لمجلد Applications عشان يتحدث تلقائيًا', ro: 'Garage Pro ما يقدر يكتب في مجلده: نزّل التحديث يدويًا',
      restarting: 'جاري إعادة التشغيل…', current: 'محدّث', check: 'تحقق من التحديث', checking: 'جاري التحقق…', failed: 'تعذّر التحقق من التحديث',
      offline: 'ما فيه اتصال: جرّب بعدين'},
  };
  async function updates(post) {
    if (post && post.action === 'check') { checking = true; drawUpdate(); }
    try {
      const r = await fetch('/api/gp/update', post ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(post)} : {credentials: 'same-origin'});
      if (!r.ok && r.status !== 409) return;
      upd = await r.json();
    } catch { return; } finally { if (post && post.action === 'check') checking = false; }
    drawUpdate();
  }
  function drawUpdate() {
    const bar = document.getElementById('gp-tools');
    if (!bar || !upd || !upd.current) return;
    const W = UPD[ar() ? 'ar' : 'en'];
    let box = document.getElementById('gp-update');
    if (!box) {
      box = Object.assign(document.createElement('span'), {id: 'gp-update', className: 'gp-update'});
      bar.querySelector('.gp-tools-keys')?.before(box);
    }
    const ver = `<span class="gp-ver" title="Garage Pro">v${esc(upd.current.replace(/-dev$/, ''))}${/-dev$/.test(upd.current) ? '<small>dev</small>' : ''}</span>`;
    let act = '';
    if (upd.restarting) act = `<span class="gp-upd-note">${W.restarting}</span>`;
    else if (upd.status === 'ready') act = `<button type="button" class="gp-upd-btn" data-gp-upd="restart">${esc(W.ready(upd.latest))}</button>`;
    else if (upd.status === 'downloading') act = `<span class="gp-upd-note">${esc(W.dl(upd.latest, upd.total ? Math.floor(100 * upd.progress / upd.total) + '%' : ''))}</span>`;
    else if (upd.status === 'available') act = `<a class="gp-upd-link" href="${esc(upd.page)}" target="_blank" rel="noopener noreferrer" title="${esc(upd.why === 'translocated' ? W.move : upd.why === 'read_only' ? W.ro : '')}">${esc(W.avail(upd.latest))}</a>` +
      (upd.why ? '' : ` <button type="button" class="gp-upd-btn" data-gp-upd="download">↓</button>`);
    else if (upd.why === 'translocated') act = `<span class="gp-upd-note">${esc(W.move)}</span>`;
    // Check for updates: always there, except while one is downloading, ready or installing; its answer stays a minute
    if (!upd.restarting && upd.status !== 'ready' && upd.status !== 'downloading') {
      const fresh = Date.now() - asked < 60000;
      const said = checking ? W.checking : fresh && upd.status === 'current' ? '✓ ' + W.current
        : fresh && upd.status === 'offline' ? W.offline : fresh && upd.status === 'failed' ? W.failed : '';
      act += (said ? ` <span class="gp-upd-note">${esc(said)}</span>` : '') +
        ` <button type="button" class="gp-upd-check" data-gp-upd="check" title="${esc(W.check)}" aria-label="${esc(W.check)}"${checking ? ' disabled' : ''}>↻ <span>${esc(W.check)}</span></button>`;
    }
    const html = ver + act;
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  }
  function watchUpdates() {
    document.addEventListener('click', e => {
      const b = e.target.closest && e.target.closest('[data-gp-upd]');
      if (!b) return;
      b.disabled = true;
      if (b.dataset.gpUpd === 'check') asked = Date.now();
      updates({action: b.dataset.gpUpd});
    });
    // a check when the last one is over half an hour old: on opening the page and on coming back to it
    const stale = () => upd && upd.current && !checking && upd.status !== 'downloading' && upd.status !== 'ready' &&
      (!upd.checked || Date.now() / 1000 - upd.checked > 1800);
    updates().then(() => { if (stale()) updates({action: 'check'}); });
    window.addEventListener('focus', () => { if (stale()) updates({action: 'check'}); });
    setInterval(() => updates(), 30000);
    setInterval(() => { if (upd && upd.status === 'downloading') updates(); }, 2000);   // the progress, while downloading
  }

  // each status pill's full text as its tooltip, and the Help button (an icon now) keeps its name for the tooltip
  function statusTitles() {
    const st = document.getElementById('status');
    const help = document.getElementById('help-pill');
    const set = () => {
      for (const p of st ? st.querySelectorAll('.pill') : []) { const t = p.textContent.trim(); if (p.title !== t) p.title = t; }
      if (help) { const t = help.textContent.trim(); if (t && help.title !== t) help.title = t; }
    };
    if (window.MutationObserver) {
      if (st) new MutationObserver(set).observe(st, {childList: true, subtree: true, characterData: true});
      if (help) new MutationObserver(set).observe(help, {childList: true, subtree: true, characterData: true});
    }
    set();
  }

  // ------------------------------------------------------------------ keyboard: Alt+1..6 the steps, Alt+K the tools
  function keys() {
    document.addEventListener('keydown', e => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return;
      const t = e.target;
      if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
      const n = /^Digit([1-6])$/.exec(e.code);
      if (n) {
        const step = document.querySelectorAll('#route .steps .step')[+n[1] - 1];
        if (step && !step.disabled) { e.preventDefault(); step.click(); }
      } else if (e.code === 'KeyK') {
        const first = document.querySelector('#gp-tools a');
        if (first) { e.preventDefault(); first.focus(); }
      }
    });
  }

  // ------------------------------------------------------------------ the check before Send back
  // Shown above the Send back step: each open, decrypted save checked with GET /api/health (read only). A save with a
  // problem links to its full report. Checked again when the open saves change, or after a minute.
  let pre = {key: '', at: 0, busy: false, out: null};
  const currentStep = () => document.querySelector('#route .steps .step.current')?.dataset.view || '';
  async function preflight() {
    const main = document.getElementById('main');
    let box = document.getElementById('gp-preflight');
    if (currentStep() !== 'send' || !main) { if (box) box.hidden = true; return; }
    if (!box) {
      box = Object.assign(document.createElement('section'), {id: 'gp-preflight', className: 'gp-preflight'});
      box.setAttribute('data-no-i18n', '');
      box.setAttribute('aria-live', 'polite');
      main.before(box);
    }
    box.hidden = false;
    if (pre.busy) return;
    let st;
    try { st = await (await fetch('/api/state', {credentials: 'same-origin'})).json(); } catch { return; }
    const saves = (st.slots || []).filter(x => x && x.file && !x.decrypt).slice(0, 16);
    const key = saves.map(x => x.file + ':' + (x.edited || x.changed || x.size || '')).join('|');
    if (key === pre.key && Date.now() - pre.at < 60000 && pre.out) { draw(box, pre.out); return; }
    pre.busy = true;
    try {
      const out = [];
      for (const sv of saves) {
        try {
          const r = await (await fetch('/api/health?file=' + encodeURIComponent(sv.file), {credentials: 'same-origin'})).json();
          out.push({file: sv.file, title: sv.title || sv.file, status: r.status || 'info', bad: (r.checks || []).filter(c => c.status === 'fail' || c.status === 'warn')});
        } catch { out.push({file: sv.file, title: sv.title || sv.file, status: 'info', bad: []}); }
      }
      pre = {key, at: Date.now(), busy: false, out};
      draw(box, out);
    } finally { pre.busy = false; }
  }
  const esc = v => String(v).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);
  function draw(box, out) {
    if (!out.length) { box.hidden = true; return; }
    const worst = out.some(o => o.status === 'fail') ? 'fail' : out.some(o => o.status === 'warn') ? 'warn' : 'ok';
    const A = ar();
    const head = worst === 'ok'
      ? (A ? `فحصنا ${out.length} حفظ قبل الإرسال: كلها سليمة.` : `Garage Pro checked ${out.length} ${out.length === 1 ? 'save' : 'saves'} before sending: all healthy.`)
      : worst === 'fail'
        ? (A ? 'فيه حفظ فيه مشكلة: شيّك عليه قبل ما ترسله.' : 'One of these saves has a problem: look at it before you send it back.')
        : (A ? 'فيه حفظ يستاهل تشيّك عليه قبل الإرسال.' : 'One of these saves is worth a look before you send it back.');
    const rows = out.filter(o => o.status === 'fail' || o.status === 'warn').map(o =>
      `<li class="${o.status}"><b>${esc(o.title)}</b> <span>${esc(o.bad.map(c => c.detail).join('; ').slice(0, 220))}</span> <a href="health.html?file=${encodeURIComponent(o.file)}">${A ? 'التقرير الكامل' : 'Full report'}</a></li>`).join('');
    const html = `<span class="gp-pf-dot ${worst}"></span><div><p class="gp-pf-head">${head}</p>${rows ? `<ul>${rows}</ul>` : ''}</div>`;
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; box.className = 'gp-preflight ' + worst; }
  }
  function watchSteps() {
    const route = document.getElementById('route');
    if (!route || !window.MutationObserver) return;
    let queued = false;
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      setTimeout(() => { queued = false; preflight(); }, 150);
    }).observe(route, {subtree: true, attributes: true, attributeFilter: ['class'], childList: true});
    setInterval(() => { if (currentStep() === 'send') preflight(); }, 20000);
  }

  // the Display dialog's first colour theme ("Original": no data-palette) is Garage Pro's own look, so it carries Garage
  // Pro's name and colours; the other themes stay Save Garage's, for players who want them
  const OWN_THEME = {
    en: "Garage Pro's GTA VI colours: fuchsia, sunset orange and teal on night navy. The default.",
    ar: 'ألوان Garage Pro المستوحاة من GTA VI: فوشي وبرتقالي الغروب وتركوازي على كحلي الليل. هي الافتراضية.'};
  function ownTheme() {
    const name = document.querySelector('label[for="ap-palette-original"] .cv-opt-name');
    if (!name) return;
    // data-no-i18n: a name, and words already in the player's language, that i18n.js should neither translate nor count
    if (name.textContent !== 'Garage Pro') { name.setAttribute('data-no-i18n', ''); name.textContent = 'Garage Pro'; }
    const desc = document.getElementById('ap-palette-original-desc'), want = OWN_THEME[lang()];
    if (desc && want && desc.textContent !== want) { desc.setAttribute('data-no-i18n', ''); desc.textContent = want; }
  }
  function watchThemes() {
    ownTheme();
    if (window.MutationObserver) new MutationObserver(ownTheme).observe(document.body, {childList: true, subtree: true});
  }

  // Garage Pro: the PS5 and this computer on two networks (app.py console.sameSubnet / thisComputer). Downloads can still
  // work, but the PS5 can't connect back to this computer, so sending back ends in NW-102264-5 or CE-120064-3 (a player,
  // 19 Dec 2026: this computer 172.17.0.5 on one router, the PS5 192.168.2.77 on another). Said plainly, with both
  // addresses, above every step.
  let netBusy = false;
  async function netWarn() {
    if (netBusy || document.hidden) return;
    let st;
    netBusy = true;
    try { st = await (await fetch('/api/state', {credentials: 'same-origin'})).json(); } catch { return; } finally { netBusy = false; }
    const c = st && st.console, main = document.getElementById('main');
    let box = document.getElementById('gp-netwarn');
    if (!c || c.sameSubnet !== false || !main) { if (box) box.hidden = true; return; }
    if (!box) {
      box = Object.assign(document.createElement('section'), {id: 'gp-netwarn', className: 'gp-netwarn'});
      box.setAttribute('data-no-i18n', ''); box.setAttribute('role', 'alert');
      main.before(box);
    }
    const A = ar(), ps = esc(c.host || ''), me = esc(c.thisComputer || '');
    const html = A
      ? `<p class="gp-nw-head">جهاز PS5 والكمبيوتر على شبكتين مختلفتين</p><p>الـPS5 على <b dir="ltr">${ps}</b> والكمبيوتر على <b dir="ltr">${me || '؟'}</b>. التنزيل ممكن يشتغل، بس الإرسال للـPS5 يفشل (NW-102264-5 أو CE-120064-3) لأن الـPS5 ما يقدر يوصل للكمبيوتر.</p><p><b>الحل:</b> وصّل الاثنين على نفس الواي فاي (نفس الاسم ونفس الراوتر)، مو واحد على 5G وواحد على شبكة ثانية أو مقوّي. أو وصّلهم بكيبل على نفس الراوتر. وطفّ أي VPN على الكمبيوتر.</p><p><a href="ps5.html">افتح فحص الـPS5 ←</a></p>`
      : `<p class="gp-nw-head">Your PS5 and this computer are on two different networks</p><p>The PS5 is at <b dir="ltr">${ps}</b> and this computer at <b dir="ltr">${me || '?'}</b>. Downloading may work, but sending back fails (NW-102264-5 or CE-120064-3), because the PS5 can't reach this computer.</p><p><b>Fix:</b> connect both to the same Wi-Fi (same name, same router), not one on a second network or extender, or plug both into the same router. Turn off any VPN on this computer.</p><p><a href="ps5.html">Open the PS5 check →</a></p>`;
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
    box.hidden = false;
  }
  function watchNetwork() { netWarn(); setInterval(netWarn, 15000); }

  // ------------------------------------------------------------------ the Send step's own check (Dec 2026)
  // On reaching Send, the PS5 connection check (GET /api/gp/ps5check, engine/gpps5check.py) runs by itself, and what
  // would make the send back fail is said above the page with its fix, before the player sends: Windows Firewall (Fix it:
  // Save Garage's own POST /api/firewall/allow, Windows asks first) and a VPN or proxy. Two networks: netWarn says it.
  // Nothing is changed without a click; nothing shows when all is well. Once per visit to Send, at most every 90 s.
  let sendAsked = 0, sendBusy = false, sendWas = false;
  const SEND_WORDS = {
    en: {head: 'Before you send: fix this first', fw: 'Windows Firewall blocks the PS5', fwD: 'Press Fix it: Windows asks for permission, then Garage Pro adds its rules for your home network.',
      vpn: 'A VPN or proxy is on', vpnD: n => `Turn it off while you send${n ? ' (' + n + ')' : ''}: it carries the PS5's connection away from this computer.`,
      fix: 'Fix it', fixing: 'Fixing…', fixed: 'Fixed', more: 'Open the PS5 check', code: 'A code on the PS5? Look it up',
      hl: t => `The edited copy of “${t}” fails a save health check`, hlD: 'The PS5 or the game may refuse it. Look at what failed before you send it.', hlGo: 'Open the save health check'},
    ar: {head: 'قبل ما ترسل: صلّح هذا أول', fw: 'جدار حماية الويندوز يمنع الـPS5', fwD: 'اضغط «صلّحها»: الويندوز يطلب الإذن، وبعدها Garage Pro يضيف قواعده لشبكة بيتك.',
      vpn: 'فيه VPN أو بروكسي شغّال', vpnD: n => `طفّه وأنت ترسل${n ? ' (' + n + ')' : ''}: ياخذ اتصال الـPS5 بعيد عن الكمبيوتر.`,
      fix: 'صلّحها', fixing: 'يصلّح…', fixed: 'تم', more: 'افتح فحص الـPS5', code: 'طلع لك كود في الـPS5؟ اعرف معناه',
      hl: t => `النسخة المعدّلة من «${t}» ما نجحت في فحص سلامة الحفظ`, hlD: 'ممكن الـPS5 أو اللعبة يرفضونها. شوف وش اللي فشل قبل ما ترسل.', hlGo: 'افتح فحص سلامة الحفظ'}};
  async function sendCheck(force) {
    const onSend = currentView() === 'send';
    const box = document.getElementById('gp-sendcheck');
    if (!onSend) { if (box) box.hidden = true; sendWas = false; return; }
    if (sendBusy || (!force && sendWas && Date.now() - sendAsked < 90000)) return;
    sendWas = true; sendAsked = Date.now(); sendBusy = true;
    let r;
    try { r = await (await fetch('/api/gp/ps5check', {credentials: 'same-origin'})).json(); } catch { return; } finally { sendBusy = false; }
    if (currentView() !== 'send') return;
    const W = SEND_WORDS[ar() ? 'ar' : 'en'];
    const issues = (r && r.checks || []).filter(c => (c.id === 'firewall' && c.status === 'fail') || (c.id === 'vpn' && c.status !== 'ok' && c.status !== 'skip'));
    // and each edited save as it would be sent (GET /api/health?edited=1, engine/savehealth.py): a failed check is said too
    try {
      const st = await (await fetch('/api/state', {credentials: 'same-origin'})).json();
      for (const sl of (st && st.slots || []).filter(x => x.modified).slice(0, 6)) {
        const h = await (await fetch('/api/health?edited=1&file=' + encodeURIComponent(sl.file), {credentials: 'same-origin'})).json();
        if (h && h.status === 'fail') issues.push({id: 'health', title: h.title || sl.subtitle || sl.file});
      }
    } catch { /* the health check is a help, never a stop */ }
    let b = document.getElementById('gp-sendcheck');
    if (!issues.length) { if (b) b.hidden = true; return; }
    const main = document.getElementById('main');
    if (!main) return;
    if (!b) {
      b = Object.assign(document.createElement('section'), {id: 'gp-sendcheck', className: 'gp-netwarn gp-sendcheck'});
      b.setAttribute('data-no-i18n', ''); b.setAttribute('role', 'alert');
      main.before(b);
    }
    const names = c => esc(((c.data || {}).adapters || []).join(', ') || ((c.data || {}).proxy ? 'proxy' : ''));
    b.innerHTML = `<p class="gp-nw-head">${esc(W.head)}</p>` + issues.map(c => c.id === 'firewall'
      ? `<p><b>${esc(W.fw)}</b><br>${esc(W.fwD)} <button type="button" class="gp-upd-btn" data-gp-fixfw>${esc(W.fix)}</button></p>`
      : c.id === 'health' ? `<p><b>${esc(W.hl(c.title))}</b><br>${esc(W.hlD)} <a href="health.html">${esc(W.hlGo)}</a></p>`
      : `<p><b>${esc(W.vpn)}</b><br>${W.vpnD(names(c))}</p>`).join('') +
      `<p><a href="ps5.html">${esc(W.more)} ←</a> · <a href="ps5.html#code-title">${esc(W.code)}</a></p>`.replace(' ←', ar() ? ' ←' : ' →');
    b.hidden = false;
    b.querySelector('[data-gp-fixfw]')?.addEventListener('click', async e => {
      const btn = e.currentTarget;
      btn.disabled = true; btn.textContent = W.fixing;
      try {
        const res = await fetch('/api/firewall/allow', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: '{}'});
        if (!res.ok) throw new Error();
        btn.textContent = W.fixed; setTimeout(() => sendCheck(true), 1500);
      } catch { btn.disabled = false; btn.textContent = W.fix; }
    });
  }

  // ------------------------------------------------------------------ the new look (Garage Pro), and Classic
  // html.gp-look-new turns on Garage Pro's new look (garagepro.css, rules under .gp-look-new); Classic is Save Garage's own look.
  // Only the look changes: every feature is the same either way. Kept in this browser ('gp-look'); new by default.
  const LOOK_KEY = 'gp-look';
  const lookNow = () => { try { return localStorage.getItem(LOOK_KEY) === 'classic' ? 'classic' : 'new'; } catch { return 'new'; } };
  function applyLook() {
    document.documentElement.classList.toggle('gp-look-new', lookNow() === 'new');
    const b = document.getElementById('gp-look');
    if (b) b.textContent = ar() ? (lookNow() === 'new' ? 'الشكل: جديد' : 'الشكل: كلاسيكي') : (lookNow() === 'new' ? 'Look: New' : 'Look: Classic');
    hero();
  }
  function lookButton(nav) {
    const b = Object.assign(document.createElement('button'), {type: 'button', id: 'gp-look', className: 'gp-tool gp-look'});
    b.title = ar() ? 'بدّل بين شكل Garage Pro الجديد وشكل Save Garage الكلاسيكي' : 'Switch between Garage Pro\'s new look and Save Garage\'s classic look';
    b.addEventListener('click', () => {
      try { localStorage.setItem(LOOK_KEY, lookNow() === 'new' ? 'classic' : 'new'); } catch { /* private window */ }
      applyLook();
    });
    nav.append(b);
    applyLook();
  }

  // the first step's hero: a Vice City scene, Lucia and Jason, and a strip of standout cars (ui/art, CREDITS.md)
  const HERO_CARS = [['Gold Rush Tempesta', '1044926f-6a3806d9'], ['Purple Drank Emerus', '4ee74355-c40c688d'],
    ['Dolce Vita RSX', 'bb78956a-dcfa746e'], ['Pink Gin Tulip', '1004eda4-6d630011'], ['Twinstripe Vigero', '1635c007-1c1470af'],
    ['Midnight Sun Avarus', '81e38f7f-b0a71748'], ['Dragon Gate Furia', '3944d5a0-236436bf'], ['Preziosa Cheetah', '0d4e5f4d-e7ef6335'],
    ['Tsunami Zorrusso', 'd757d97d-56b9d012'], ['Cherry Bomb Chino', '14d69010-c08cd01e']];
  function currentView() { return document.querySelector('#route .step.current')?.dataset.view || ''; }
  function hero() {
    const show = document.documentElement.classList.contains('gp-look-new') && currentView() === 'connect';
    let h = document.getElementById('gp-hero');
    if (!show) { if (h) h.hidden = true; return; }
    const A = ar();
    const key = A ? 'ar' : 'en';
    if (!h || h.dataset.lang !== key) {
      h?.remove();
      const cars = HERO_CARS.map(([n, f]) => `<figure class="gp-hero-car"><img src="art/standouts/${f}.webp" alt="" loading="lazy" width="230" height="130"><figcaption dir="ltr">${n}</figcaption></figure>`).join('');
      h = Object.assign(document.createElement('section'), {id: 'gp-hero', className: 'gp-hero'});
      h.dataset.lang = key;
      h.setAttribute('data-no-i18n', '');
      h.setAttribute('aria-label', A ? 'مرحبًا في Garage Pro' : 'Welcome to Garage Pro');
      h.innerHTML = `<div class="gp-hero-bg" aria-hidden="true"></div><div class="gp-hero-shade" aria-hidden="true"></div>
        <div class="gp-hero-copy"><span class="gp-hero-kick">${A ? 'محرر حفظات قصة GTA VI' : 'Story save editor for GTA VI'}</span>
          <h2 class="gp-hero-title" dir="ltr">VICE CITY<br><span>YOUR WAY</span></h2>
          <p class="gp-hero-lead">${A ? 'فلوس، سيارات، أسلحة، ملابس وشخصيات. نزّل حفظك، عدّله، ورجّعه للعبة بدقايق.' : 'Money, cars, guns, outfits and characters. Download your save, edit it, and send it back in minutes.'}</p></div>
        <div class="gp-hero-cast" aria-hidden="true"><figure class="gp-hero-card lu"><img src="art/lucia-portrait-1200.webp" alt=""><figcaption>${A ? 'لوسيا' : 'Lucia'}</figcaption></figure>
          <figure class="gp-hero-card ja"><img src="art/jason-portrait-1200.webp" alt=""><figcaption>${A ? 'جيسون' : 'Jason'}</figcaption></figure></div>
        <div class="gp-hero-strip" aria-label="${A ? 'سيارات مميزة تقدر تضيفها لكراجك' : 'Standout cars you can add to your garage'}"><div class="gp-hero-row">${cars}${cars.replace(/<figure /g, '<figure aria-hidden="true" ')}</div></div>`;
      // above the page, not in the masthead (sticky since Save Garage 1.67.0: the hero would stay on screen)
      document.getElementById('main')?.before(h);
    }
    h.hidden = false;
  }
  function watchHero() {
    const route = document.getElementById('route');
    // where the steps row is wider than its room and scrolls: keep the current step in view
    const keep = () => {
      const r = document.getElementById('route'), c = r?.querySelector('.step.current');
      if (!c || r.scrollWidth <= r.clientWidth) return;
      const a = r.getBoundingClientRect(), b = c.getBoundingClientRect();
      if (b.left < a.left || b.right > a.right) r.scrollLeft += (b.left + b.width / 2) - (a.left + a.width / 2);
    };
    if (route && window.MutationObserver) new MutationObserver(() => { hero(); keep(); sendCheck(); }).observe(route, {subtree: true, attributes: true, attributeFilter: ['class'], childList: true});
    hero(); keep();
  }

  document.addEventListener('DOMContentLoaded', () => {
    splash(); rises(); studioBack(); toolsBar(); badge(); keys(); watchSteps(); statusTitles(); watchUpdates(); watchThemes(); watchNetwork(); watchHero();
    // the language menu: i18n.js saves the choice first, then Garage Pro's own words follow it
    document.getElementById('lang')?.addEventListener('change', ev => setTimeout(() => {
      chosen = ev.target.value || null;
      toolsBar(); badge(); drawUpdate(); pre.key = ''; if (document.getElementById('gp-preflight')) { document.getElementById('gp-preflight').dataset.html = ''; preflight(); }
    }, 0));
  });
})();
