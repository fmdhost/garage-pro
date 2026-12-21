// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// PS5 error codes Save Garage's own notes name (ui/app.js: its help, NW_CHECKS, the send and pairing notes), each with
// what it means here and what to do, in English and Arabic. Only codes those notes explain: a code not here is not
// guessed at. window.GP_PS5CODES.find('nw 102264 5') -> {code, check, en: {what, steps}, ar: {what, steps}} or null.
'use strict';
(() => {
  const NET_EN = ['Update Garage Pro (Check for updates, at the bottom of the page or in the side bar).',
    'Turn off any VPN or proxy on this computer, including the “TUN” and “system proxy” modes of proxy apps.',
    'Keep the PS5 and this computer on the same home network, not guest Wi-Fi. A quick test: connect both to your phone’s hotspot. If it works there, the router is the cause.',
    'Turn IPv6 on for the network adapter this computer uses.',
    'On Windows, set the network to Private and let Garage Pro through Windows Firewall (the Fix it button above does it).'];
  const NET_AR = ['حدّث Garage Pro (زر «تحقق من التحديث» تحت الصفحة أو في القائمة الجانبية).',
    'طفّ أي VPN أو بروكسي على الكمبيوتر، حتى وضع «TUN» و«system proxy» في برامج البروكسي.',
    'خل الـPS5 والكمبيوتر على نفس شبكة البيت، مو شبكة الضيوف. تجربة سريعة: وصّل الاثنين بهوتسبوت جوالك. لو اشتغل، المشكلة من الراوتر.',
    'شغّل IPv6 لكرت الشبكة اللي يستخدمه الكمبيوتر.',
    'على ويندوز: خل الشبكة «خاصة» (Private) واسمح لـGarage Pro في جدار الحماية (زر «صلّحها» فوق يسويها).'];
  const NET = {check: 'network',
    en: {what: 'The PS5 couldn’t fetch the save from this computer. It is nearly always the network on this computer or at home.', steps: NET_EN},
    ar: {what: 'الـPS5 ما قدر ياخذ الحفظ من الكمبيوتر. غالبًا السبب شبكة الكمبيوتر أو شبكة البيت.', steps: NET_AR}};
  const PAIR = {check: 'ps5',
    en: {what: 'The PS5 stopped its Data Transfer before Garage Pro showed Paired.',
      steps: ['On the PS5, go back and open Data Transfer again.', 'In Garage Pro, pair again and wait for Paired before touching the PS5.']},
    ar: {what: 'الـPS5 وقّف نقل البيانات قبل ما يطلع «تم الإقران» في Garage Pro.',
      steps: ['في الـPS5 ارجع وافتح نقل البيانات (Data Transfer) من جديد.', 'في Garage Pro سوّ الإقران مرة ثانية، واستنى لين يطلع «تم الإقران» قبل ما تلمس الـPS5.']}};
  const CODES = {
    'NW-102248-7': NET, 'NW-102264-5': NET, 'NW-102265-6': NET,
    'NW-102254-4': {check: 'ps5',
      en: {what: 'The PS5 waited too long on its Data Transfer screen (about 8 minutes) and gave up.',
        steps: ['On the PS5, open Data Transfer again.', 'Send from Garage Pro straight away, without leaving the PS5 waiting.']},
      ar: {what: 'الـPS5 انتظر وقت طويل في شاشة نقل البيانات (تقريبًا ٨ دقايق) ووقف.',
        steps: ['في الـPS5 افتح نقل البيانات مرة ثانية.', 'أرسل من Garage Pro على طول، لا تخلي الـPS5 ينتظر.']}},
    'CE-112025-1': PAIR, 'CE-112069-9': PAIR,
    'CE-120064-3': {check: 'saveonps5',
      en: {what: 'GTA VI’s save is still on the PS5, and Data Transfer won’t replace it.',
        steps: ['Wait until Garage Pro says your original save and its backup are safe on this computer. Never delete the only copy.',
          'On the PS5: Settings › Saved data and game/app settings: delete GTA VI’s save, and turn off its automatic cloud sync.',
          'Send again from Garage Pro.']},
      ar: {what: 'حفظ GTA VI لسا موجود في الـPS5، ونقل البيانات ما يستبدله.',
        steps: ['استنى لين يقول Garage Pro إن حفظك الأصلي ونسخته الاحتياطية بأمان على الكمبيوتر. لا تحذف النسخة الوحيدة أبدًا.',
          'في الـPS5: الإعدادات › البيانات المحفوظة وإعدادات اللعبة/التطبيق: احذف حفظ GTA VI، وطفّ المزامنة التلقائية مع السحابة له.',
          'أرسل مرة ثانية من Garage Pro.']}},
    'CE-107174-0': {check: null,
      en: {what: 'A PS Plus cloud copy of this save didn’t download: its image is bigger than the game makes this kind of save.',
        steps: ['Keep the save on your PS5 itself, not only in the cloud.', 'In the game, save over this slot from a save that works.']},
      ar: {what: 'نسخة PS Plus السحابية من هالحفظ ما نزلت: حجم ملفه أكبر من اللي تسويه اللعبة لهالنوع.',
        steps: ['خل الحفظ على الـPS5 نفسه، مو بس في السحابة.', 'في اللعبة احفظ فوق هالخانة من حفظ شغّال.']}},
    'CE-100028-1': {check: null,
      en: {what: 'The save describes its image in a way that doesn’t add up, so Garage Pro won’t encrypt or send it. The save on your PS5 is unchanged.',
        steps: ['Download the save from the PS5 again.', 'Try again later. If it keeps happening, save again in the game first.']},
      ar: {what: 'الحفظ يوصف ملفه بطريقة ما تركب، فـGarage Pro ما يشفّره ولا يرسله. الحفظ اللي في الـPS5 ما تغيّر.',
        steps: ['نزّل الحفظ من الـPS5 مرة ثانية.', 'جرّب بعدين. لو تكرر، احفظ في اللعبة من جديد أول.']}}};
  // what people type: nw102264-5, NW 102264 5, ce120064, with Arabic-Indic digits
  function norm(s) {
    const t = String(s || '').replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).replace(/[۰-۹]/g, d => '۰۱۲۳۴۵۶۷۸۹'.indexOf(d))
      .toUpperCase().replace(/[^A-Z0-9]/g, '');
    const m = t.match(/^([A-Z]{2})(\d{6})(\d?)$/);
    return m ? [m[1], m[2], m[3]] : null;
  }
  function find(s) {
    const n = norm(s);
    if (!n) return null;
    const hit = Object.keys(CODES).find(k => { const [p, a, b] = k.split('-'); return p === n[0] && a === n[1] && (!n[2] || b === n[2]); });
    return hit ? Object.assign({code: hit}, CODES[hit]) : null;
  }
  window.GP_PS5CODES = {find, codes: Object.keys(CODES), looksLikeCode: s => !!norm(s)};
})();
