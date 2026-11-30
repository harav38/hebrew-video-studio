// שכבת הגרפיקה של רילס אנכי (במה 1080x1920), מונעת נתונים. בלי פתיח: הכותרת עולה על הדובר מהשנייה הראשונה.
// style 'A' = פס מעוגל עם עיגול סימן (זה ששימש בפועל); style 'B' = כרזה (אות ענקית). אף אחד מהשניים לא אושר במפורש כסגנון קבוע.
const DT = window.DATA;
const root = document.getElementById('root');
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const eo = x => 1 - Math.pow(1 - clamp(x), 3);
const eio = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
const back = x => { x = clamp(x); const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); };
const seg = (t, a, d) => clamp((t - a) / d);
function el(html, css, parent, name) {
  const d = document.createElement('div'); d.className = 'abs'; d.textContent = html || '';
  if (name) d.dataset.m = name;
  Object.assign(d.style, css || {}); (parent || root).appendChild(d); return d;
}
const S = (e, o) => Object.assign(e.style, o);
const T = DT.theme || {};
const night = T.reel_dark || '#0B1533', ye = T.reel_accent || '#FFC53D', wh = T.text || '#FFFFFF', soft = T.reel_soft || '#FFF2C4';
const rgba = (hex, a) => { const n = parseInt(hex.replace('#', ''), 16); return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
const ST = DT.style || 'A';
const CAP = DT.cap_size || 150;
const fit = (e, maxw, base) => { if (e.offsetWidth > maxw) e.style.fontSize = Math.floor(base * maxw / e.offsetWidth) + 'px'; };
const title = DT.title && DT.title.length ? DT.title : [DT.name || ''];

const G = {
  build() {
    // כותרת פתיחה
    this.tv = el('', { left: 0, right: 0, top: '860px', height: '700px', background: `linear-gradient(180deg, ${rgba(night, 0)}, ${rgba(night, .55)} 45%, ${rgba(night, 0)})` });
    if (ST === 'A') {
      this.tw = el('', { left: 0, right: 0, top: '1010px', height: '170px', textAlign: 'center' }, null, 'title');
      this.tp = document.createElement('div');
      Object.assign(this.tp.style, { display: 'inline-block', position: 'relative', height: '150px' });
      this.tw.appendChild(this.tp);
      this.pill = document.createElement('div'); this.pill.textContent = title.join(' ');
      Object.assign(this.pill.style, { display: 'inline-block', height: '112px', marginTop: '19px', marginRight: '76px', background: ye, borderRadius: '56px', padding: '0 96px 0 44px', font: '700 68px UI', color: night, lineHeight: '104px', whiteSpace: 'nowrap', boxShadow: '0 12px 34px rgba(0,0,0,.4)' });
      this.tp.appendChild(this.pill);
      fit(this.pill, 955, 68);
      this.badge = el('', { right: 0, top: 0, width: '150px', height: '150px', borderRadius: '50%', background: night, border: `7px solid ${wh}`, boxShadow: '0 12px 34px rgba(0,0,0,.45)', boxSizing: 'border-box' }, this.tp);
      this.badge.innerHTML = `<svg width="136" height="136" viewBox="-68 -68 136 136"><circle r="30" fill="${ye}"/><circle r="13" fill="${soft}"/></svg>`;
    } else {
      this.tl = title.map((l, i) => {
        const e = el('', { left: 0, right: 0, top: `${960 + i * 196}px`, textAlign: 'center', font: '700 214px Cap', color: i === title.length - 1 ? ye : wh, lineHeight: '.95', whiteSpace: 'nowrap', textShadow: '0 6px 0 rgba(0,0,0,.5), 0 0 40px rgba(0,0,0,.7)' }, null, 'title' + i);
        const sp = document.createElement('span'); sp.textContent = l; sp.style.display = 'inline-block'; e.appendChild(sp); fit(sp, 980, 214);
        return sp;
      });
    }
    // כתוביות רצות
    this.cap = el('', { left: 0, right: 0, top: '1352px', textAlign: 'center', font: `700 ${CAP}px Cap`, color: wh, lineHeight: '1', whiteSpace: 'nowrap', textShadow: '0 5px 0 rgba(0,0,0,.55),0 0 30px rgba(0,0,0,.9),0 0 80px rgba(0,0,0,.6)' }, null, 'captions');
    this.capi = document.createElement('span'); this.capi.style.display = 'inline-block'; this.cap.appendChild(this.capi);
    // משפטי מפתח
    this.ks = DT.keys.map(k => {
      if (ST === 'A') {
        const w = el('', { left: 0, right: 0, top: '1010px', textAlign: 'center' }, null, 'key');
        const k1 = document.createElement('div'); k1.textContent = k.l1;
        Object.assign(k1.style, { display: 'inline-block', font: '500 58px UI', color: wh, background: rgba(night, .92), padding: '6px 32px 11px', borderRadius: '30px', whiteSpace: 'nowrap' });
        const br = document.createElement('div'); br.style.height = '14px';
        const k2 = document.createElement('div'); k2.textContent = k.l2;
        Object.assign(k2.style, { display: 'inline-block', font: '700 108px UI', color: night, background: ye, padding: '0 50px 12px', borderRadius: '70px', whiteSpace: 'nowrap', lineHeight: '1.25', boxShadow: '0 12px 34px rgba(0,0,0,.4)' });
        w.appendChild(k1); w.appendChild(br); w.appendChild(k2); fit(k2, 980, 108); fit(k1, 940, 58);
        return { k, k1, k2 };
      }
      const k1 = el(k.l1, { left: 0, right: 0, top: '990px', textAlign: 'center', font: '700 58px UI', color: wh, whiteSpace: 'nowrap', textShadow: '0 3px 16px rgba(0,0,0,.9)' });
      const w2 = el('', { left: 0, right: 0, top: '1070px', textAlign: 'center', font: '700 230px Cap', color: ye, lineHeight: '.95', whiteSpace: 'nowrap', textShadow: '0 6px 0 rgba(0,0,0,.5), 0 0 40px rgba(0,0,0,.7)' }, null, 'key');
      const k2 = document.createElement('span'); k2.textContent = k.l2; k2.style.display = 'inline-block'; w2.appendChild(k2); fit(k2, 980, 230);
      return { k, k1, k2 };
    });
    this.end = el('', { inset: 0, background: '#000', opacity: 0 });
  },
  slam(e, t, at, d = .3) { const a = seg(t, at, d); S(e, { opacity: a > 0 ? 1 : 0, transform: `scale(${1.5 - .5 * back(a)})` }); },
  render(t) {
    const T0 = DT.title_in, T1 = DT.title_end;
    S(this.tv, { opacity: ST === 'B' ? Math.min(eo(seg(t, T0, .3)), 1 - eio(seg(t, T1 - .1, .4))) : 0 });
    if (ST === 'A') {
      const bin = back(seg(t, T0, .4)), bout = 1 - eio(seg(t, T1 + .12, .28));
      S(this.badge, { opacity: seg(t, T0, .06) * (bout > 0 ? 1 : 0), transform: `scale(${bin * bout}) rotate(${(1 - eo(seg(t, T0, .5))) * -40}deg)` });
      const pl = Math.min(eio(seg(t, T0 + .16, .45)), 1 - eio(seg(t, T1 - .15, .32)));
      S(this.pill, { clipPath: `inset(0 0 0 ${(1 - pl) * 100}% round 56px)`, opacity: pl > 0 ? 1 : 0 });
    } else {
      const out = 1 - eio(seg(t, T1 - .1, .3));
      this.tl.forEach((sp, i) => { this.slam(sp, t, T0 + i * .2); if (t > T1 - .1) S(sp, { opacity: out, transform: `translateY(${(1 - out) * 40}px)` }); });
    }
    // כתוביות
    const titleOn = t < T1 + .15;
    const g = DT.groups.find(g => t >= g.s - .02 && t < g.e);
    S(this.cap, { top: titleOn && ST === 'B' ? '1420px' : '1352px' });
    if (g) {
      if (this.capi._g !== g) {
        this.capi.style.transform = ''; this.capi.textContent = '';
        g.w.forEach(w => { const sp = document.createElement('span'); sp.textContent = w.t; sp.style.display = 'inline-block'; sp.style.margin = '0 .13em'; this.capi.appendChild(sp); });
        this.capi._g = g; this.capi._s = [...this.capi.children];
        const wd = this.capi.offsetWidth; this.capi._k = wd > 990 ? 990 / wd : 1;
      }
      this.capi.style.transform = `scale(${this.capi._k})`;
      this.capi._s.forEach((sp, i) => {
        const w = g.w[i], a = seg(t, w.s - .03, .16), nx = g.w[i + 1], cur = t >= w.s - .03 && (!nx || t < nx.s - .03);
        sp.style.opacity = a > 0 ? 1 : 0; sp.style.transform = `scale(${1.3 - .3 * back(a)})`; sp.style.color = cur ? ye : wh;
      });
      S(this.cap, { opacity: 1 - seg(t, g.e - .08, .08) });
    } else S(this.cap, { opacity: 0 });
    // משפטי מפתח
    this.ks.forEach(o => {
      const kk = o.k, kout = 1 - eio(seg(t, kk.e - .3, .3));
      if (ST === 'A') {
        const a1 = eio(seg(t, kk.s - .05, .3)) * kout, a2 = eio(seg(t, kk.t2 - .1, .38)) * kout;
        S(o.k1, { clipPath: `inset(0 0 0 ${(1 - a1) * 100}% round 30px)` });
        S(o.k2, { clipPath: `inset(0 0 0 ${(1 - a2) * 100}% round 70px)` });
      } else {
        const a1 = eo(seg(t, kk.s - .05, .3));
        S(o.k1, { opacity: a1 * kout, transform: `translateY(${(1 - a1) * 16}px)` });
        this.slam(o.k2, t, kk.t2 - .05); if (t > kk.e - .3) S(o.k2, { opacity: kout });
      }
    });
    S(this.end, { opacity: eio(seg(t, DT.dur - DT.fade_out, DT.fade_out)) });
  }
};
window.R = (t) => G.render(t);
window.READY = Promise.all([...document.fonts].map(f => f.load().catch(e => { console.error('FONT', f.family, e); })))
  .then(() => document.fonts.ready)
  .then(() => { G.build(); G.render(0); return new Promise(r => setTimeout(r, 250)); })
  .then(() => ({ dur: DT.dur, fps: DT.fps, fonts: [...document.fonts].filter(f => f.status !== 'loaded').map(f => f.family + ' ' + f.weight + ' ' + f.status) }));
