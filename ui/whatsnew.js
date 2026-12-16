// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// What's new in Garage Pro (whatsnew.html): what this fork added to Save Garage, newest first, in English and Arabic.
// Opening the page marks the newest entry as seen, which takes the "New" badge off the main page's footer link.
'use strict';
(() => {
  const SEEN = '2026-12-16.3';                    // garagepro.js WHATSNEW_VERSION: bump both with a new entry
  const NEWS = [
    {when: '2026-12-16', en: 'Automatic updates, packs and your own kits', ar: 'تحديث تلقائي، باكات، وأطقمك الخاصة', items: [
      ['Garage Pro updates itself on a Mac: it downloads a new version in the background, checks its signature, and installs it when you quit or press Restart to update.', 'Garage Pro يتحدث تلقائيًا على الماك: ينزّل النسخة الجديدة بالخلفية، يتحقق من توقيعها، ويثبتها لما تقفل البرنامج أو تضغط أعد التشغيل للتحديث.'],
      ['Garage Pro has its own version number, shown in the Tools bar and in the Mac app.', 'صار لـ Garage Pro رقم إصدار خاص فيه، يظهر في شريط الأدوات وفي تطبيق الماك.'],
      ['Ready-made packs: Full arsenal, Supplies, Full wallet, Edition cars, and an Experimental pack for guns and cars held back by default.', 'باكات جاهزة: ترسانة كاملة، إمدادات، محفظة ممتلئة، سيارات الإصدارات، وباك تجريبي للأسلحة والسيارات المخفية افتراضيًا.'],
      ['My kits: save the guns, ammo, supplies, money and cars of one save, and apply them to any other.', 'أطقمي: احفظ أسلحة وذخيرة وإمدادات وفلوس وسيارات حفظ، وطبّقها على أي حفظ ثاني.'],
      ['Packs and kits keep the edits a save has already, and every one is checked on a copy of the save first.', 'الباكات والأطقم تحافظ على تعديلاتك السابقة، وكل وحدة تتجرّب على نسخة من الحفظ قبل.'],
    ]},
    {when: '2026-12-16', en: 'A cleaner look, Save search and a check before sending', ar: 'شكل أنظف، بحث في الحفظ، وفحص قبل الإرسال', items: [
      ['A calmer, more professional design: one tidy header, clear cards, smooth motion and a Tools bar on every screen.', 'تصميم أهدأ وأكثر احترافية: هيدر مرتّب، بطاقات واضحة، حركة ناعمة، وشريط أدوات في كل شاشة.'],
      ['Search a save: find every place a number, a name or a key appears.', 'البحث في الحفظ: تلاقي كل مكان يظهر فيه رقم أو اسم أو مفتاح.'],
      ['Before Send back, Garage Pro checks every open save and says if one has a problem.', 'قبل الإرسال، Garage Pro يفحص كل الحفظات المفتوحة ويقولك لو فيه مشكلة.'],
      ['Download a health report to share when you need help with a save.', 'نزّل تقرير الفحص عشان ترسله لو احتجت مساعدة في حفظ.'],
      ['Keyboard shortcuts: Alt+1 to 6 jump between steps, Alt+K opens the Tools.', 'اختصارات الكيبورد: Alt مع 1 إلى 6 تنقلك بين الخطوات، و Alt+K يفتح الأدوات.'],
      ['The app is called Garage Pro everywhere: the page, dialogs, the window and its messages.', 'اسم التطبيق Garage Pro في كل مكان: الصفحة، الرسائل، النافذة.'],
    ]},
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
    try { localStorage.setItem('garagepro-whatsnew-seen', SEEN); } catch { /* private mode */ }
  });
})();
