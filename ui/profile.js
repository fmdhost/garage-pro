// Garage Pro - modified version of Save Garage by NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The save card page (profile.html): GET /api/gp/profile for one open save, drawn on a canvas to download or share.
// Read only. The picture holds the save's numbers and its title, nothing personal (no account, no console, no IDs).
'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const t = (k, v) => window.GP.t(k, v);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(k == null ? '' : String(k)));
    return n;
  };
  const status = (text, bad) => { $('status').textContent = text; $('status').classList.toggle('bad', !!bad); };
  const AR = () => window.GP.lang() === 'ar';
  const num = n => Number(n || 0).toLocaleString(AR() ? 'ar-SA-u-nu-latn' : 'en-US');
  const money = n => '$' + num(n);

  async function loadSaves() {
    let st;
    try { st = await window.GP.getJSON('/api/state'); } catch { status(t('offline'), true); return; }
    const saves = (st.slots || []).filter(s => s && s.file && !s.decrypt);
    $('save').replaceChildren(...saves.map(s => el('option', {value: s.file}, (s.title && s.title !== s.file ? `${s.title} (${s.file})` : s.file))));
    $('go').disabled = !saves.length;
    status(saves.length ? t('saveOne', {n: saves.length}) : t('needOne'));
    if (saves.length === 1) make();
  }

  const img = src => new Promise(ok => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });

  async function draw(p) {
    const c = $('card'), x = c.getContext('2d'), W = c.width, H = c.height, ar = AR();
    const [bg, lu, ja, mark] = await Promise.all([img('art/extra-vice-city-sign-1600.webp'), img('art/lucia-portrait-1200.webp'),
      img('art/jason-portrait-1200.webp'), img('art/garagepro-wordmark.svg')]);
    x.fillStyle = '#0b0818'; x.fillRect(0, 0, W, H);
    if (bg) { const s = Math.max(W / bg.width, H / bg.height); x.globalAlpha = .55; x.drawImage(bg, (W - bg.width * s) / 2, (H - bg.height * s) / 2, bg.width * s, bg.height * s); x.globalAlpha = 1; }
    const g = x.createLinearGradient(ar ? W : 0, 0, ar ? 0 : W, 0);
    g.addColorStop(0, 'rgba(11,8,24,.96)'); g.addColorStop(.55, 'rgba(11,8,24,.82)'); g.addColorStop(1, 'rgba(11,8,24,.35)');
    x.fillStyle = g; x.fillRect(0, 0, W, H);
    // the two of them, on the far side
    const card = (im, cx, cy, w, h) => {
      if (!im) return;
      x.save(); x.beginPath(); x.roundRect(cx, cy, w, h, 24); x.clip();
      const s = Math.max(w / im.width, h / im.height); x.drawImage(im, cx + (w - im.width * s) / 2, cy, im.width * s, im.height * s);
      x.restore(); x.strokeStyle = 'rgba(255,255,255,.25)'; x.lineWidth = 3; x.beginPath(); x.roundRect(cx, cy, w, h, 24); x.stroke();
    };
    const side = ar ? 40 : W - 380;
    card(lu, side, 70, 190, 270); card(ja, side + 170, 150, 170, 240);
    // words
    const start = ar ? W - 60 : 60, dir = ar ? 'rtl' : 'ltr';
    x.direction = dir; x.textAlign = 'start';
    const font = (w, s) => `${w} ${s}px "IBM Plex Sans Arabic", "Segoe UI", system-ui, sans-serif`;
    x.fillStyle = '#ff9fc7'; x.font = font(700, 26); x.fillText(t('prKick'), start, 92);
    x.fillStyle = '#ffffff'; x.font = font(800, 52);
    // a save's own name; the file's name (sdimg_..., a slot) says nothing to a friend
    const named = p.title && p.title !== p.file && !/^(sdimg_|slot\d|data\d)/i.test(p.title);
    const title = String(named ? p.title : t('prUnnamed')).slice(0, 34); x.fillText(title, start, 156);
    // the big figure
    x.fillStyle = '#ff2d8a'; x.font = font(800, 132);
    const pct = p.percent == null ? '—' : `${p.percent % 1 ? p.percent.toFixed(1) : p.percent}%`;
    x.save(); x.direction = 'ltr'; x.textAlign = ar ? 'right' : 'left'; x.fillText(pct, start, 300); x.restore();
    x.fillStyle = '#e8def9'; x.font = font(600, 26); x.fillText(t('prComplete'), start, 340);
    // the numbers
    const stats = [];
    if (p.money) stats.push([t('prBank'), money(p.money.bank)], [t('prCash'), money(p.money.cash)]);
    if (p.cars) stats.push([t('prCars'), num(p.cars.owned)]);
    if (p.guns) stats.push([t('prGuns'), num(Object.values(p.guns).reduce((a, b) => a + b, 0))]);
    if (p.lines) stats.push([t('prLines'), `${num(p.lines.done)} / ${num(p.lines.of)}`]);
    const colW = 270, top = 410;
    stats.slice(0, 6).forEach(([k, v], i) => {
      const col = i % 3, row = Math.floor(i / 3), sx = ar ? start - col * colW : start + col * colW, sy = top + row * 92;
      x.fillStyle = 'rgba(255,255,255,.62)'; x.font = font(600, 21); x.fillText(k, sx, sy);
      x.fillStyle = '#ffffff'; x.font = font(800, 34);
      x.save(); x.direction = 'ltr'; x.textAlign = ar ? 'right' : 'left'; x.fillText(v, sx, sy + 40); x.restore();
    });
    // the mark
    if (mark) { const h = 34, w = mark.width * (h / mark.height); x.drawImage(mark, ar ? 40 : W - 40 - w, H - 60, w, h); }
    x.fillStyle = 'rgba(255,255,255,.55)'; x.font = font(600, 18); x.textAlign = 'start';
    x.fillText(t('prMadeWith'), start, H - 34);
  }

  let last = null;
  async function make(ev) {
    ev?.preventDefault();
    status(t('checking'));
    $('go').disabled = true;
    try {
      last = await window.GP.getJSON('/api/gp/profile?file=' + encodeURIComponent($('save').value));
      $('out').hidden = false;
      try { await document.fonts.ready; } catch { /* drawn with what is there */ }
      await draw(last);
      $('share').hidden = !(navigator.canShare && navigator.share);
      status(last.title || last.file);
    } catch (e) {
      status(t(e.code === 'no_slot' ? 'noSlot' : 'failed'), true);
    } finally {
      $('go').disabled = false;
    }
  }

  const fileName = () => `garagepro-card-${String(last && last.file || 'save').replace(/[^\w.-]+/g, '_')}.png`;
  const blob = () => new Promise(ok => $('card').toBlob(ok, 'image/png'));

  document.addEventListener('DOMContentLoaded', () => {
    $('pick').addEventListener('submit', make);
    $('dl').addEventListener('click', async () => {
      const b = await blob(); if (!b) return;
      const a = Object.assign(document.createElement('a'), {download: fileName(), href: URL.createObjectURL(b)});
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    });
    $('share').addEventListener('click', async () => {
      const b = await blob(); if (!b) return;
      const f = new File([b], fileName(), {type: 'image/png'});
      try { if (navigator.canShare({files: [f]})) await navigator.share({files: [f], title: 'Garage Pro'}); } catch { /* closed */ }
    });
    loadSaves();
  });
})();
