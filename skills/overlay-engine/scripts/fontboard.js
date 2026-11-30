// fontboard.js - "לוח אותיות": תמונה אחת שמשווה את אותו טקסט בכמה פונטים, כדי לבחור אות בעין.
//   node fontboard.js --out board.png [--fonts Hadas,Shofar,Romm] [--current Frank]
//        [--headline "כותרת לדוגמה|בשתי שורות"] [--line "משפט רגיל"] [--verse "פסוק מנוקד"]
//        [--cols 2] [--bg "#2A2420"] [--chrome exe] [--puppeteer dir] [--fonts-dir dir]
// --fonts: כינויים מתוך fonts.json. בלי הפרמטר: כל המשפחות שהקובץ שלהן נמצא.
// --current: הפונט שבשימוש היום; מוצג ראשון עם התווית "היום".
const fs = require('fs'), path = require('path');
const env = require('./env.js');

const LETTERS = 'אבגדהוזחטיכלמנסעפצקרשת';
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

(async () => {
  const a = env.parseArgs(process.argv.slice(2), ['fonts-dir']);
  if (!a.out) env.fail('שימוש: node fontboard.js --out board.png [--fonts a,b,c] [--current alias] [--headline ..] [--line ..] [--verse ..]');
  const fonts = env.fontSetup(a['fonts-dir']);
  const info = {};
  for (const f of fonts.faces) if (!info[f.alias]) info[f.alias] = f;
  const have = [...new Set(fonts.found.map(f => f.alias))];
  let list = a.fonts ? String(a.fonts).split(',').map(s => s.trim()).filter(Boolean) : have.filter(x => x !== a.current);
  const skipped = list.filter(x => !have.includes(x));
  if (skipped.length) console.log('FONTS NOT FOUND (skipped): ' + skipped.join(', '));
  list = list.filter(x => have.includes(x));
  if (a.current && have.includes(a.current)) list = [a.current, ...list.filter(x => x !== a.current)];
  if (!list.length) env.fail('לא נמצא אף פונט להצגה');

  const headline = String(a.headline || 'כותרת לדוגמה|בשתי שורות').split('|');
  const line = String(a.line || 'משפט רגיל לדוגמה, כמו שורת כתובית בסרטון');
  const verse = a.verse === 'none' ? '' : String(a.verse || 'הִנֵּה מַה טּוֹב וּמַה נָּעִים שֶׁבֶת אַחִים גַּם יָחַד');
  const cols = Math.max(1, parseInt(a.cols || '2', 10) || 2);
  const bg = a.bg || '#2A2420';
  const TW = 900, TH = verse ? 400 : 350, GAP = 10;
  const rows = Math.ceil(list.length / cols);
  const W = cols * TW + (cols + 1) * GAP, H = rows * TH + (rows + 1) * GAP;

  let n = 0;
  const tiles = list.map(al => {
    const f = info[al];
    const label = (al === a.current) ? `היום: ${f.name}` : `אות ${LETTERS[n++] || n}: ${f.he || f.name} (${f.name})`;
    return `<div class="tile"><div class="lab">${esc(label)}</div>` +
      `<div class="hl" style="font-family:${al}">${headline.map(esc).join('<br>')}</div>` +
      `<div class="ln" style="font-family:${al}">${esc(line)}</div>` +
      (verse ? `<div class="vs" style="font-family:${al}">${esc(verse)}</div>` : '') + '</div>';
  }).join('\n');
  const html = `<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><style>
${fonts.css}
:root{font-synthesis:none}
*{box-sizing:border-box;margin:0;padding:0}
body{width:${W}px;height:${H}px;background:#ECE6D8;display:grid;grid-template-columns:repeat(${cols},${TW}px);gap:${GAP}px;padding:${GAP}px;overflow:hidden}
.tile{height:${TH}px;background:linear-gradient(160deg,${bg},#151210);color:#F6F1E7;padding:26px 40px;overflow:hidden;direction:rtl;text-align:right}
.lab{font:600 22px Plex,sans-serif;color:#E9DCC3;margin-bottom:8px;white-space:nowrap}
.hl{font-weight:700;font-size:92px;line-height:1.08;white-space:nowrap}
.ln{font-weight:400;font-size:32px;line-height:1.5;margin-top:12px;white-space:nowrap}
.vs{font-weight:400;font-size:36px;line-height:1.5;white-space:nowrap}
</style></head><body>${tiles}</body></html>`;

  const out = path.resolve(a.out);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const tmp = out + '.tmp.html';
  fs.writeFileSync(tmp, html, 'utf8');
  const browser = await env.launch(a);
  try {
    const p = await browser.newPage();
    await p.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
    await p.goto(env.pathToFileURL(tmp).href);
    const bad = await p.evaluate(async () => {
      await document.fonts.ready;
      const r = await Promise.all([...document.fonts].map(f => f.load().then(() => null, () => f.family)));
      await document.fonts.ready;
      return r.filter(Boolean);
    });
    if (bad.length) console.error('FONTS NOT LOADED: ' + bad.join(', '));
    await p.screenshot({ path: out });
    console.log(`fonts ${list.length}: ${list.join(', ')}`);
    console.log(out);
  } finally {
    await browser.close();
    if (!a['keep-html']) fs.unlinkSync(tmp);
  }
})().catch(e => { console.error(e); process.exit(1); });
