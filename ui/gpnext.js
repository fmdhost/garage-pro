// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Garage Pro's "What's next" and Library panels (Fahad, 26 Dec 2026, after looking at thegtamap.com's progress tracker
// and database: "do the second and the third"). Both open over the main page from the Tools bar and use only what the
// page itself has (app.js window.GPHooks):
//  - What's next: from the open save, the 100% lines still open, nearest first (the points each still gives toward
//    100%), and the trophies not earned yet. A step the program can do has a Do it button that picks it exactly as the
//    Completion and Trophies tabs do; Save edits writes it as always. The rest say how to get it in the game.
//  - Library: the game's cars (the Garage's catalogue: class, whether this save has one) and its people you can play as
//    (Character looks' cast), searchable, with the pictures the page shows (the 3D models' car pictures and faces from
//    savegarage.dev, when this computer can reach it).
(() => {
  const ar = () => (document.documentElement.lang || '').startsWith('ar');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const H = () => window.GPHooks;

  // ------------------------------------------------------------------------------------------------ words
  const W = {
    en: {next: "What's next", lib: 'Library', back: 'Back', noSave: 'Open a save first: What\'s next reads it.', loading: 'Reading the save…',
      failed: 'This save couldn\'t be read for this. Try the Completion tab.', now: 'Now', after: 'After your picks', trophies: 'Trophies',
      doAll: 'Do everything the program can', doAllNote: 'Picks every step below that has a Do it button. Nothing is written until you press Save edits.',
      picked: n => `${n} picked. Press Save edits to write them to the save.`, nonePicked: '', lines: 'Closest to 100%', linesNote: 'The lines still open, the ones worth the most first.',
      trophiesTitle: 'Trophies left', trophiesNote: 'Earned in the game when the save meets them. Those the program can set have Do it.',
      doIt: 'Do it', undo: 'Undo', pickedMark: 'Picked', inGame: 'In the game', exp: 'Experiment: in the Completion tab', points: p => `+${p} pts`,
      allDone: 'Nothing left: this save is at 100% with every trophy the program knows.', toComp: 'Open the Completion tab', toTro: 'Open the Trophies tab',
      held: 'Waits for the story first', allKnownDone: 'Everything the program can see and do is done on this save.',
      unknownTitle: n => `${n} trophies only the game knows about`, unknownNote: 'The save doesn\'t say whether you have these: check the game\'s trophy list. How to get each one:', cars: 'Cars', people: 'Characters', search: 'Search by name', allClasses: 'Every class', owned: 'In this save',
      notOwned: 'Not in this save', onlyOwned: 'Only the ones I have', openGarage: 'Open in the Garage', playAs: 'Play as them', count: (a, b) => `${a} of ${b}`,
      noPics: 'The pictures come from savegarage.dev, as everywhere in the program, and show when this computer can reach it.', body: {lucia: 'On Lucia', jason: 'On Jason', both: 'On Lucia or Jason'},
      libNote: 'The game\'s cars and the people you can play as, with the pictures the program shows elsewhere.', more: 'Show more'},
    ar: {next: 'الخطوة الجاية', lib: 'المكتبة', back: 'رجوع', noSave: 'افتح حفظ أول: «الخطوة الجاية» تقرأ منه.', loading: 'نقرأ الحفظ…',
      failed: 'ما قدرنا نقرأ هذا الجزء من الحفظ. جرّب تبويب الإكمال.', now: 'الحين', after: 'بعد اختياراتك', trophies: 'الكؤوس',
      doAll: 'سوّ كل اللي يقدر عليه البرنامج', doAllNote: 'يختار كل خطوة تحت فيها زر «سوّها لي». ما ينكتب شي في الحفظ لين تضغط «حفظ التعديلات».',
      picked: n => `اخترت ${n}. اضغط «حفظ التعديلات» عشان تنكتب في الحفظ.`, nonePicked: '', lines: 'أقرب شي للـ100%', linesNote: 'البنود اللي باقية، الأكثر قيمة أول.',
      trophiesTitle: 'الكؤوس الباقية', trophiesNote: 'تجيك في اللعبة لما يكتمل شرطها في الحفظ. اللي يقدر البرنامج يسويها فيها «سوّها لي».',
      doIt: 'سوّها لي', undo: 'تراجع', pickedMark: 'تم اختيارها', inGame: 'في اللعبة', exp: 'تجريبي: من تبويب الإكمال', points: p => `+${p} نقطة`,
      allDone: 'ما باقي شي: الحفظ هذا 100% ومعه كل الكؤوس اللي يعرفها البرنامج.', toComp: 'افتح تبويب الإكمال', toTro: 'افتح تبويب الكؤوس',
      held: 'ينتظر القصة أول', allKnownDone: 'كل شي يقدر البرنامج يشوفه ويسويه خالص في الحفظ هذا.',
      unknownTitle: n => `${n} كأس اللعبة بس تعرف إذا خذتها`, unknownNote: 'الحفظ ما يقول إذا عندك هذي أو لا: شيك قائمة الكؤوس في اللعبة. كيف تجيب كل وحدة:', cars: 'السيارات', people: 'الشخصيات', search: 'ابحث بالاسم', allClasses: 'كل الفئات', owned: 'موجودة في الحفظ',
      notOwned: 'مو موجودة في الحفظ', onlyOwned: 'بس اللي عندي', openGarage: 'افتحها في الكراج', playAs: 'العب بشخصيته', count: (a, b) => `${a} من ${b}`,
      noPics: 'الصور تجي من موقع savegarage.dev زي باقي البرنامج، وتطلع لما يكون جهازك متصل فيه.', body: {lucia: 'على لوسيا', jason: 'على جيسون', both: 'على لوسيا أو جيسون'},
      libNote: 'سيارات اللعبة والشخصيات اللي تقدر تلعب فيها، بنفس الصور اللي يعرضها البرنامج في باقي أقسامه.', more: 'اعرض أكثر'},
  };
  const w = () => W[ar() ? 'ar' : 'en'];

  // the 100% lines and trophy requirements in Arabic (the game's own words stay in English, as the app shows them)
  const LINE_AR = {
    story: 'إكمال القصة', optionaltasks: 'المهام الاختيارية', gangs: 'عمليات العصابات', bankjobs: 'عمليات البنوك كاملة', paydayloans: 'مهام قروض الراتب كاملة',
    smashngrabs: 'عمليات الكسر والخطف كاملة', stickups: 'عمليات السطو المسلح كاملة', narcotics: 'بيع المخدرات للمصرّف', jewelry: 'بيع المجوهرات للمصرّف',
    markedbills: 'غسيل الأوراق المعلّمة', vaults: 'الخزنات المفتوحة', vehiclesfenced: 'بيع السيارات للمصرّف', kenton: 'مجموعات كينتون', cardsets: 'مجموعات البطاقات',
    waink: 'أماكن WAiNK الممسوحة', underwater: 'اكتشافات تحت الماء', magazines: 'المجلات والكتب والقصص المصورة', meditation: 'أماكن التأمل', flamingos_or_playlists_1: 'طيور الفلامنغو أو قوائم التشغيل (١)',
    flamingos_or_playlists_2: 'طيور الفلامنغو أو قوائم التشغيل (٢)', styles: 'الأستايلات المكتشفة', races: 'السباقات المختلفة اللي فزت فيها', racechallenges: 'ذهبيات تحديات السباق',
    shootingranges: 'ذهبيات ميادين الرماية', videogames: 'ألعاب الفيديو', pool: 'خصوم البلياردو', minigolf: 'أماكن الميني قولف', hoops: 'سلال كرة السلة', drones: 'سباقات الدرون',
    stunts: 'الحركات الخطرة', challenges: 'التحديات', bret: 'أهداف بريت', vehicles: 'السيارات الأساسية', weapons: 'الأسلحة الأساسية', animals: 'الحيوانات'};
  const TROPHY_AR = {
    vice_got_a_price: 'اجمع كل الكؤوس الثانية في اللعبة.', just_like_paradise: 'خلّص المهمة الأولى Gone Fishing.', paradise_lost: 'خلّص الفصل الأول من القصة.',
    tits_ass_drug_money: 'خلّص الفصل الثاني من القصة.', vice_city_baby: 'خلّص الفصل الثالث من القصة.', top_of_the_world_ma: 'خلّص الفصل الرابع من القصة.',
    you_gotta_know: 'خلّص آخر مهمة في القصة.', trust: 'خلّص مهمة Breakfast Run.', break_the_bank: 'خلّص سرقة الكارتل (The Cartel Heist).', family_matters: 'خلّص مهمة Child\'s Play.',
    dwnfall: 'خلّص مهمة Headliners.', hi_jacked: 'خلّص مهمة VCIA Takedown.', snow_storm: 'خلّص مهمة Operation Savage Glory.', a_long_road: 'وصّل 100% في الإكمال.',
    cunning_stunts: 'سوّ 250 حركة خطرة مختلفة في ليونيدا.', master_of_none: 'العب جولة وحدة من كل نوع نشاط في الخريطة.', the_shootist: 'خذ ذهبية في كل تحديات ميادين الرماية.',
    top_fun: 'افز بسباق درون في كل أماكن Top Fun.', earn_cash_not_kudos: 'افز في 20 سباق مختلف.', baited_my_tackle: 'اغلب كال في تحدي الصيد.', stick_fiddler: 'خلّص أي لعبة أركيد.',
    road_to_rehabilitation: 'خلّص آخر مهمة لآندي.', this_was_no_boat_accident: 'خلّص آخر مهمة لكينتون.', the_lone_rider: 'خلّص آخر مهمة لبيلي.', strangers_and_freaks: 'خلّص ثماني سلاسل مهمات الغرباء.',
    supply_and_demand: 'خلّص آخر مهمة لراندي.', spin_on_this: 'خلّص آخر مهمة لتايرون.', positive_mental_attitude: 'تأمّل في كل أماكن التأمل.', fair_game: 'اصطد حيوان مميز لبريت.',
    dont_touch_my_deck: 'اجمع وكمّل ثلاث مجموعات بطاقات كاملة.', you_wainker: 'استخدم تطبيق WAiNK في 100 مكان مختلف.', one_last_thing: 'خلّص 50 تحدي من تحديات الخريطة.',
    hot_together: 'وصّل 4 نجوم مع شريكك، وبعدها اهربوا من الشرطة سوا.', retail_therapy: 'اسرق ثلاث محلات ورا بعض قبل ما تنزل النجوم.', whip_it_good: 'اركب أو امسح 100 سيارة مختلفة.',
    gunslinger: 'اقتل خمسة ورا بعض في تركيز قتالي (Combat Focus) واحد.', catch_me_if_you_can: 'اسرق طيارة ركاب وهي طالعة من المطار.', challenging_tank: 'اسرق دبابة Rhino واستخدمها في قتال.',
    sneakthief: 'اسرق محل مجوهرات بدون إنذار ولا شهود.', maximum_withdrawal: 'افتح خمس خزنات بنوك واهرب كل مرة.', a_classic_blitz_play: 'اهجم على شاحنة أموال واهرب من المطاردة.',
    the_goodtime_state: 'اكشف كل مناطق الخريطة.', pest_control: 'اهجم على عملية غير قانونية لكل عصابة.', in_the_beginning: 'اطلب كوكتيل يطل على Ocean Beach.',
    capital_offense: 'دخّل سيارة من زجاج معرض سيارات.', lets_go_bowling: 'اسرق صالة بولينغ Kolt & Associates واهرب.', personal_best: 'وصّل القوة لأعلى شي لجيسون ولوسيا.',
    actions_speak_louder: 'وصّل 500 فعل يغيّر ملفك الإجرامي.', bad_luck_i_guess: 'انجح في شي من المحاولة الثانية.', the_truth_is_out_there: 'لاقِ حدث غريب في ليونيدا.',
    ten_pin: 'اقتل هدف بضربة يدوية وأنت تسوق.', dime_on_the_dollar: 'اغسل 250,000$ من الأوراق المعلّمة عن طريق معارفك.', treat_yo_self: 'اصرف 100,000$ في محلات اللعبة.',
    little_boxes: 'اشترِ كل الكراجات في الخريطة.', on_the_spot: 'سجّل عشر سيارات عن طريق Scooter Bros.'};
  // how to get a trophy the program can't set, by the app's own reason kinds
  const HOW = {
    en: {story: 'Play the story missions.', oneoff: 'Do it in the game.', money: 'Spend the money in the game.', hundred: 'Finish the lines above, then the rest in the game.',
      platinum: 'Comes with every other trophy.', waink: 'Scan WAiNK spots in the game.', gangs: 'Clear gang operations in the game.', mirror: 'Do things that change your Criminal Profile.',
      gym: 'Train Jason at a gym for his last strength level.', cards: 'Collect the cards in the game.'},
    ar: {story: 'العب مهمات القصة.', oneoff: 'سوّها في اللعبة.', money: 'اصرف الفلوس في اللعبة.', hundred: 'خلّص البنود اللي فوق، والباقي في اللعبة.',
      platinum: 'تجي مع باقي الكؤوس كلها.', waink: 'امسح أماكن WAiNK في اللعبة.', gangs: 'نظّف عمليات العصابات في اللعبة.', mirror: 'سوّ أشياء تغيّر ملفك الإجرامي.',
      gym: 'درّب جيسون في النادي لآخر مستوى قوة.', cards: 'اجمع البطاقات في اللعبة.'},
  };
  const CLASS_AR = {Watercraft: 'قوارب', Bikes: 'دبابات', Trailers: 'مقطورات', Sedans: 'سيدان', 'Muscle Cars': 'مسل', SUVs: 'جيوب', Aircraft: 'طيارات', Coupes: 'كوبيه',
    Pickups: 'بيك أب', Vans: 'فانات', Sports: 'رياضية', Trucks: 'شاحنات', Trains: 'قطارات', Utility: 'خدمات', Supercars: 'سوبر كار', Military: 'عسكرية',
    'Off-Road Vehicles': 'أوف رود', Emergency: 'طوارئ', 'Other land vehicles': 'مركبات برية ثانية', 'Transport Vehicles': 'نقل', Industrial: 'صناعية', Unclassified: 'بدون فئة'};
  const GRADE = {platinum: ['🏆', 'Platinum', 'بلاتيني'], gold: ['🥇', 'Gold', 'ذهبي'], silver: ['🥈', 'Silver', 'فضي'], bronze: ['🥉', 'Bronze', 'برونزي']};

  // ------------------------------------------------------------------------------------------------ the sheet
  let dlg = null, mode = '';
  function sheet(title) {
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'gpx';
      dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
      dlg.addEventListener('close', () => { mode = ''; });
      document.body.append(dlg);
    }
    dlg.setAttribute('dir', ar() ? 'rtl' : 'ltr');
    dlg.innerHTML = `<div class="gpx-in"><header class="gpx-head"><button class="gpx-back" type="button" data-gpx="close">${ar() ? '→' : '←'} ${esc(w().back)}</button>
      <h2>${esc(title)}</h2></header><div class="gpx-body" data-gpx-body></div></div>`;
    if (!dlg.open) dlg.showModal();
    return dlg.querySelector('[data-gpx-body]');
  }
  const body = () => dlg?.querySelector('[data-gpx-body]');

  // ------------------------------------------------------------------------------------------------ What's next
  async function openNext() {
    mode = 'next';
    const b = sheet(w().next), h = H(), file = h?.slot();
    if (!h || !file) { b.innerHTML = `<p class="gpx-note">${esc(w().noSave)}</p>`; return; }
    b.innerHTML = `<p class="gpx-note">${esc(w().loading)}</p>`;
    const d = await h.load(file);
    if (mode !== 'next') return;
    if (!d || d.comp?.failed || d.trophies?.failed) { b.innerHTML = `<p class="gpx-note">${esc(w().failed)}</p>`; return; }
    renderNext(file, d);
  }
  function renderNext(file, d) {
    const h = H(), L = w(), b = body();
    if (!b) return;
    const lines = (d.comp.checklist?.lines || []).filter(l => !l.done && (l.percent ?? 0) < 100)
      .map(l => ({...l, gain: Math.round(((l.weight || 0) * (100 - (l.percent ?? 0))) / 10) / 10, st: h.line(file, l.key)}))
      .sort((a, b2) => (b2.st.pickable && !b2.st.exp) - (a.st.pickable && !a.st.exp) || b2.gain - a.gain);
    // the program knows the state of the trophies it can set; the others are earned and seen in the game only
    const unknown = (d.trophies.trophies || []).filter(t => t.state == null && !t.settable);
    const tro = (d.trophies.trophies || []).filter(t => t.state !== 'done' && !(t.state == null && !t.settable)).map(t => ({...t, st: h.trophy(file, t.id)}))
      .sort((a, b2) => b2.st.pickable - a.st.pickable || ['platinum', 'gold', 'silver', 'bronze'].indexOf(a.grade) - ['platinum', 'gold', 'silver', 'bronze'].indexOf(b2.grade));
    const totalT = (d.trophies.trophies || []).length - unknown.length, doneT = totalT - tro.length;
    const overall = d.comp.checklist?.overall?.computed ?? d.comp.checklist?.overall?.stored ?? null;
    const pickedLines = lines.filter(l => l.st.picked), pickedT = tro.filter(t => t.st.picked);
    const after = overall == null ? null : Math.min(100, overall + pickedLines.reduce((s, l) => s + l.gain, 0));
    const doable = lines.filter(l => l.st.pickable && !l.st.exp && !l.st.picked).length + tro.filter(t => t.st.pickable && !t.st.picked).length;
    const nPicked = pickedLines.length + pickedT.length;
    const bar = (pct, add = 0) => `<span class="gpx-bar" aria-hidden="true"><span style="width:${Math.max(0, Math.min(100, pct))}%"></span>${add > 0 ? `<span class="add" style="inset-inline-start:${pct}%;width:${Math.min(add, 100 - pct)}%"></span>` : ''}</span>`;
    const act = (kind, key, st, exp) => {
      if (st.picked) return `<span class="gpx-picked">✓ ${esc(L.pickedMark)}</span><button class="btn small" type="button" data-gpx="${kind}-off" data-k="${esc(key)}">${esc(L.undo)}</button>`;
      if (exp) return `<button class="btn small ghost" type="button" data-gpx="tab" data-k="completion">${esc(L.exp)}</button>`;
      if (st.pickable) return `<button class="btn small pick" type="button" data-gpx="${kind}" data-k="${esc(key)}">${esc(L.doIt)}</button>`;
      return `<span class="gpx-ingame">${esc(st.held ? L.held : L.inGame)}</span>`;
    };
    if (!lines.length && !tro.length && !unknown.length) { b.innerHTML = `<p class="gpx-done">🎉 ${esc(L.allDone)}</p>`; return; }
    b.innerHTML = `
      <section class="gpx-sum">
        <div class="gpx-stat"><small>${esc(L.now)}</small><b class="num">${overall == null ? '–' : overall.toFixed(1) + '%'}</b>${after != null && after > overall ? `<small class="gpx-after">${esc(L.after)}: <b class="num">${after.toFixed(1)}%</b></small>` : ''}${overall == null ? '' : bar(overall, after - overall)}</div>
        <div class="gpx-stat"><small>${esc(L.trophies)}</small><b class="num">${esc(L.count(doneT, totalT))}</b>${pickedT.length ? `<small class="gpx-after">+${pickedT.length}</small>` : ''}${bar(totalT ? doneT / totalT * 100 : 0, totalT ? pickedT.length / totalT * 100 : 0)}</div>
      </section>
      ${doable ? `<div class="gpx-all"><button class="btn primary" type="button" data-gpx="all">${esc(L.doAll)} (${doable})</button><small>${esc(L.doAllNote)}</small></div>` : ''}
      ${nPicked ? `<p class="gpx-saved" role="status">${esc(L.picked(nPicked))}</p>` : ''}
      ${lines.length ? `<section><h3>${esc(L.lines)}</h3><p class="gpx-note">${esc(L.linesNote)}</p><ul class="gpx-list">${lines.map(l => `
        <li class="${l.st.picked ? 'is-picked' : ''}"><div class="gpx-main"><span class="gpx-name">${esc(ar() ? LINE_AR[l.key] || l.label : l.label)}</span>
          <small class="gpx-meta"><span class="num">${l.of ? `${l.shown ?? l.value} / ${l.of}` : `${Math.round(l.percent ?? 0)}%`}</span> · <b>${esc(L.points(l.gain))}</b>${ar() ? ` · <bdi dir="ltr" class="gpx-en">${esc(l.label)}</bdi>` : ''}</small>
          ${bar(l.percent ?? 0, l.st.picked ? 100 - (l.percent ?? 0) : 0)}</div>
          <div class="gpx-act">${act('line', l.key, l.st, l.st.exp)}</div></li>`).join('')}</ul></section>` : ''}
      ${tro.length ? `<section><h3>${esc(L.trophiesTitle)}</h3><p class="gpx-note">${esc(L.trophiesNote)}</p><ul class="gpx-list">${tro.map(t => {
        const g = GRADE[t.grade] || ['', t.grade, t.grade], det = t.detail && t.detail.of ? `<span class="num">${t.detail.value} / ${t.detail.of}</span> · ` : '';
        const how = t.st.pickable || t.st.picked ? '' : (HOW[ar() ? 'ar' : 'en'][t.reason] || '');
        return `<li class="${t.st.picked ? 'is-picked' : ''}"><div class="gpx-main"><span class="gpx-name"><span aria-hidden="true">${g[0]}</span> <bdi dir="ltr">${esc(t.name)}</bdi> <small class="gpx-grade">${esc(ar() ? g[2] : g[1])}</small></span>
          <small class="gpx-meta">${det}${esc(ar() ? TROPHY_AR[t.id] || t.req : t.req)}${how ? ` <span class="gpx-how">${esc(how)}</span>` : ''}</small></div>
          <div class="gpx-act">${act('trophy', t.id, t.st, false)}</div></li>`; }).join('')}</ul></section>` : ''}
      ${!lines.length && !tro.length ? `<p class="gpx-done">🎉 ${esc(L.allKnownDone)}</p>` : ''}
      ${unknown.length ? `<details class="gpx-more"><summary>${esc(L.unknownTitle(unknown.length))}</summary><p class="gpx-note">${esc(L.unknownNote)}</p><ul class="gpx-list">${unknown.map(t => {
        const g = GRADE[t.grade] || ['', t.grade, t.grade];
        return `<li><div class="gpx-main"><span class="gpx-name"><span aria-hidden="true">${g[0]}</span> <bdi dir="ltr">${esc(t.name)}</bdi> <small class="gpx-grade">${esc(ar() ? g[2] : g[1])}</small></span>
          <small class="gpx-meta">${esc(ar() ? TROPHY_AR[t.id] || t.req : t.req)} <span class="gpx-how">${esc(HOW[ar() ? 'ar' : 'en'][t.reason] || '')}</span></small></div></li>`; }).join('')}</ul></details>` : ''}
      <p class="gpx-links"><button class="btn small ghost" type="button" data-gpx="tab" data-k="completion">${esc(L.toComp)}</button> <button class="btn small ghost" type="button" data-gpx="tab" data-k="trophies">${esc(L.toTro)}</button></p>`;
  }
  async function nextAction(a, k) {
    const h = H(), file = h?.slot();
    if (!h || !file) return;
    const d = await h.load(file);
    if (a === 'line' || a === 'line-off') await h.pickLine(file, k, a === 'line');
    else if (a === 'trophy' || a === 'trophy-off') await h.pickTrophy(file, k, a === 'trophy');
    else if (a === 'all') {
      for (const l of d.comp.checklist?.lines || []) {
        if (l.done || (l.percent ?? 0) >= 100) continue;
        const st = h.line(file, l.key);
        if (st.pickable && !st.exp && !st.picked) await h.pickLine(file, l.key, true);
      }
      for (const t of d.trophies.trophies || []) {
        const st = h.trophy(file, t.id);
        if (t.state !== 'done' && st.pickable && !st.picked) await h.pickTrophy(file, t.id, true);
      }
    }
    if (mode === 'next') renderNext(file, await h.load(file));
  }

  // ------------------------------------------------------------------------------------------------ Library
  const LIB = {tab: 'cars', q: '', cls: '', owned: false, shown: 60, cars: null, people: null};
  async function openLibrary() {
    mode = 'lib';
    const b = sheet(w().lib), h = H();
    b.innerHTML = `<p class="gpx-note">${esc(w().loading)}</p>`;
    const file = h?.slot();
    const [cars, people] = await Promise.all([
      file ? fetch('/api/garage?file=' + encodeURIComponent(file)).then(r => r.ok ? r.json() : null).catch(() => null) : Promise.resolve(null),
      fetch('/api/charlooks/presets').then(r => r.ok ? r.json() : null).catch(() => null)]);
    if (mode !== 'lib') return;
    LIB.cars = (cars?.catalogue || []).filter(c => c.label).map(c => ({model: c.model, name: c.label, cls: c.class || 'Unclassified', owned: !!c.owned}))
      .sort((a, b2) => a.name.localeCompare(b2.name));
    const byModel = new Map();
    for (const who of ['lucia', 'jason']) for (const p of people?.[who] || []) {
      if (p.kind !== 'cast' || !p.name) continue;
      const k = p.model || p.id, cur = byModel.get(k);
      if (cur) { if (!cur.on.includes(who)) cur.on.push(who); } else byModel.set(k, {model: p.model, name: p.name, on: [who]});
    }
    LIB.people = [...byModel.values()].sort((a, b2) => a.name.localeCompare(b2.name));
    LIB.noSave = !file;
    LIB.pics = false;                       // the cards show at once; their pictures join when the 3D models' list is in
    renderLibrary();
    if (h?.pictures) h.pictures().then(ok => { LIB.pics = !!ok; if (mode === 'lib') renderLibrary(document.activeElement?.matches?.('[data-gpx-q]')); }).catch(() => {});
  }
  function renderLibrary(keepFocus) {
    const b = body(), h = H(), L = w();
    if (!b) return;
    const q = LIB.q.trim().toLowerCase();
    const cars = LIB.tab === 'cars', all = cars ? LIB.cars : LIB.people;
    const list = all.filter(x => (!q || x.name.toLowerCase().includes(q)) && (!cars || ((!LIB.cls || x.cls === LIB.cls) && (!LIB.owned || x.owned))));
    const classes = [...new Set(LIB.cars.map(c => c.cls))].sort();
    const initial = n => esc((n || '?').trim().charAt(0).toUpperCase());
    const card = x => {
      const src = cars ? h?.carPic(x.model) : h?.face(x.model);
      const pic = src ? `<img src="${esc(src)}" alt="" loading="lazy" decoding="async" data-gpx-img>` : '';
      return cars ? `<li class="gpx-card car"><div class="gpx-pic">${pic}<span class="gpx-ph" aria-hidden="true">🚗</span></div>
          <div class="gpx-card-t"><bdi dir="ltr" class="gpx-name">${esc(x.name)}</bdi><small>${esc(ar() ? CLASS_AR[x.cls] || x.cls : x.cls)}</small>
          ${LIB.noSave ? '' : `<small class="gpx-own ${x.owned ? 'yes' : ''}">${esc(x.owned ? L.owned : L.notOwned)}</small>`}</div>
          ${LIB.noSave ? '' : `<button class="btn small" type="button" data-gpx="tab" data-k="garage">${esc(L.openGarage)}</button>`}</li>`
        : `<li class="gpx-card person"><div class="gpx-pic gpx-round">${pic}<span class="gpx-ph" aria-hidden="true">${initial(x.name)}</span></div>
          <div class="gpx-card-t"><bdi dir="ltr" class="gpx-name">${esc(x.name)}</bdi><small>${esc(L.body[x.on.length > 1 ? 'both' : x.on[0]])}</small></div>
          ${LIB.noSave ? '' : `<button class="btn small" type="button" data-gpx="tab" data-k="wardrobe">${esc(L.playAs)}</button>`}</li>`;
    };
    b.innerHTML = `<p class="gpx-note">${esc(L.libNote)}${LIB.pics ? '' : ' ' + esc(L.noPics)}</p>
      <div class="gpx-tabs" role="tablist"><button type="button" role="tab" aria-selected="${cars}" data-gpx="libtab" data-k="cars">${esc(L.cars)} <span class="num">${LIB.cars.length}</span></button>
        <button type="button" role="tab" aria-selected="${!cars}" data-gpx="libtab" data-k="people">${esc(L.people)} <span class="num">${LIB.people.length}</span></button></div>
      <div class="gpx-filters"><input type="search" class="gpx-q" data-gpx-q placeholder="${esc(L.search)}" value="${esc(LIB.q)}" aria-label="${esc(L.search)}">
        ${cars ? `<select data-gpx-cls aria-label="${esc(L.allClasses)}"><option value="">${esc(L.allClasses)}</option>${classes.map(c => `<option value="${esc(c)}"${c === LIB.cls ? ' selected' : ''}>${esc(ar() ? CLASS_AR[c] || c : c)}</option>`).join('')}</select>
          ${LIB.noSave ? '' : `<label class="gpx-chk"><input type="checkbox" data-gpx-own${LIB.owned ? ' checked' : ''}> ${esc(L.onlyOwned)}</label>`}` : ''}
        <small class="gpx-count num">${esc(L.count(list.length, all.length))}</small></div>
      <ul class="gpx-grid ${cars ? 'gpx-cars' : 'gpx-people'}">${list.slice(0, LIB.shown).map(card).join('')}</ul>
      ${list.length > LIB.shown ? `<p class="gpx-links"><button class="btn small" type="button" data-gpx="more">${esc(L.more)} (${list.length - LIB.shown})</button></p>` : ''}`;
    if (keepFocus) { const i = b.querySelector('[data-gpx-q]'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
  }

  // ------------------------------------------------------------------------------------------------ wiring
  document.addEventListener('click', e => {
    const t = e.target.closest?.('a[href="#gp-next"], a[href="#gp-library"]');
    if (t) { e.preventDefault(); (t.getAttribute('href') === '#gp-next' ? openNext : openLibrary)(); return; }
    const b = e.target.closest?.('.gpx [data-gpx]');
    if (!b) return;
    const a = b.dataset.gpx, k = b.dataset.k;
    if (a === 'close') { dlg.close(); return; }
    if (a === 'tab') { dlg.close(); H()?.tab(k); window.scrollTo({top: 0, behavior: 'smooth'}); return; }
    if (a === 'libtab') { LIB.tab = k; LIB.shown = 60; renderLibrary(); return; }
    if (a === 'more') { LIB.shown += 120; renderLibrary(); return; }
    b.disabled = true;
    nextAction(a, k).catch(() => { b.disabled = false; });
  });
  document.addEventListener('error', e => { if (e.target?.matches?.('img[data-gpx-img]')) e.target.remove(); }, true);   // no picture: the placeholder shows
  document.addEventListener('input', e => {
    if (!e.target.closest?.('.gpx')) return;
    if (e.target.matches('[data-gpx-q]')) { LIB.q = e.target.value; LIB.shown = 60; renderLibrary(true); }
    else if (e.target.matches('[data-gpx-cls]')) { LIB.cls = e.target.value; LIB.shown = 60; renderLibrary(); }
    else if (e.target.matches('[data-gpx-own]')) { LIB.owned = e.target.checked; LIB.shown = 60; renderLibrary(); }
  });
  window.GPNext = Object.freeze({openNext, openLibrary, LINE_AR, TROPHY_AR});
})();
