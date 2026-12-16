// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Garage Pro on the main page: the opening logo (once per session), views coming in with a short rise, and the "New"
// badge on What's new until it has been opened for this version. Nothing here touches a save or calls the engine.
'use strict';
(() => {
  const WHATSNEW_VERSION = '2026-12-16';           // the newest entry in whatsnew.html
  const reduced = () => (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) ||
    document.documentElement.getAttribute('data-motion') === 'reduce';
  const lang = () => { try { return localStorage.getItem('save-garage-language') || 'en'; } catch { return 'en'; } };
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
    if (seen !== WHATSNEW_VERSION) a.setAttribute('data-fresh', lang() === 'ar' ? 'جديد' : 'New');
    if (lang() === 'ar') {
      const t = {'compare.html': 'مقارنة حفظين', 'health.html': 'فحص سلامة الحفظ', 'whatsnew.html': 'وش الجديد في Garage Pro'};
      for (const link of document.querySelectorAll('.gp-credit a')) link.textContent = t[link.getAttribute('href')] || link.textContent;
      const by = document.querySelector('.gp-credit > span');
      if (by) by.replaceChildren(Object.assign(document.createElement('b'), {textContent: 'Garage Pro'}), ' من تطوير ',
        Object.assign(document.createElement('span'), {className: 'gp-by', textContent: 'Fahad'}));
    }
  }

  document.addEventListener('DOMContentLoaded', () => { splash(); rises(); badge(); });
})();
