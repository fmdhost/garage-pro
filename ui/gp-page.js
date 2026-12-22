// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Shared by Garage Pro's own pages (compare, health, what's new): their words in English and Arabic, the language the
// main page uses (its own setting, 'save-garage-language'), right-to-left for Arabic, and a small JSON fetch.
// Elements with data-gp="key" get their text from WORDS; scripts call GP.t('key', {name: value}).
'use strict';
(() => {
  const WORDS = {
    en: {
      back: '← Back to Garage Pro', switchLang: 'العربية',
      cmpTitle: 'Compare saves', cmpLead: 'Pick two saves of the download open in Garage Pro to see what differs: money, then every value in the save. Nothing is changed.',
      saveA: 'Save A', saveB: 'Save B', swap: 'Swap A and B', compare: 'Compare', money: 'Money', sections: 'Sections',
      values: 'Values that differ', filter: 'Filter', filterHint: 'A name or a key in the path',
      account: 'Account', difference: 'Difference', section: 'Section', status: 'Status', bytesA: 'Bytes A', bytesB: 'Bytes B',
      where: 'Where', what: 'What', changed: 'changed', onlyA: 'only in A', onlyB: 'only in B', length: 'length',
      noMoney: 'No money differs.', moneyUnread: 'Money rows could not be read in one of the saves.',
      allSame: 'Every section is the same.', noValues: 'No values differ.', noMatch: 'Nothing matches the filter.',
      nSections: '{n} sections, {d} differ.', nValues: '{n} values differ', firstN: '; the first {n} are listed.',
      nMatch: ' {n} match the filter.', comparing: 'Comparing…', sameSaves: 'These two saves are the same.',
      ab: 'A: {a}. B: {b}.', pickTwo: 'Pick two different saves.', saves: '{n} saves open. Pick two and press Compare.',
      needTwo: 'Open a download with at least two decrypted saves in Garage Pro, then reload this page.',
      noSlot: 'That save is not open or not decrypted yet. Open the download in Garage Pro first.',
      unreadable: 'One of these saves could not be read as a story save.', offline: 'Garage Pro is not answering. Is it running?',
      failed: 'That didn\'t work. Try again.',
      hTitle: 'Save health check', hLead: 'Checks a save against the shape the game writes, before you edit it or send it back. Nothing is changed.',
      pickSave: 'Save', check: 'Check', checking: 'Checking…', saveOne: '{n} saves open. Pick one and press Check.',
      needOne: 'Open a download in Garage Pro first, then reload this page.',
      v_ok: 'This save looks healthy.', v_info: 'This save looks healthy (see the notes).', v_warn: 'Worth a look before you send it back.',
      v_fail: 'This save has a problem: don\'t send it back as it is.',
      c_structure: 'Save structure', c_sections: 'Sections', c_padding: 'End of the file', c_size: 'Size',
      c_inventory: 'Inventories', c_money: 'Money',
      sTitle: 'Search a save', sLead: 'Find every place a number, a word or a key appears in one save: money, counts, names. Nothing is changed.',
      sFind: 'Find', sHint: '15000, Lucia, Inventories or 0x7a47cb05', sGo: 'Search', searching: 'Searching…',
      sReady: '{n} saves open. Pick one and type what to find.', sFound: '{n} places found', sNone: 'Nothing in this save matches.',
      sShort: 'Type at least two letters, a number or a key.', sMatch: 'Found in', sValue: 'Value', sKey: 'name', sVal: 'value',
      report: 'Download report', tools: 'Tools',
      starters: 'Ready-made saves', st_open: 'Open it in Garage Pro', st_opened: 'Opened. Go to Garage Pro: edit it if you like, then under Where you\'ll play it choose PS5 or Xbox and send it to a slot.',
      st_go: 'Go to Garage Pro', st_eotr: '100%: the whole story done', st_eotr_d: 'All 101 story missions done, chapter 5, the last mission End of the Road. Use it to skip the story.',
      st_warn: 'It replaces the save in the slot you send it to: your own progress, clothes, cars and money there. Back up your saves first. It comes from an Xbox save: on a PS5 it is experimental.',
      st_credit: 'Shared by its author on {site} ({title}), included with permission.', st_bank: 'Its bank holds $999,000,000 (edited by its author).',
      st_xbox: 'For an Xbox: in Garage Pro\'s Xbox steps, at Operations, under Open a save from this computer, choose Use the 100% save, then the slot, then Send to Xbox.',
      st_busy: 'Saves are open in Garage Pro now (your Xbox download, for example). For an Xbox, use the button in the Xbox steps (below). Otherwise choose Start over in Garage Pro first.',
      e_starter_missing: 'This save isn\'t in this copy of Garage Pro.', e_starter_damaged: 'This save\'s file is damaged. Update Garage Pro.',
      pTitle: 'Packs and kits', pLead: 'Many edits in one click, made only of edits Garage Pro already makes. Every pack is checked on a copy of the save first; what the save can\'t take is left out and said.',
      packs: 'Ready-made packs', kits: 'My kits', preview: 'Preview', apply: 'Apply', applying: 'Applying…', del: 'Delete',
      adds: '{n} new changes', nothingNew: 'Nothing new for this save: it has all of this already.', left: 'Left out',
      applied: 'Applied. Open Garage Pro to see the changes, then Send back or export as usual.', exp: 'Experimental',
      expWarn: 'Not tested on a PS5. Keep a backup of this save.', kitName: 'Kit name', kitSave: 'Save a kit from this save',
      kitLead: 'A kit keeps what this save has now (guns, ammo, supplies, money, cars) so you can apply it to other saves.',
      kitNone: 'No kits yet.', kitSaved: 'Kit saved.', galTitle: 'Community kits', galLead: 'Kits others made, checked before they are listed. Add one to your kits, then preview it on your save.', galAdd: 'Add to my kits', galAdded: 'Added to your kits.', galNone: 'No community kits right now.', kitShare: 'Share', kitCopied: 'Code copied: send it to a friend.', kitCodeShown: 'Copy this code and send it:', kitCodeAdd: 'Add a kit from a code', kitCodeLead: 'Someone shared a kit with you? Paste its code. It is checked first, and like every kit it shows a preview before anything is applied.', kitCode: 'Code', kitCodeAddBtn: 'Add', kitAdded: 'Kit added.', e_bad_code: 'That isn’t a Garage Pro kit code, or it was cut short. Copy the whole code and try again.', kitFrom: 'from {s}',
      part_guns: 'Guns', part_ammo: 'Ammo', part_consumables: 'Supplies', part_money: 'Money', part_garage: 'Cars',
      pk_arsenal: 'Full arsenal', pkd_arsenal: 'Every gun this save can take for Lucia and Jason, the standout weapons that are ready, the ammo types they don\'t carry yet, and every ammo row full.',
      pk_supplies: 'Supplies', pkd_supplies: 'Every consumable at the most, and every ammo row full.',
      pk_chaos: 'Chaos mode', pkd_chaos: 'A random mix to play with: guns, full ammo, a few cars and money. Each preview rolls a new one; undo the edits to put the save back.', pk_wallet: 'Full wallet', pkd_wallet: 'Every account and wallet at the most this save allows.',
      pk_editions: 'Edition cars', pkd_editions: 'The edition cars this save can take, in the first free garage spots.',
      pk_experimental: 'Experimental arsenal and cars', pkd_experimental: 'Experimental and standout guns, and the edition cars added only with Experimental on.',
      e_not_combinable: 'This doesn\'t go together with the edits this save has already.', e_autosave_too_big: 'This would make the Autosave too big. Try a manual save.',
      e_garage_garage_layout: 'This save\'s garages can\'t be read, so no cars can be added.', e_no_kit: 'That kit is gone.', e_no_name: 'Give the kit a name.',
      e_too_many: 'You have 50 kits: delete one first.', e_busy: 'Garage Pro is busy with another job. Try again in a moment.', e_selection_changed: 'The open saves changed: reload this page.',
      hiTitle: 'History of changes', hiLead: 'Every time edits went into a save, and every send back, with what changed. Kept on this computer.', hiClear: 'Clear the history', hiClearAsk: 'Clear the whole history of changes? Your saves are not touched.', hiNone: 'Nothing yet: edits you save and sends back show here.', hiEdit: 'Edited', hiSent: 'Sent back', hiSentD: 'Sent back to the console with its edits.', hiMore: 'and {n} more changes', hiBank: 'Bank', hiCash: 'Cash', hiStash: 'Stash',
      prTitle: 'Save card', prLead: 'Your save in one picture: completion, money, guns and cars. Download it or share it. Nothing is changed.', prMake: 'Make the card', prDownload: 'Download the picture', prShare: 'Share', prKick: 'MY GTA VI SAVE', prComplete: '100% completion', prBank: 'Bank', prCash: 'Cash', prCars: 'Cars', prGuns: 'Guns', prLines: '100% lines done', prMadeWith: 'Made with Garage Pro', prUnnamed: 'Vice City, my way',
      kCodeTitle: 'A code on your PS5?', kCodeLead: 'Type the code the PS5 showed (like NW-102264-5): what it means, and what to do.',
      kCodeUnknown: 'Garage Pro doesn’t know this code yet. Run the check above and fix what it finds; if the code stays, tell us on GitHub.', kCodeSteps: 'What to do', kCodeCheck: 'In the check above:',
      kTitle: 'PS5 connection check', kLead: 'Checks everything a PS5 download or send back needs, in one go, and says what to fix. Nothing is changed.',
      kRun: 'Check again', kRunning: 'Checking… (up to half a minute)', kAllOk: 'All good: you can download from and send back to your PS5.',
      kSomeWarn: 'It should work. The notes below can help if it doesn\'t.', kSomeFail: 'Fix the red items below, then press Check again.',
      kFix: 'Fix it', kFixing: 'Windows asks for permission…', kFixed: 'Done. Press Check again.',
      k_ps5_ok: 'PS5 found: {name} ({host})', k_ps5_fail: 'No PS5 found',
      k_ps5_fail_d: 'Turn the PS5 on (not rest mode) and connect it to the same Wi-Fi as this computer. On the PS5: Settings › Network › Connection Status shows its network.',
      k_ps5_known_d: '{name} at {host} doesn\'t answer. Turn it on (not rest mode), check it is on the same Wi-Fi as this computer, then Check again.',
      k_network_ok: 'Same network ({pc} and {ps5})', k_network_fail: 'The PS5 and this computer are on two different networks',
      k_network_fail_d: 'The PS5 is at {ps5}, this computer at {pc}. The download may work, but sending back fails (NW-102264-5). Connect both to the same Wi-Fi (same name, same router, not an extender or a second network), or plug both into the same router.',
      k_vpn_ok: 'No VPN or proxy in the way', k_vpn_warn: 'A VPN or proxy is on',
      k_vpn_warn_d: 'Turn it off while you use the PS5 ({names}). VPNs and proxy apps (their TUN and system proxy modes) carry the PS5\'s connection away from this computer.',
      k_firewall_ok: 'Windows Firewall lets Garage Pro through', k_firewall_fail: 'Windows Firewall blocks the PS5',
      k_firewall_fail_d: 'Press Fix it: Windows asks for permission, then Garage Pro adds its rules for your home network.',
      k_firewall_public_d: 'Your network is set to Public. Press Fix it, or in Windows Settings › Network › your Wi-Fi, choose Private network.',
      k_firewall_warn: 'Another firewall is on', k_firewall_warn_d: '{names} may block the PS5. If sending back fails, allow Garage Pro in it.',
      k_ipv6_ok: 'IPv6 is on', k_ipv6_warn: 'IPv6 is off on this network adapter',
      k_ipv6_warn_d: 'Sending back tries IPv6 first and switches to IPv4 by itself, so this usually works. If sending back stops at “PS5 connected”, turn IPv6 on for this Wi-Fi or network adapter.',
      k_saveonps5_info: 'Before sending back', k_saveonps5_info_d: 'Delete GTA VI\'s save on the PS5 first (Settings › Saved data and game/app settings), and turn off its automatic cloud sync, or the PS5 refuses it (CE-120064-3).',
      k_skip: 'Not needed here', kOpen: 'PS5 check',
      nTitle: 'What\'s new in Garage Pro', nBy: 'Garage Pro by <b>Fahad</b>, a modified version of Save Garage by NotHGM.',
    },
    ar: {
      back: 'الرجوع إلى Garage Pro →', switchLang: 'English',
      cmpTitle: 'مقارنة حفظين', cmpLead: 'اختر حفظين من التنزيل المفتوح في Garage Pro عشان تشوف وش يختلف: الفلوس، وبعدها كل قيمة في الحفظ. ما يتغيّر شي.',
      saveA: 'الحفظ A', saveB: 'الحفظ B', swap: 'بدّل A و B', compare: 'قارن', money: 'الفلوس', sections: 'الأقسام',
      values: 'القيم اللي تختلف', filter: 'فلتر', filterHint: 'اسم أو مفتاح في المسار',
      account: 'الحساب', difference: 'الفرق', section: 'القسم', status: 'الحالة', bytesA: 'حجم A', bytesB: 'حجم B',
      where: 'المكان', what: 'النوع', changed: 'تغيّر', onlyA: 'في A بس', onlyB: 'في B بس', length: 'الطول',
      noMoney: 'ما فيه فلوس تختلف.', moneyUnread: 'ما قدرنا نقرأ الفلوس في أحد الحفظين.',
      allSame: 'كل الأقسام نفسها.', noValues: 'ما فيه قيم تختلف.', noMatch: 'ما فيه شي يطابق الفلتر.',
      nSections: '{n} قسم، {d} منها تختلف.', nValues: '{n} قيمة تختلف', firstN: '؛ معروض أول {n}.',
      nMatch: ' {n} تطابق الفلتر.', comparing: 'جاري المقارنة…', sameSaves: 'الحفظين نفس الشي.',
      ab: 'A: {a}. B: {b}.', pickTwo: 'اختر حفظين مختلفين.', saves: '{n} حفظ مفتوح. اختر اثنين واضغط قارن.',
      needTwo: 'افتح تنزيل فيه حفظين مفكوك تشفيرهم على الأقل في Garage Pro، وبعدها حدّث الصفحة.',
      noSlot: 'هالحفظ مو مفتوح أو ما انفك تشفيره للحين. افتح التنزيل في Garage Pro أول.',
      unreadable: 'ما قدرنا نقرأ أحد الحفظين كحفظ قصة.', offline: 'Garage Pro ما يرد. هل هو شغّال؟',
      failed: 'ما زبطت. حاول مرة ثانية.',
      hTitle: 'فحص سلامة الحفظ', hLead: 'يفحص الحفظ على الشكل اللي تكتبه اللعبة، قبل ما تعدّله أو ترجّعه. ما يتغيّر شي.',
      pickSave: 'الحفظ', check: 'افحص', checking: 'جاري الفحص…', saveOne: '{n} حفظ مفتوح. اختر واحد واضغط افحص.',
      needOne: 'افتح تنزيل في Garage Pro أول، وبعدها حدّث الصفحة.',
      v_ok: 'الحفظ سليم.', v_info: 'الحفظ سليم (شوف الملاحظات).', v_warn: 'يستاهل تشيّك عليه قبل ما ترجّعه.',
      v_fail: 'في الحفظ مشكلة: لا ترجّعه بحالته هذي.',
      c_structure: 'بنية الحفظ', c_sections: 'الأقسام', c_padding: 'نهاية الملف', c_size: 'الحجم',
      c_inventory: 'المخزون', c_money: 'الفلوس',
      sTitle: 'البحث في الحفظ', sLead: 'لاقِ كل مكان يظهر فيه رقم أو كلمة أو مفتاح داخل الحفظ: الفلوس، الكميات، الأسماء. ما يتغيّر شي.',
      sFind: 'ابحث عن', sHint: '15000 أو Lucia أو Inventories أو 0x7a47cb05', sGo: 'ابحث', searching: 'جاري البحث…',
      sReady: '{n} حفظ مفتوح. اختر واحد واكتب اللي تبي تلقاه.', sFound: 'لقينا {n} مكان', sNone: 'ما فيه شي يطابق في هالحفظ.',
      sShort: 'اكتب حرفين على الأقل، أو رقم، أو مفتاح.', sMatch: 'لقيناه في', sValue: 'القيمة', sKey: 'الاسم', sVal: 'القيمة',
      report: 'نزّل التقرير', tools: 'الأدوات',
      starters: 'حفظات جاهزة', st_open: 'افتحه في Garage Pro', st_opened: 'انفتح. روح لـ Garage Pro: عدّله لو تبي، وبعدها من «وين بتلعبه» اختر PS5 أو إكس بوكس وأرسله لخانة.',
      st_go: 'روح لـ Garage Pro', st_eotr: '100%: القصة كاملة خالصة', st_eotr_d: 'كل المهام الـ101 خالصة، الفصل الخامس، وآخر مهمة «نهاية الطريق». استخدمه عشان تتخطى القصة.',
      st_warn: 'يبدّل الحفظ اللي في الخانة اللي ترسله لها: تقدّمك ولبسك وسياراتك وفلوسك فيها. خذ نسخة احتياطية أول. أصله حفظ إكس بوكس: على PS5 يعتبر تجريبي.',
      st_credit: 'نشره صاحبه على {site} ({title})، ومضاف بإذنه.', st_bank: 'البنك فيه 999,000,000$ (معدّل من صاحبه).',
      st_xbox: 'للإكس بوكس: في خطوات الإكس بوكس في Garage Pro، عند «العمليات»، تحت «فتح حفظ من هذا الكمبيوتر»، اختر «استخدم حفظ الـ100%»، وبعدها الخانة، وبعدها «أرسل للإكس بوكس».',
      st_busy: 'فيه حفظات مفتوحة الحين في Garage Pro (مثل حفظات الإكس بوكس اللي نزّلتها). للإكس بوكس استخدم الزر اللي في خطوات الإكس بوكس (تحت). غير كذا اختر «ابدأ من جديد» في Garage Pro أول.',
      e_starter_missing: 'هالحفظ مو موجود في نسختك من Garage Pro.', e_starter_damaged: 'ملف الحفظ خربان. حدّث Garage Pro.',
      pTitle: 'الباكات والأطقم', pLead: 'تعديلات كثيرة بضغطة وحدة، كلها من تعديلات Garage Pro نفسها. كل باك يتجرّب على نسخة من الحفظ أول، واللي ما يقبله الحفظ ينشال ونقولك.',
      packs: 'باكات جاهزة', kits: 'أطقمي', preview: 'معاينة', apply: 'طبّق', applying: 'جاري التطبيق…', del: 'احذف',
      adds: '{n} تغيير جديد', nothingNew: 'ما فيه جديد لهالحفظ: كل هذا موجود فيه.', left: 'ما انضاف',
      applied: 'تم. افتح Garage Pro عشان تشوف التغييرات، وبعدها أرجع الحفظ أو صدّره مثل العادة.', exp: 'تجريبي',
      expWarn: 'ما تجرّب على PS5. خذ نسخة احتياطية من الحفظ.', kitName: 'اسم الطقم', kitSave: 'احفظ طقم من هالحفظ',
      kitLead: 'الطقم يحفظ اللي في هالحفظ الحين (الأسلحة، الذخيرة، الإمدادات، الفلوس، السيارات) عشان تطبّقه على حفظات ثانية.',
      kitNone: 'ما فيه أطقم للحين.', kitSaved: 'انحفظ الطقم.', galTitle: 'أطقم المجتمع', galLead: 'أطقم سوّاها غيرك، تنفحص قبل ما تنعرض. أضف واحد لأطقمك، وبعدها عاينه على حفظك.', galAdd: 'أضف لأطقمي', galAdded: 'انضاف لأطقمك.', galNone: 'ما فيه أطقم مجتمع الحين.', kitShare: 'شارك', kitCopied: 'انسخ الكود: أرسله لربعك.', kitCodeShown: 'انسخ هالكود وأرسله:', kitCodeAdd: 'أضف طقم من كود', kitCodeLead: 'أحد شاركك طقم؟ الصق الكود هنا. ينفحص أول، ومثل أي طقم يعرض لك معاينة قبل ما يتطبّق أي شي.', kitCode: 'الكود', kitCodeAddBtn: 'أضف', kitAdded: 'انضاف الطقم.', e_bad_code: 'هذا مو كود طقم من Garage Pro، أو انقص منه شي. انسخ الكود كامل وجرّب مرة ثانية.', kitFrom: 'من {s}',
      part_guns: 'الأسلحة', part_ammo: 'الذخيرة', part_consumables: 'الإمدادات', part_money: 'الفلوس', part_garage: 'السيارات',
      pk_arsenal: 'ترسانة كاملة', pkd_arsenal: 'كل سلاح يقبله الحفظ للوسيا وجيسون، والأسلحة المميزة الجاهزة، وأنواع الذخيرة اللي ما عندهم، وكل الذخيرة ممتلئة.',
      pk_supplies: 'إمدادات', pkd_supplies: 'كل المستهلكات لأقصى حد، وكل الذخيرة ممتلئة.',
      pk_chaos: 'وضع الفوضى', pkd_chaos: 'تشكيلة عشوائية تلعب فيها: أسلحة وذخيرة كاملة وكم سيارة وفلوس. كل معاينة تطلّع لك وحدة جديدة؛ وتراجع عن التعديلات يرجّع الحفظ مثل ما كان.', pk_wallet: 'محفظة ممتلئة', pkd_wallet: 'كل حساب ومحفظة لأقصى حد يسمح فيه الحفظ.',
      pk_editions: 'سيارات الإصدارات', pkd_editions: 'سيارات الإصدارات اللي يقبلها الحفظ، في أول أماكن فاضية بالقراج.',
      pk_experimental: 'أسلحة وسيارات تجريبية', pkd_experimental: 'الأسلحة التجريبية والمميزة، وسيارات الإصدارات اللي ما تنضاف إلا مع التجريبي.',
      e_not_combinable: 'هذا ما يمشي مع التعديلات اللي في الحفظ.', e_autosave_too_big: 'هذا بيكبّر الحفظ التلقائي زيادة. جرّب حفظ يدوي.',
      e_garage_garage_layout: 'ما قدرنا نقرأ قراجات هالحفظ، فما نقدر نضيف سيارات.', e_no_kit: 'الطقم انحذف.', e_no_name: 'سمّ الطقم.',
      e_too_many: 'عندك 50 طقم: احذف واحد أول.', e_busy: 'Garage Pro مشغول بشغلة ثانية. حاول بعد شوي.', e_selection_changed: 'الحفظات المفتوحة تغيّرت: حدّث الصفحة.',
      hiTitle: 'سجل التعديلات', hiLead: 'كل مرة انحفظت فيها تعديلات في حفظ، وكل إرسال للجهاز، مع وش تغيّر. ينحفظ على هالكمبيوتر.', hiClear: 'امسح السجل', hiClearAsk: 'تمسح سجل التعديلات كله؟ حفظاتك ما تتأثر.', hiNone: 'ما فيه شي للحين: التعديلات اللي تحفظها والإرسال للجهاز تطلع هنا.', hiEdit: 'تعديل', hiSent: 'إرسال', hiSentD: 'انرسل للجهاز مع تعديلاته.', hiMore: 'و{n} تغييرات ثانية', hiBank: 'البنك', hiCash: 'الكاش', hiStash: 'المخبأ',
      prTitle: 'بطاقة الحفظ', prLead: 'حفظك في صورة وحدة: الإنجاز والفلوس والأسلحة والسيارات. نزّلها أو شاركها. ما يتغيّر شي.', prMake: 'سوّ البطاقة', prDownload: 'نزّل الصورة', prShare: 'شارك', prKick: 'حفظي في GTA VI', prComplete: 'نسبة الإنجاز', prBank: 'البنك', prCash: 'الكاش', prCars: 'السيارات', prGuns: 'الأسلحة', prLines: 'بنود الـ100% المكتملة', prMadeWith: 'سُوّيت بـ Garage Pro', prUnnamed: 'فايس سيتي على طريقتي',
      kCodeTitle: 'طلع لك كود في الـPS5؟', kCodeLead: 'اكتب الكود اللي طلع في الـPS5 (مثل NW-102264-5): وش معناه ووش تسوي.',
      kCodeUnknown: 'Garage Pro ما يعرف هالكود للحين. شغّل الفحص اللي فوق وصلّح اللي يطلّعه؛ ولو بقي الكود، بلّغنا في GitHub.', kCodeSteps: 'وش تسوي', kCodeCheck: 'في الفحص اللي فوق:',
      kTitle: 'فحص الاتصال بالـPS5', kLead: 'يفحص كل شي يحتاجه التنزيل والإرسال للـPS5 مرة وحدة، ويقولك وش تصلّح. ما يغيّر شي.',
      kRun: 'افحص مرة ثانية', kRunning: 'يفحص… (لين نص دقيقة)', kAllOk: 'كل شي تمام: تقدر تنزّل من الـPS5 وترسل له.',
      kSomeWarn: 'المفروض يشتغل. الملاحظات تحت تساعدك لو ما اشتغل.', kSomeFail: 'صلّح اللي باللون الأحمر تحت، واضغط افحص مرة ثانية.',
      kFix: 'صلّحها', kFixing: 'الويندوز يطلب الإذن…', kFixed: 'تم. اضغط افحص مرة ثانية.',
      k_ps5_ok: 'لقينا الـPS5: {name} ({host})', k_ps5_fail: 'ما لقينا PS5',
      k_ps5_fail_d: 'شغّل الـPS5 (مو وضع الراحة) ووصّله على نفس الواي فاي حق الكمبيوتر. في الـPS5: الإعدادات › الشبكة › حالة الاتصال تبيّن شبكته.',
      k_ps5_known_d: '{name} على {host} ما يرد. شغّله (مو وضع الراحة) وتأكد إنه على نفس الواي فاي حق الكمبيوتر، وافحص مرة ثانية.',
      k_network_ok: 'نفس الشبكة ({pc} و{ps5})', k_network_fail: 'الـPS5 والكمبيوتر على شبكتين مختلفتين',
      k_network_fail_d: 'الـPS5 على {ps5} والكمبيوتر على {pc}. التنزيل ممكن يشتغل، بس الإرسال يفشل (NW-102264-5). وصّل الاثنين على نفس الواي فاي (نفس الاسم ونفس الراوتر، مو مقوّي ولا شبكة ثانية)، أو بكيبل على نفس الراوتر.',
      k_vpn_ok: 'ما فيه VPN ولا بروكسي', k_vpn_warn: 'فيه VPN أو بروكسي شغّال',
      k_vpn_warn_d: 'طفّه وأنت تستخدم الـPS5 ({names}). الـVPN وبرامج البروكسي تاخذ اتصال الـPS5 بعيد عن الكمبيوتر.',
      k_firewall_ok: 'جدار حماية الويندوز يسمح لـGarage Pro', k_firewall_fail: 'جدار حماية الويندوز يمنع الـPS5',
      k_firewall_fail_d: 'اضغط صلّحها: الويندوز يطلب الإذن، وبعدها Garage Pro يضيف قواعده لشبكة بيتك.',
      k_firewall_public_d: 'شبكتك مضبوطة على عامة (Public). اضغط صلّحها، أو من إعدادات الويندوز › الشبكة › الواي فاي حقك اختر شبكة خاصة (Private).',
      k_firewall_warn: 'فيه جدار حماية ثاني شغّال', k_firewall_warn_d: '{names} ممكن يمنع الـPS5. إذا فشل الإرسال، اسمح لـGarage Pro فيه.',
      k_ipv6_ok: 'IPv6 شغّال', k_ipv6_warn: 'IPv6 مطفّي على كرت الشبكة هذا',
      k_ipv6_warn_d: 'الإرسال يجرب IPv6 أول وإذا ما نفع يحوّل لـIPv4 لحاله، فغالبًا يشتغل. إذا وقف الإرسال عند "PS5 متصل"، شغّل IPv6 لهالواي فاي أو كرت الشبكة.',
      k_saveonps5_info: 'قبل ما ترسل', k_saveonps5_info_d: 'احذف حفظ GTA VI من الـPS5 أول (الإعدادات › البيانات المحفوظة وإعدادات اللعبة/التطبيق)، وطفّ المزامنة التلقائية مع السحابة لها، وإلا الـPS5 يرفضه (CE-120064-3).',
      k_skip: 'ما يحتاج هنا', kOpen: 'فحص الـPS5',
      nTitle: 'وش الجديد في Garage Pro', nBy: 'Garage Pro من تطوير <b>Fahad</b>، نسخة معدّلة من Save Garage لـ NotHGM.',
    },
  };
  let lang = 'en';
  try { lang = (localStorage.getItem('save-garage-language') || 'en') === 'ar' ? 'ar' : 'en'; } catch { /* private mode */ }
  try { const q = new URLSearchParams(location.search).get('lang'); if (q === 'ar' || q === 'en') lang = q; } catch { /* old browser */ }

  const t = (key, vars) => String((WORDS[lang] || WORDS.en)[key] ?? WORDS.en[key] ?? key)
    .replace(/\{(\w+)\}/g, (_, k) => (vars && k in vars ? vars[k] : ''));

  async function getJSON(url) {
    const r = await fetch(url, {credentials: 'same-origin', headers: {Accept: 'application/json'}});
    let body = null;
    try { body = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) { const e = new Error((body && body.error) || 'http_' + r.status); e.code = (body && body.error) || ''; throw e; }
    return body;
  }

  function apply() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    for (const el of document.querySelectorAll('[data-gp]')) el.textContent = t(el.dataset.gp);
    for (const el of document.querySelectorAll('[data-gp-html]')) el.innerHTML = t(el.dataset.gpHtml);   // our own strings only
    for (const el of document.querySelectorAll('[data-gp-placeholder]')) el.placeholder = t(el.dataset.gpPlaceholder);
    for (const el of document.querySelectorAll('[data-gp-label]')) el.setAttribute('aria-label', t(el.dataset.gpLabel));
    const sw = document.getElementById('gp-lang');
    if (sw) sw.addEventListener('click', ev => {
      ev.preventDefault();
      const next = lang === 'ar' ? 'en' : 'ar';
      try { localStorage.setItem('save-garage-language', next); } catch { /* private mode */ }
      location.search = '';
      location.reload();
    });
  }

  async function postJSON(url, body) {
    const r = await fetch(url, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', Accept: 'application/json'}, body: JSON.stringify(body)});
    let out = null;
    try { out = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) { const e = new Error((out && out.error) || 'http_' + r.status); e.code = (out && out.error) || ''; throw e; }
    return out;
  }

  window.GP = {t, lang: () => lang, getJSON, postJSON};
  document.addEventListener('DOMContentLoaded', apply);
})();
