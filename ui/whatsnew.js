// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// What's new in Garage Pro (whatsnew.html): what this fork added to Save Garage, newest first, in English and Arabic
// (whatsnew.json).
// Opening the page marks the newest entry as seen, which takes the "New" badge off the main page's footer link.
'use strict';
(() => {
  const SEEN = '2026-12-18.9992';                    // garagepro.js WHATSNEW_VERSION: bump both with a new entry
  // the entries live in whatsnew.json (newest first), which the download page's release notes read too
  let NEWS = [];

  document.addEventListener('DOMContentLoaded', async () => {
    try { NEWS = (await (await fetch('whatsnew.json', {cache: 'no-cache'})).json()).map(n => Object.assign(n, {items: n.items.map(i => [i.en, i.ar])})); } catch { NEWS = []; }
    const ar = window.GP.lang() === 'ar';
    const box = document.getElementById('news');
    NEWS.forEach((n, i) => {
      const item = document.createElement('article');
      item.className = 'news-item';
      item.style.animationDelay = (i * 90) + 'ms';
      const when = Object.assign(document.createElement('span'), {className: 'when', textContent: n.when});
      const h = Object.assign(document.createElement('h3'), {textContent: ar ? n.ar : n.en});
      const ul = document.createElement('ul');
      for (const [en, a] of n.items) ul.append(Object.assign(document.createElement('li'), {textContent: ar ? a : en}));
      item.append(when, h, ul);
      box.append(item);
    });
    try { localStorage.setItem('garagepro-whatsnew-seen', SEEN); } catch { /* private mode */ }
  });
})();
