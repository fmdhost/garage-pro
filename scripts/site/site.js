// Garage Pro download page: reads latest.json (the release CI publishes next to this page), shows the download for this
// computer first, every other download, the install steps and what's new, in English or Arabic.
'use strict';
(() => {
  const AR = {
    by: 'من تطوير <b>Fahad</b>', title: 'عدّل حفظات قصة GTA VI', lead: 'Garage Pro ينقل حفظاتك بين جهاز PS5 وكمبيوترك، ويخليك تغيّر الفلوس والأسلحة والسيارات والملابس وأكثر. مجاني، ويحدّث نفسه.',
    download: 'تنزيل', all: 'كل التنزيلات', sourceNote: 'الكود المصدري لهالإصدار هنا، حسب رخصة GNU GPL:', install: 'طريقة التثبيت', whatsnew: 'وش الجديد',
    phone: 'Garage Pro يشتغل على الكمبيوتر (ماك، ويندوز أو لينكس)، مو على الجوال. افتح هالصفحة من كمبيوترك.',
    mac1: 'افتح ملف zip واسحب <b>GaragePro.app</b> لمجلد <b>Applications</b>. لازم يكون فيه عشان يحدّث نفسه.',
    mac2: 'أول مرة، الماك يقول ما يقدر يتحقق من التطبيق. افتح <b>إعدادات النظام › الخصوصية والأمان</b> واضغط <b>فتح على أي حال</b>.',
    mac3: 'Apple Silicon (M1 إلى M5) ولا Intel؟ من قائمة Apple › حول هذا الماك يطلع لك نوع الشريحة.',
    win1: 'شغّل <b>GaragePro-…-windows-x64-setup.exe</b> اللي نزّلته، واضغط «التالي» لين يخلص التثبيت. ما يطلب صلاحية مسؤول.',
    win2: 'لو طلع لك SmartScreen، اضغط <b>مزيد من المعلومات</b> وبعدها <b>تشغيل على أي حال</b>.',
    win3: 'افتحه من قائمة ابدأ أو سطح المكتب: يفتح في نافذته الخاصة. ويحدّث نفسه: اضغط «أعد التشغيل للتحديث» لما يطلع تحديث. تقدر تشيله من «التطبيقات والميزات».',
    byline: 'من تطوير', modified: 'Garage Pro نسخة معدّلة من Save Garage، مو الإصدار الرسمي.',
    legal: 'برنامج حر تحت رخصة GNU GPL v3 مع الشروط الإضافية في NOTICE، وبدون أي ضمان. GTA VI علامة تجارية لـ Take-Two Interactive؛ Garage Pro أداة من صنع المعجبين، ما صنعتها ولا وافقت عليها ولا تدعمها Rockstar Games أو Take-Two Interactive. خذ نسخة احتياطية من حفظاتك.',
  };
  const W = {
    en: {mac_arm: 'Mac (Apple silicon)', mac_intel: 'Mac (Intel)', win: 'Windows 10 / 11', winZip: 'Windows (zip, no setup)', linux: 'Linux', forYou: 'For your computer', ver: (v, d) => `Version ${v} · ${d}`,
      lang: 'العربية', none: 'No release yet.', mb: 'MB', updates: 'updates itself', manual: 'download new versions here'},
    ar: {mac_arm: 'ماك (Apple Silicon)', mac_intel: 'ماك (Intel)', win: 'ويندوز 10 / 11', winZip: 'ويندوز (zip بدون تثبيت)', linux: 'لينكس', forYou: 'لجهازك', ver: (v, d) => `الإصدار ${v} · ${d}`,
      lang: 'English', none: 'ما فيه إصدار للحين.', mb: 'ميجابايت', updates: 'يحدّث نفسه', manual: 'نزّل التحديثات من هنا'},
  };
  let lang = (localStorage.getItem('gp-site-lang') || (navigator.language || '').slice(0, 2)) === 'ar' ? 'ar' : 'en';
  const EN = {};

  async function arch() {
    const ua = navigator.userAgent;
    if (/iPhone|iPad|iPod|Android/i.test(ua) || (navigator.maxTouchPoints > 1 && /Macintosh/.test(ua) && !/Chrome/.test(ua) && screen.width < 1100)) return 'phone';
    if (/Windows/i.test(ua)) return 'windows-x64';
    if (/Linux/i.test(ua) && !/Android/i.test(ua)) return 'linux-x64';
    if (/Macintosh|Mac OS X/i.test(ua)) {
      try {
        const h = await navigator.userAgentData?.getHighEntropyValues?.(['architecture']);
        if (h && h.architecture) return h.architecture === 'arm' ? 'macos-arm64' : 'macos-x86_64';
      } catch { /* not offered */ }
      try {
        const gl = document.createElement('canvas').getContext('webgl');
        const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
        const r = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : '';
        if (/Intel|AMD|Radeon/i.test(r)) return 'macos-x86_64';
      } catch { /* no WebGL */ }
      return 'macos-arm64';                         // every Mac sold since 2021
    }
    return null;
  }

  function apply() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    for (const el of document.querySelectorAll('[data-t]')) {
      const k = el.dataset.t;
      if (!(k in EN)) EN[k] = el.innerHTML;
      el.innerHTML = lang === 'ar' && AR[k] ? AR[k] : EN[k];
    }
    document.getElementById('lang').textContent = W[lang].lang;
  }

  async function load() {
    const w = W[lang];
    const mine = await arch();
    document.getElementById('phone').hidden = mine !== 'phone';
    let m;
    try { m = await (await fetch('latest.json', {cache: 'no-cache'})).json(); } catch { document.getElementById('ver').textContent = w.none; return; }
    const all = [
      ['macos-arm64', w.mac_arm, (m.files || {})['macos-arm64'], true],
      ['macos-x86_64', w.mac_intel, (m.files || {})['macos-x86_64'], true],
      // Windows: the setup when there is one (installer/GaragePro.nsi), the zip below it for those who'd rather unzip
      ['windows-x64', w.win, (m.downloads || {})['windows-x64-setup'] || (m.downloads || {})['windows-x64'], true],
      ['windows-x64-zip', w.winZip, (m.downloads || {})['windows-x64-setup'] && (m.downloads || {})['windows-x64'], true],
      ['linux-x64', w.linux, (m.downloads || {})['linux-x64'], false],
    ].filter(x => x[2]);
    const date = (m.date || '').slice(0, 10);
    document.getElementById('ver').textContent = w.ver(m.version, date);
    const grid = document.getElementById('grid');
    grid.replaceChildren(...all.map(([key, label, f, self]) => {
      const a = document.createElement('a');
      a.className = 'dl' + (key === mine ? ' mine' : '');
      a.href = f.name;
      a.setAttribute('download', '');
      a.innerHTML = `<b></b><span></span><span class="hash"></span>`;
      a.children[0].textContent = label;
      a.children[1].textContent = `${(f.size / 1e6).toFixed(1)} ${w.mb} · ${self ? w.updates : w.manual}`;
      a.children[2].textContent = 'SHA-256 ' + f.sha256;
      return a;
    }));
    const pick = all.find(x => x[0] === mine);
    const btn = document.getElementById('main-btn');
    if (pick) {
      btn.href = pick[2].name;
      btn.setAttribute('download', '');
      document.getElementById('main-sub').textContent = `${pick[1]} · ${(pick[2].size / 1e6).toFixed(1)} ${w.mb}`;
    } else {
      btn.href = '#downloads';
      btn.removeAttribute('download');
      document.getElementById('main-sub').textContent = '';
    }
    if (m.source) Object.assign(document.getElementById('source'), {href: m.source.name, textContent: m.source.name});
    const notes = document.getElementById('notes');
    notes.replaceChildren(...((lang === 'ar' && m.notesAr && m.notesAr.length ? m.notesAr : m.notes) || []).map(n => Object.assign(document.createElement('li'), {textContent: n})));
  }

  document.addEventListener('DOMContentLoaded', () => {
    apply();
    load();
    document.getElementById('lang').addEventListener('click', () => {
      lang = lang === 'ar' ? 'en' : 'ar';
      try { localStorage.setItem('gp-site-lang', lang); } catch { /* private mode */ }
      apply();
      load();
    });
  });
})();
