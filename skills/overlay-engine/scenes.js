// מנוע שכבות הגרפיקה: עשר סצנות כתבניות מונעות-נתונים.
// החוזה: כל סצנה היא פונקציה setup(D) שבונה DOM פעם אחת ומחזירה render(t).
// render(t) חייבת להיות פונקציה טהורה של הזמן: אותו t נותן תמיד אותה תמונה, בלי קשר לסדר הקריאות.
// לכן אין כאן Math.random, Date, אנימציות CSS, transition או מצב שמצטבר בין פריימים.
// הקואורדינטות הן בפיקסלים של קנבס התכנון (1080x1920 או 1920x1080); הבמה כולה מוקטנת או מוגדלת לגודל הווידאו.
(function () {
  const D = window.SCENE, P = D.params || {};
  const root = document.getElementById('root');
  root.style.width = D.dw + 'px'; root.style.height = D.dh + 'px';
  root.style.transform = `scale(${D.k})`;
  for (const [k, v] of Object.entries(D.colors || {})) document.documentElement.style.setProperty('--' + k, v);
  const F = Object.assign({}, window.FONT_ROLES || {}, D.fonts || {});

  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const eo = x => 1 - Math.pow(1 - clamp(x), 3);           // ease-out מעוקב: נחיתה רכה
  const pr = (t, t0, d) => clamp((t - t0) / d);            // התקדמות 0..1 של מהלך שמתחיל ב-t0 ונמשך d
  const num = (v, def) => (typeof v === 'number' ? v : def);

  function el(css, text, cls, parent) {
    const e = document.createElement('div');
    e.style.cssText = css; if (text != null) e.textContent = text; if (cls) e.className = cls;
    (parent || root).appendChild(e); return e;
  }
  function fit(e, maxW, maxSize, minSize = 20) {            // מקטין גופן עד שהשורה הרחבה נכנסת
    let s = maxSize; e.style.fontSize = s + 'px';
    while (e.scrollWidth > maxW && s > minSize) { s -= 2; e.style.fontSize = s + 'px'; }
    return s;
  }
  function active(ph, t) { for (const p of ph) if (t >= p.s && t < p.e) return p; return null; }
  // כתובית משפט: נכנסת בדהייה קצרה עם עלייה קלה, יוצאת בחיתוך.
  // e._p הוא מטמון של הטקסט המוצג בלבד; התוצאה תלויה רק ב-t.
  function cap(e, ph, t, opt = {}) {
    const p = active(ph, t);
    if (!p) { e.style.opacity = 0; return null; }
    if (e._p !== p) { e._p = p; e.textContent = p.text; if (opt.onText) opt.onText(e, p); }
    const k = eo(pr(t, p.s, opt.fade || 0.16));
    e.style.opacity = k;
    e.style.transform = (opt.tf || '') + ` translateY(${(1 - k) * (opt.dy == null ? 8 : opt.dy)}px)`;
    return p;
  }

  const S = {};

  // 1. דף מתוך ספר: שורת ראש עמוד, כתובית משפט, ופעם אחת כרטיס פסוק מנוקד שיורד מלמעלה.
  S['book-page'] = () => {
    const head = el('top:296px;left:70px;right:70px;height:50px;font-weight:400;font-size:38px;opacity:.9', null, 'sh');
    head.style.fontFamily = F.paperHead;
    if (P.header_right) el('right:0;top:0;white-space:nowrap', P.header_right, null, head);
    if (P.header_left) el('left:0;top:0;white-space:nowrap', P.header_left, null, head);
    if (P.header_right && P.header_left) el('left:190px;right:210px;top:24px;height:1.5px;background:rgba(246,241,231,.6)', null, null, head);
    const c = el('left:90px;right:90px;bottom:585px;text-align:center;font-weight:700;font-size:64px;line-height:1.3', '', 'sh bal');
    c.style.fontFamily = F.caption;
    const V = P.verse;
    if (!V) return t => { cap(c, D.ph, t); };
    const PH = 780;
    const paper = el(`top:0;left:0;width:1080px;height:${PH}px;background:var(--paper);color:var(--ink);box-shadow:0 2px 0 rgba(30,25,19,.25)`);
    const src = el('top:292px;left:0;right:0;text-align:center;font-weight:600;font-size:42px;opacity:.72', V.source || '', null, paper);
    src.style.fontFamily = F.source;
    const vbox = el('top:350px;left:60px;right:60px;height:280px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:600;line-height:1.55', null, null, paper);
    vbox.style.fontFamily = F.verse;
    const br = new Set(V.break_after || []);
    const spans = []; let line = null;
    V.words.forEach((w, i) => {
      if (!line) { line = document.createElement('div'); line.className = 'st'; line.style.whiteSpace = 'nowrap'; vbox.appendChild(line); }
      const s = document.createElement('span'); s.className = 'w'; s.textContent = w[0] + ' '; line.appendChild(s); spans.push(s);
      if (br.has(i + 1)) line = null;
    });
    let fs = 80; vbox.style.fontSize = fs + 'px';
    const tooBig = () => [...vbox.children].some(l => l.scrollWidth > 960) || vbox.scrollHeight > 284;
    while (tooBig() && fs > 36) { fs -= 2; vbox.style.fontSize = fs + 'px'; }
    el('top:640px;left:500px;width:80px;height:1.5px;background:rgba(30,25,19,.45)', null, null, paper);
    const pc = el('top:668px;left:60px;right:60px;text-align:center;font-weight:400;font-size:48px', '', null, paper);
    pc.style.fontFamily = F.caption;
    return t => {
      const on = t >= V.in - 0.15 && t < V.out;
      const k = eo(pr(t, V.in - 0.15, 0.55));
      paper.style.display = on ? 'block' : 'none';
      paper.style.transform = `translateY(${-(1 - k) * PH}px)`;
      head.style.opacity = on ? 0 : .9;
      // "מתמלא בדיו": כל מילה עולה מ-16% ל-100% אטימות ברגע שנאמרה
      spans.forEach((s, i) => { s.style.opacity = 0.16 + 0.84 * eo(pr(t, V.words[i][1] - 0.05, 0.22)); });
      if (on) {
        c.style.opacity = 0;
        const p = active(D.ph, t);
        const show = p && p.s > V.in + 1;
        const tx = show ? p.text : '';
        if (pc._t !== tx) { pc._t = tx; pc.textContent = tx; }
        pc.style.opacity = show ? eo(pr(t, p.s, .2)) : 0;
      } else cap(c, D.ph, t);
    };
  };

  // 2. כותרת עיתון: קו דק, שורת נושא, כותרת ענקית מיושרת לימין שעולה מתוך מסכה, והכתובית הראשונה ככותרת משנה.
  S['newspaper'] = () => {
    const g = el('left:0;right:0;top:860px;bottom:0;background:linear-gradient(180deg,rgba(0,0,0,0),rgba(0,0,0,.62) 45%,rgba(0,0,0,.7))');
    const T0 = num(P.title_in, 0.25), TOUT = num(P.title_out, 6.55);
    const tl = P.title_lines || [];
    const box = el('right:64px;left:64px;top:1010px;height:' + (176 + tl.length * 172) + 'px');
    const rule = el('right:0;left:0;top:0;height:3px;background:var(--white);transform-origin:right', null, null, box);
    const kick = el('right:0;top:20px;font-weight:600;font-size:32px;letter-spacing:.06em;white-space:nowrap', P.kicker || '', null, box);
    kick.style.fontFamily = F.plain;
    const lines = tl.map((tx, i) => {
      const m = el(`right:0;left:0;top:${76 + i * 172}px;height:190px;overflow:hidden`, null, null, box);
      const s = el('right:0;top:0;white-space:nowrap;font-weight:700;line-height:1.12;letter-spacing:-.01em', tx, 'sh', m);
      s.style.fontFamily = F.headline;
      fit(s, 950, 168); return s;
    });
    const sub = el(`right:64px;left:64px;top:${1010 + 98 + tl.length * 172}px;font-weight:500;font-size:44px;line-height:1.3;text-align:right`, '', 'sh');
    const c = el('left:80px;right:80px;bottom:500px;text-align:center;font-weight:500;font-size:56px;line-height:1.3', '', 'sh bal');
    sub.style.fontFamily = F.plain; c.style.fontFamily = F.plain;
    return t => {
      const on = t < TOUT;                                   // הכותרת נעלמת בחיתוך, לא בדהייה
      box.style.display = on ? 'block' : 'none';
      g.style.opacity = on ? 1 : 0.55;
      rule.style.transform = `scaleX(${eo(pr(t, T0, .5))})`;
      kick.style.opacity = eo(pr(t, T0 + .2, .4));
      lines.forEach((s, i) => { s.style.transform = `translateY(${(1 - eo(pr(t, T0 + .15 + i * .14, .6))) * 110}%)`; });
      if (on) { c.style.opacity = 0; cap(sub, D.ph, t, { dy: 0 }); }
      else { sub.style.opacity = 0; cap(c, D.ph, t); }
    };
  };

  // 3. כרזה: 2-3 מילים בכל פעם באות צרה וגבוהה, ומשפט מפתח אחד שממלא את רוחב המסך. לבן בלבד.
  S['poster'] = () => {
    const wrap = el('left:0;right:0;top:1040px;height:440px;display:flex;align-items:center;justify-content:center');
    const c = document.createElement('div'); c.className = 'st';
    c.style.cssText = 'white-space:pre;text-align:center;font-weight:700;line-height:.88;text-shadow:0 4px 28px rgba(0,0,0,.6),0 1px 3px rgba(0,0,0,.5)';
    c.style.fontFamily = F.poster; wrap.appendChild(c);
    let ph = D.ph;
    if (P.big) {
      const big = { s: P.big.s, e: P.big.e, text: P.big.text, big: 1 };
      ph = D.ph.filter(p => !(p.s >= big.s - .01 && p.s < big.e - .01)).concat([big]);
    }
    return t => {
      const p = active(ph, t);
      if (!p) { c.style.opacity = 0; return; }
      if (c._p !== p) { c._p = p; c.textContent = p.text; fit(c, p.big ? 980 : 940, p.big ? 300 : 196); }
      const k = eo(pr(t, p.s, p.big ? .22 : .12));
      c.style.opacity = clamp(k * 1.6); c.style.transform = `scale(${1.07 - .07 * k})`;
    };
  };

  // 4. תיעודי: כרטיס שם דק, רשימה שנערמת בזמן שהפריטים נאמרים, מסך מלא לנתון אחד, וכתובית על רצועה כהה.
  S['documentary'] = () => {
    const nameIn = num(P.name_in, .3), nameOut = num(P.name_out, 4.3);
    let name = null;
    if (P.name) {
      name = el('right:64px;top:300px;width:700px;height:110px', null, 'sh');
      el('right:0;top:0;width:5px;height:104px;background:var(--white)', null, null, name);
      el('right:26px;top:-2px;font-weight:600;font-size:46px;white-space:nowrap', P.name, null, name).style.fontFamily = F.plain;
      if (P.role) el('right:26px;top:62px;font-weight:400;font-size:32px;white-space:nowrap;opacity:.9', P.role, null, name).style.fontFamily = F.plain;
    }
    const L = P.list || [];
    const items = L.map((it, i) => { const e = el(`right:64px;top:${985 + i * 70}px;font-weight:700;font-size:62px;line-height:1;white-space:nowrap`, it[0], 'sh'); e.style.fontFamily = F.key; return e; });
    const listOut = num(P.list_out, 1e9);
    const N = P.number; let card = null;
    if (N) {
      card = el(`left:0;top:0;width:${D.dw}px;height:${D.dh}px;background:#0D0C0A`);
      const v = el('left:40px;right:40px;top:640px;text-align:center;font-weight:800;line-height:1;font-stretch:62.5%;color:var(--white);direction:ltr;letter-spacing:-.01em;white-space:nowrap', N.value, null, card);
      v.style.fontFamily = F.number; fit(v, 1000, 330, 80);
      el('left:300px;right:300px;top:1010px;height:2px;background:rgba(246,241,231,.5)', null, null, card);
      if (N.caption) el('left:0;right:0;top:1046px;text-align:center;font-weight:500;font-size:48px;color:var(--white)', N.caption, null, card).style.fontFamily = F.plain;
      card.style.display = 'none';
    }
    const cw = el('left:0;right:0;top:1396px;height:80px;display:flex;justify-content:center');
    const c = document.createElement('div'); c.className = 'st';
    c.style.cssText = 'font-weight:500;font-size:50px;line-height:1.25;background:rgba(12,11,10,.84);padding:10px 22px 12px;white-space:nowrap';
    c.style.fontFamily = F.plain; cw.appendChild(c);
    return t => {
      if (name) {
        name.style.opacity = eo(pr(t, nameIn, .45)) * (t < nameOut ? 1 : 0);
        name.style.transform = `translateX(${(1 - eo(pr(t, nameIn, .5))) * 30}px)`;
      }
      items.forEach((e, i) => {
        const s = L[i][1], nxt = i + 1 < L.length ? L[i + 1][1] : 1e9;
        const k = eo(pr(t, s - .04, .18));
        e.style.opacity = t >= listOut ? 0 : k * (t >= nxt ? .5 : 1);   // הפריט הקודם יורד לחצי כשהבא נאמר
        e.style.transform = `translateX(${(1 - k) * 18}px)`;
      });
      if (card) card.style.display = (t >= N.in && t < N.out) ? 'block' : 'none';
      const p = cap(c, D.ph, t, { dy: 0, fade: .1, onText: e => fit(e, 940, 50, 30) });
      cw.style.opacity = p ? 1 : 0;
    };
  };

  // 5. משפט אחד: כמעט בלי גרפיקה, ופעם אחת התמונה מתכהה והמשפט החזק נכתב בגדול, שורה אחרי שורה.
  S['one-line'] = () => {
    const dim = el(`left:0;top:0;width:${D.dw}px;height:${D.dh}px;background:#000;opacity:0`);
    const c = el('left:110px;right:110px;bottom:585px;text-align:center;font-weight:700;font-size:58px;line-height:1.3', '', 'sh bal');
    c.style.fontFamily = F.key;
    const K = P.key;
    if (!K) return t => { cap(c, D.ph, t); };
    const key = el('left:60px;right:60px;top:700px;text-align:center;font-weight:700;line-height:1.22;display:none');
    key.style.fontFamily = F.key;
    const ls = K.lines.map(l => { const d = document.createElement('div'); d.className = 'st'; d.style.whiteSpace = 'nowrap'; d.textContent = l[0]; key.appendChild(d); return d; });
    key.style.display = 'block';
    let fs = 132; key.style.fontSize = fs + 'px';
    while (ls.some(d => d.scrollWidth > 960) && fs > 60) { fs -= 2; key.style.fontSize = fs + 'px'; }
    return t => {
      const on = t >= K.in - .35 && t < K.out;
      dim.style.opacity = on ? .66 * eo(pr(t, K.in - .35, .4)) : 0;
      key.style.display = on ? 'block' : 'none';
      ls.forEach((d, i) => { const k = eo(pr(t, K.lines[i][1] - .06, .5)); d.style.opacity = k; d.style.filter = `blur(${(1 - k) * 14}px)`; d.style.transform = `translateY(${(1 - k) * 18}px)`; });
      if (on) c.style.opacity = 0; else cap(c, D.ph, t);
    };
  };

  // 6. מסגרת נייר: הווידאו יושב בחלון בתוך "דף", ראש עמוד מעליו, והכתובית בדיו כהה מתחת לתמונה ולא עליה.
  S['paper-frame'] = () => {
    el('left:70px;top:300px;width:940px;height:1030px;box-shadow:0 0 0 3000px var(--paper);outline:2px solid rgba(30,25,19,.85);outline-offset:-1px');
    const h = el('left:70px;right:70px;top:196px;height:90px;color:var(--ink)');
    if (P.header_right) el('right:0;top:0;font-weight:400;font-size:60px;white-space:nowrap', P.header_right, null, h).style.fontFamily = F.paperTitle;
    if (P.header_left) el('left:0;top:16px;font-weight:400;font-size:36px;opacity:.8;white-space:nowrap', P.header_left, null, h).style.fontFamily = F.paper;
    el('left:0;right:0;top:78px;height:1.5px;background:rgba(30,25,19,.6)', null, null, h);
    const c = el('left:90px;right:90px;top:1372px;height:170px;display:flex;align-items:center;justify-content:center;text-align:center;font-weight:400;font-size:64px;line-height:1.3;color:var(--ink)', null, 'bal');
    c.style.fontFamily = F.paperHead;
    const inner = document.createElement('div'); inner.className = 'st bal'; c.appendChild(inner);
    if (P.footer) el('left:0;right:0;top:1580px;text-align:center;font-weight:600;font-size:32px;color:var(--ink);opacity:.55', P.footer).style.fontFamily = F.source;
    return t => { cap(inner, D.ph, t, { dy: 0 }); };
  };

  // 7. סולם גדלים: כל משפט הוא בלוק מיושר לימין, שורות קטנות מול מילות מפתח ענקיות. הדגשה בגודל ובעובי בלבד.
  S['size-ladder'] = () => {
    const blocks = (P.blocks || []).map(b => {
      const w = el('right:60px;left:60px;top:1010px;display:flex;flex-direction:column;align-items:flex-start');
      const ls = b.lines.map(l => {
        const d = document.createElement('div'); d.className = 'st sh';
        d.style.cssText = `white-space:nowrap;font-weight:${l.bold ? 600 : 400};line-height:${l.size > 120 ? .98 : 1.3};letter-spacing:${l.size > 120 ? '-.015em' : '0'}`;
        d.style.fontFamily = F.ladder; d.textContent = l.text; w.appendChild(d); fit(d, 960, l.size); return d;
      });
      w.style.display = 'none';
      return { b, w, ls, s: b.lines[0].s };
    });
    return t => blocks.forEach(B => {
      const on = t >= B.s - .05 && t < B.b.e;
      B.w.style.display = on ? 'flex' : 'none';
      B.ls.forEach((d, i) => { const k = eo(pr(t, B.b.lines[i].s - .05, .2)); d.style.opacity = k; d.style.transform = `translateY(${(1 - k) * 16}px)`; });
    });
  };

  // 8. סרטון יומי לרוחב: כתובית באות ספר עד שתי שורות עם צל רך, ותג הסדרה + תאריך לכמה שניות.
  S['daily-book'] = () => {
    const tagIn = num(P.tag_in, .2), tagOut = num(P.tag_out, 6.5);
    const tag = el('right:84px;top:60px;width:700px;height:130px', null, 'sh');
    if (P.series) el('right:0;top:0;font-weight:700;font-size:58px;white-space:nowrap', P.series, null, tag).style.fontFamily = F.source;
    if (P.series && P.date) el('right:0;top:78px;width:150px;height:2px;background:var(--white);opacity:.8', null, null, tag);
    if (P.date) el('right:0;top:92px;font-weight:400;font-size:36px;white-space:nowrap', P.date, null, tag).style.fontFamily = F.caption;
    const c = el('left:190px;right:190px;bottom:64px;text-align:center;font-weight:700;font-size:76px;line-height:1.26;text-shadow:0 2px 5px rgba(0,0,0,.75),0 0 30px rgba(0,0,0,.7),0 0 60px rgba(0,0,0,.45)', '', 'bal');
    c.style.fontFamily = F.caption;
    return t => { tag.style.opacity = eo(pr(t, tagIn, .5)) * (1 - pr(t, tagOut, .5)); cap(c, D.ph, t); };
  };

  // 9. סרטון יומי לרוחב: רצועת נייר בתחתית. מימין שם הסדרה והתאריך, קו מפריד, ולידם הכתובית בדיו כהה.
  S['daily-strip'] = () => {
    const strip = el('left:0;top:840px;width:1920px;height:240px;background:var(--paper);color:var(--ink)');
    if (P.series) el('right:70px;top:54px;font-weight:700;font-size:58px;white-space:nowrap', P.series, null, strip).style.fontFamily = F.source;
    if (P.date) el('right:70px;top:140px;font-weight:400;font-size:34px;white-space:nowrap;opacity:.8', P.date, null, strip).style.fontFamily = F.caption;
    el('right:400px;top:44px;width:2px;height:152px;background:rgba(30,25,19,.5)', null, null, strip);
    const c = el('right:450px;left:80px;top:0;height:240px;display:flex;align-items:center;font-weight:400;font-size:68px;line-height:1.25;text-align:right', null, null, strip);
    c.style.fontFamily = F.paperTitle;
    const inner = document.createElement('div'); inner.className = 'st bal'; inner.style.width = '100%'; c.appendChild(inner);
    return t => { cap(inner, D.ph, t, { dy: 0 }); };
  };

  // 10. סרטון יומי בגרסה אנכית: ריבוע מהמקור באמצע, רקע כהה, שם הסרטון למעלה והכתובית מתחת לתמונה.
  S['daily-vertical'] = () => {
    el('left:0;top:330px;width:1080px;height:1080px;box-shadow:0 0 0 3000px var(--dark)');
    if (P.title) { const tt = el('left:40px;right:40px;top:138px;text-align:center;font-weight:700;line-height:1.1;white-space:nowrap', P.title); tt.style.fontFamily = F.headline; fit(tt, 1000, 70, 36); }
    const subline = [P.series, P.date].filter(Boolean).join(' · ');
    if (subline) el('left:0;right:0;top:238px;text-align:center;font-weight:600;font-size:38px;opacity:.7', subline).style.fontFamily = F.source;
    const c = el('left:70px;right:70px;top:1440px;height:190px;display:flex;align-items:center;justify-content:center;text-align:center;font-weight:700;font-size:60px;line-height:1.28');
    c.style.fontFamily = F.caption;
    const inner = document.createElement('div'); inner.className = 'st bal'; c.appendChild(inner);
    return t => { cap(inner, D.ph, t, { dy: 0 }); };
  };

  window.SCENES = S;
  // בונים את הסצנה רק אחרי שכל הפונטים נטענו, אחרת המדידות (fit) נעשות על פונט המערכת.
  window.READY = (async () => {
    if (window.FONT_CSS) { const st = document.createElement('style'); st.textContent = window.FONT_CSS; document.head.appendChild(st); }
    await document.fonts.ready;
    const faces = [...document.fonts];
    const res = await Promise.all(faces.map(f => f.load().then(() => null, () => f.family + ' ' + f.weight)));
    await document.fonts.ready;
    if (!S[D.scene]) throw new Error('unknown scene: ' + D.scene);
    window.R = S[D.scene]();
    window.R(0);
    return { w: D.w, h: D.h, fps: D.fps, dur: D.dur, fontsFailed: res.filter(Boolean), fontsLoaded: faces.length - res.filter(Boolean).length };
  })();
})();
