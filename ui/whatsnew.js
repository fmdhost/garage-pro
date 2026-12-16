// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// What's new in Garage Pro (whatsnew.html): what this fork added to Save Garage, newest first, in English and Arabic.
// Opening the page marks the newest entry as seen, which takes the "New" badge off the main page's footer link.
'use strict';
(() => {
  const NEWS = [
    {when: '2026-12-16', en: 'Its own window, theme and checks', ar: 'نافذة وثيم وفحص خاص فيه', items: [
      ['On a Mac, Garage Pro opens in its own window with a Dock icon, not a browser tab.', 'على الماك يفتح Garage Pro في نافذته الخاصة وأيقونته في الـ Dock، مو في تبويب متصفح.'],
      ['A GTA VI night theme: fuchsia, sunset orange and teal on night navy, with a logo that lights up like a neon sign and views that rise in.', 'ثيم ليل GTA VI: فوشي وبرتقالي غروب وتركوازي على كحلي ليلي، وشعار يشتغل مثل لوحة نيون، والصفحات تطلع بحركة ناعمة.'],
      ['Save health check: the structure, sections, end of file, size, inventories and money of a save, before you edit it or send it back.', 'فحص سلامة الحفظ: البنية والأقسام ونهاية الملف والحجم والمخزون والفلوس، قبل ما تعدّل أو ترجّع الحفظ.'],
      ['The packaged app keeps its own port (7284) and data folder, so it never mixes with an installed Save Garage.', 'النسخة المثبّتة لها منفذ (7284) ومجلد بيانات خاص، فما تتداخل مع Save Garage لو كان مثبّت.'],
    ]},
    {when: '2026-12-16', en: 'Garage Pro\'s own logo and the Mac app', ar: 'شعار Garage Pro وتطبيق الماك', items: [
      ['A logo of its own: a roof line over GP.', 'شعار خاص: خط سقف فوق GP.'],
      ['GaragePro.app for Apple silicon and Intel Macs, built and started on every change.', 'تطبيق GaragePro.app لأجهزة Apple Silicon وIntel، يتبنى ويتجرّب مع كل تعديل.'],
    ]},
    {when: '2026-12-15', en: 'Compare saves', ar: 'مقارنة حفظين', items: [
      ['Pick two saves and see every money row, section and value that differs.', 'اختر حفظين وشوف كل حساب فلوس وقسم وقيمة تختلف بينهم.'],
    ]},
    {when: '2026-12-15', en: 'Safer under the hood', ar: 'أمان أكثر من الداخل', items: [
      ['Never installs Save Garage\'s official releases over Garage Pro.', 'ما يثبّت تحديثات Save Garage الرسمية فوق Garage Pro أبد.'],
      ['7,000 tests run offline on every change, in a real browser too.', '٧٠٠٠ اختبار تشتغل بدون إنترنت مع كل تعديل، وفي متصفح حقيقي بعد.'],
      ['The engine\'s biggest file split into eleven sections, word for word.', 'أكبر ملف في المحرك انقسم إلى ١١ قسم بنفس الكود حرف بحرف.'],
    ]},
  ];

  document.addEventListener('DOMContentLoaded', () => {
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
    try { localStorage.setItem('garagepro-whatsnew-seen', NEWS[0].when); } catch { /* private mode */ }
  });
})();
