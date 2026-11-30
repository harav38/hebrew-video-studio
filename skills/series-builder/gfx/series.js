// שכבת הגרפיקה של סרטון רוחב בסדרה (במה 1920x1080), מונעת נתונים: window.DATA מגיע מ-data.js של הפרק.
// R(t) מצייר את הפריים בזמן t. כל הערכים נגזרים מ-t בלבד (בלי מצב), ולכן אפשר לפצל את הצילום לכמה תהליכים.
// רכיבים: פתיח (שם הסדרה + אלמנט שמשתנה לפי מספר הפרק), סימן הסדרה בפינה, כותרת פרק (עיגול + פס מעוגל),
// כתוביות רצות, כרטיס ציטוט קטן שמילותיו נדלקות, משפט מפתח בשתי שורות, החשכת סיום.
const DT = window.DATA;
const root = document.getElementById('root');
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const eo = x => 1 - Math.pow(1 - clamp(x), 3);
const eio = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const back = x => { x = clamp(x); const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
const seg = (t, a, d) => clamp((t - a) / d);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function el(html, css, parent, name) {
  const d = document.createElement('div'); d.className = 'abs'; d.innerHTML = html || '';
  if (name) d.dataset.m = name;                          // שם למדידה (measure.js)
  Object.assign(d.style, css || {}); (parent || root).appendChild(d); return d;
}
const S = (e, o) => Object.assign(e.style, o);
const TH = Object.assign({ dark: '#0E1A2B', accent: '#F2A33A', text: '#FFFFFF', soft: '#FFE7B3' }, DT.theme || {});
const rgba = (hex, a) => { const n = parseInt(hex.replace('#', ''), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
const dark = TH.dark, or = TH.accent, wh = TH.text;
const IN = Object.assign({ total: 0, title_top: 236, title_size: 156, tag_top: 452, tag_size: 54, shape_top: 660, shape_width: 520 }, DT.intro || {});
const OP = DT.op, X = Math.max(0, OP - 2.6);             // X = כמה הפתיח ארוך מהמינימום (2.6 שניות)
const NOINTRO = DT.plain || OP <= 0;
const MARK = `<circle r="13" fill="${or}"/><circle r="5.5" fill="${TH.soft}"/>`;

const G = {
  build() {
    // ---- פתיח: רקע כהה מעל הפריים הקפוא המטושטש (או תמונת רקע של הסדרה), הילה, שם הסדרה, כותרת משנה, והאלמנט שמשתנה לפי הפרק
    this.veil = el('', { inset: 0, background: IN.bg ? `linear-gradient(${rgba(dark, .25)},${rgba(dark, .40)}), url("${encodeURI('file:///' + String(IN.bg).replace(/\\/g, '/'))}") center/cover` : `linear-gradient(160deg, ${rgba(dark, .82)}, ${rgba(dark, .93)})` }, null, 'veil');
    this.glow = el('', { left: '360px', top: '-190px', width: '1200px', height: '1200px', background: `radial-gradient(circle, ${rgba(or, .38)} 0%, ${rgba(or, .14)} 28%, ${rgba(or, 0)} 62%)` });
    this.lit = el('', { inset: 0 });
    this.title = el(esc(DT.series), { left: 0, right: 0, top: `${IN.title_top}px`, textAlign: 'center', font: `700 ${IN.title_size}px UI`, lineHeight: '1.1', color: wh, whiteSpace: 'nowrap', transformOrigin: '50% 50%', textShadow: '0 8px 30px rgba(0,0,0,.45)' }, this.lit, 'title');
    this.tag = el(esc(DT.tag), { left: 0, right: 0, top: `${IN.tag_top}px`, textAlign: 'center', font: `500 ${IN.tag_size}px UI`, color: TH.soft, whiteSpace: 'nowrap', letterSpacing: '.04em' }, null, 'tag');
    this.shape = el(IN.total > 0 && window.INTRO_SHAPE ? window.INTRO_SHAPE(IN.total, Math.min(DT.number || 0, IN.total), TH) : '',
      { left: `${960 - IN.shape_width / 2}px`, top: `${IN.shape_top}px`, width: `${IN.shape_width}px`, transformOrigin: '50% 40%' }, null, 'shape');
    this.rays = this.shape.querySelector('.rays');
    this.hd = [...this.shape.querySelectorAll('.dr')]; this.hf = [...this.shape.querySelectorAll('.hf')];
    this.hd.forEach(p => { p.style.strokeDasharray = '1'; });
    // לשונית אופציונלית למעלה מימין (intro.tab = [מודגש, רגיל]), רק בפתיח
    const tab = IN.tab || [];
    this.tab = el(tab.length ? `<span style="font-weight:700">${esc(tab[0])}</span>` + (tab[1] ? `<span style="display:inline-block;width:4px;height:46px;background:${dark};margin:0 20px;vertical-align:-9px;border-radius:2px"></span><span style="font-weight:500">${esc(tab[1])}</span>` : '') : '',
      { right: '0px', top: '64px', font: '42px UI', color: dark, background: or, padding: '12px 64px 16px 58px', whiteSpace: 'nowrap', width: 'max-content', lineHeight: '1.15', boxShadow: '0 10px 30px rgba(0,0,0,.35)', display: tab.length ? 'block' : 'none' }, null, 'tab');
    // הסימן: נדלק מעל שם הסדרה, מאיר אותו, ובסוף הפתיח עף לפינה ונשאר כסימן הסדרה
    this.mark = el(`<svg width="120" height="120" viewBox="-60 -60 120 120" style="overflow:visible"><g id="fg">${MARK}</g></svg>`, { left: 0, top: 0, width: '120px', height: '120px', filter: `drop-shadow(0 0 18px ${rgba(or, .9)})` }, null, 'mark');
    this.fg = this.mark.querySelector('#fg');
    this.bug = el(esc(DT.series), { right: '104px', top: '46px', font: '600 30px UI', color: wh, whiteSpace: 'nowrap', textShadow: '0 2px 10px rgba(0,0,0,.85)' }, null, 'bug');
    // ---- כותרת הפרק: עיגול (מילה או סימן) + פס מעוגל שנפתח ממנו
    this.tp = el('', { right: '70px', bottom: DT.low ? '150px' : '214px', width: '900px', height: '112px', transform: 'scale(1.4)', transformOrigin: '100% 100%' }, null, 'episode-title');
    this.pill = el(esc(DT.name), { right: '56px', top: '14px', height: '84px', background: or, borderRadius: '42px', padding: '0 88px 0 50px', font: '700 56px UI', color: dark, lineHeight: '78px', whiteSpace: 'nowrap', width: 'max-content', boxShadow: '0 10px 30px rgba(0,0,0,.35)' }, this.tp);
    const b = String(DT.badge || '');
    const badgeHtml = (DT.badge_icon || !b) ? `<svg width="100" height="100" viewBox="-50 -50 100 100"><g transform="scale(2.1)">${MARK}</g></svg>`
      : (b.length > 2 ? `<div style="font:600 24px UI;color:${or};line-height:1;margin-top:${DT.badge_label ? 22 : 34}px">${esc(DT.badge_label)}</div><div style="font:700 29px UI;color:${wh};line-height:1.25;white-space:nowrap">${esc(b)}</div>`
        : `<div style="font:600 22px UI;color:${or};line-height:1;margin-top:13px">${esc(DT.badge_label)}</div><div style="font:700 60px UI;color:${wh};line-height:.98">${esc(b)}</div>`);
    this.badge = el(badgeHtml, { right: 0, top: 0, width: '112px', height: '112px', borderRadius: '50%', background: dark, border: `6px solid ${or}`, textAlign: 'center', boxShadow: `0 0 0 5px ${rgba(dark, .85)}, 0 10px 30px rgba(0,0,0,.4)` }, this.tp);
    if (this.pill.offsetWidth > 600) this.pill.style.fontSize = Math.max(34, Math.floor(56 * 600 / this.pill.offsetWidth)) + 'px';   // שם ארוך: מקטינים כדי שלא יכסה את הדובר
    // ---- כתוביות רצות
    this.cap = el('', { left: 0, right: 0, bottom: '46px', textAlign: 'center', font: `700 ${DT.cap_size || 120}px Cap`, color: wh, lineHeight: '1', whiteSpace: 'nowrap', textShadow: '0 4px 0 rgba(0,0,0,.55),0 0 26px rgba(0,0,0,.85),0 0 70px rgba(0,0,0,.6)' }, null, 'captions');
    this.capi = document.createElement('span'); this.capi.style.display = 'inline-block'; this.cap.appendChild(this.capi);
    // ---- ציטוטים: כרטיס קטן ומהודק, עד 3 שורות
    this.qs = DT.quotes.map(q => {
      const e = el('', { left: '84px', top: DT.low ? '610px' : '404px', background: rgba(dark, .90), borderRadius: '16px', padding: '18px 30px 22px 30px', width: 'max-content', boxShadow: '0 14px 40px rgba(0,0,0,.4)', borderRight: `6px solid ${or}`, transformOrigin: '0 50%' }, null, 'quote');
      e.innerHTML = `<div style="display:flex;align-items:center;gap:12px;margin-bottom:6px"><span style="font:700 64px UI;color:${or};line-height:.5;height:26px">״</span><span style="font:600 25px UI;color:${or};letter-spacing:.14em;white-space:nowrap">${esc(q.src)}</span></div>` +
        q.lines.map(l => `<div style="font:500 41px UI;color:${wh};line-height:1.36;white-space:nowrap">${l.map(w => `<span class="qw">${esc(w.t)}</span>`).join(' ')}</div>`).join('');
      return { q, e, w: [...e.querySelectorAll('.qw')], t: q.lines.flat().map(w => w.s) };
    });
    // ---- משפטי מפתח: שורה קטנה כהה + שורה גדולה בצבע המבטא
    this.ks = DT.keys.map(k => {
      const e = el('', { left: '70px', top: DT.low ? '612px' : '380px', width: '760px' }, null, 'key');
      const k1 = el(esc(k.l1), { left: 0, top: 0, font: '500 48px UI', color: wh, whiteSpace: 'nowrap', background: rgba(dark, .90), padding: '6px 26px 9px', borderRadius: '26px' }, e);
      const k2 = el(esc(k.l2), { left: 0, top: '86px', font: '700 96px UI', color: dark, background: or, whiteSpace: 'nowrap', padding: '0 40px 8px', lineHeight: '1.2', borderRadius: '62px' }, e);
      if (k2.offsetWidth > 1180) k2.style.fontSize = Math.floor(96 * 1180 / k2.offsetWidth) + 'px';
      return { k, k1, k2 };
    });
    if (NOINTRO) [this.veil, this.glow, this.lit, this.tag, this.shape, this.tab].forEach(e => { e.style.display = 'none'; });
    if (DT.plain) {   // סרטון מחוץ לסדרה: בלי סימן הסדרה ובלי העיגול
      [this.mark, this.bug, this.badge].forEach(e => { e.style.display = 'none'; });
      this.pill.style.right = '0px'; this.pill.style.padding = '0 56px 0 56px';
    }
    // ---- סיום: החשכה עדינה
    this.end = el('', { inset: 0, background: '#000', opacity: 0 });
  },
  render(t) {
    const FX = 960, FY = IN.title_top - 44, BX = 1836, BY = 62;
    // הסימן
    const ign = NOINTRO ? 1 : back(seg(t, .38, .38));
    const fly = NOINTRO ? 1 : eio(seg(t, 2.3 + X, .62));
    const x = FX + (BX - FX) * fly, y = FY + (BY - FY) * fly - Math.sin(fly * Math.PI) * 60;
    const sc = (2.3 - 1.62 * fly) * (NOINTRO || seg(t, .38, .05) > 0 ? ign : 0);
    const k = 1 + .07 * Math.sin(t * 9.1) + .045 * Math.sin(t * 15.7 + 1);
    S(this.mark, { transform: `translate(${x - 60}px,${y - 60}px) scale(${sc})`, transformOrigin: '60px 60px' });
    this.fg.setAttribute('transform', `scale(${NOINTRO ? 1 : k})`);
    if (!NOINTRO) {
      const hx = 1 - eo(seg(t, 2.1 + X, .3));
      const ci = eio(seg(t, 1.1, .5)), cl = ((1 - ci) * 100).toFixed(2);
      S(this.tab, { opacity: hx, clipPath: `polygon(${cl}% 0,100% 0,100% 100%,${cl}% 100%,calc(${cl}% + 30px) 50%)` });
      const light = eo(seg(t, .48, 1.0)), dk = eio(seg(t, 2.2 + X, .42));
      S(this.lit, { clipPath: `circle(${1250 * light * (1 - dk)}px at ${FX}px ${FY + 60}px)` });
      S(this.glow, { opacity: Math.min(eo(seg(t, .4, .6)), 1 - eio(seg(t, 2.25 + X, .4))) * (0.85 + .15 * Math.sin(t * 7)), transform: `scale(${.6 + .4 * light})` });
      S(this.title, { transform: `scale(${.94 + .06 * eo(seg(t, .55, 1.0))})` });
      S(this.tag, { opacity: Math.min(eo(seg(t, 1.15, .5)), 1 - eo(seg(t, 2.15 + X, .25))), transform: `translateY(${(1 - eo(seg(t, 1.15, .6))) * 16}px)` });
      // האלמנט שמשתנה לפי הפרק: הקווים נמשכים, החלקים הדולקים קופצים לפי הסדר, והוא נשאר עד סוף הפתיח
      const hout = 1 - eo(seg(t, 2.1 + X, .25)), hold = eio(seg(t, 2.0, X + .1)), hin = eo(seg(t, 1.2, .55));
      S(this.shape, { opacity: Math.min(hin, hout), transform: `translateY(${(1 - hin) * 20}px) scale(${.94 + .06 * hin + .03 * hold})` });
      if (this.rays) this.rays.style.opacity = eo(seg(t, 1.6, .7)) * (.85 + .15 * Math.sin(t * 5));
      this.hd.forEach((p, i) => { p.style.strokeDashoffset = 1 - eio(seg(t, 1.2 + i * .04, .5)); });
      this.hf.forEach((g, i) => {
        const a = back(seg(t, 1.75 + i * .12, .3)), kk = 1 + .08 * Math.sin(t * 10 + i * 2);
        g.setAttribute('transform', `translate(${g.dataset.x},${g.dataset.y}) scale(${a * (2 - kk)},${a * kk})`);
      });
      S(this.veil, { opacity: 1 - eio(seg(t, OP + .02, .42)) });
    }
    const bg = eo(seg(t, OP + .5, .5));
    S(this.bug, { opacity: bg, transform: `translateX(${(1 - bg) * 24}px)` });
    // כותרת הפרק
    const T0 = OP + .5, T1 = DT.title_end;
    const bin = back(seg(t, T0, .42)), bout = 1 - eio(seg(t, T1 + .15, .3));
    S(this.badge, { opacity: seg(t, T0, .08) * (bout > 0 ? 1 : 0), transform: `scale(${bin * bout}) rotate(${(1 - eo(seg(t, T0, .5))) * -40}deg)` });
    const pl = Math.min(eio(seg(t, T0 + .18, .5)), 1 - eio(seg(t, T1 - .15, .35)));
    S(this.pill, { clipPath: `inset(0 0 0 ${(1 - pl) * 100}% round 42px)`, opacity: pl > 0 ? 1 : 0 });
    // כתוביות רצות: מוסתרות בזמן ציטוט
    const inQ = this.qs.some(o => t >= o.q.s - .1 && t < o.q.se);
    const g = DT.groups.find(g => t >= g.s - .02 && t < g.e);
    if (g && !inQ) {
      if (this.capi._g !== g) {
        this.capi.style.transform = ''; this.capi.innerHTML = g.w.map(w => `<span style="display:inline-block;margin:0 .13em">${esc(w.t)}</span>`).join('');
        this.capi._g = g; this.capi._s = [...this.capi.children];
        const wd = this.capi.offsetWidth; this.capi._k = wd > 1760 ? 1760 / wd : 1;
      }
      this.capi.style.transform = `scale(${this.capi._k})`;
      this.capi._s.forEach((sp, i) => {
        const w = g.w[i], a = seg(t, w.s - .03, .16), nx = g.w[i + 1], cur = t >= w.s - .03 && (!nx || t < nx.s - .03);
        sp.style.opacity = a > 0 ? 1 : 0; sp.style.transform = `scale(${1.3 - .3 * back(a)})`; sp.style.color = cur ? or : wh;
      });
      S(this.cap, { opacity: 1 - seg(t, g.e - .08, .08) });
    } else S(this.cap, { opacity: 0 });
    // ציטוטים: כל המילים מעומעמות ונדלקות כשהן נאמרות
    this.qs.forEach(o => {
      const qi = eo(seg(t, o.q.s, .45)), qo = 1 - eio(seg(t, o.q.e - .35, .35));
      S(o.e, { opacity: Math.min(qi, qo), transform: `translateY(${(1 - qi) * 16}px) scale(${.96 + .04 * qi})` });
      o.w.forEach((sp, i) => { sp.style.opacity = .34 + .66 * eo(seg(t, o.t[i] - .06, .22)); });
    });
    // משפטי מפתח
    this.ks.forEach(o => {
      const kk = o.k, kout = 1 - eio(seg(t, kk.e - .35, .35));
      const a1 = eio(seg(t, kk.s - .05, .3)) * kout, a2 = eio(seg(t, kk.t2 - .1, .4)) * kout;
      S(o.k1, { clipPath: `inset(0 0 0 ${(1 - a1) * 100}% round 26px)` });
      S(o.k2, { clipPath: `inset(0 0 0 ${(1 - a2) * 100}% round 62px)` });
    });
    S(this.end, { opacity: eio(seg(t, DT.dur - DT.fade_out, DT.fade_out)) });
  }
};
window.R = (t) => G.render(t);
// בונים את הרכיבים רק אחרי שכל הפונטים נטענו, אחרת המדידות והצילום יוצאים בפונט מערכת
window.READY = Promise.all([...document.fonts].map(f => f.load().catch(e => { console.error('FONT', f.family, e); })))
  .then(() => document.fonts.ready)
  .then(() => { G.build(); G.render(0); return new Promise(r => setTimeout(r, 250)); })
  .then(() => ({ dur: DT.dur, fps: DT.fps, fonts: [...document.fonts].filter(f => f.status !== 'loaded').map(f => f.family + ' ' + f.weight + ' ' + f.status) }));
