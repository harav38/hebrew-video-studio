// cap.js - מצלם את שכבת הגרפיקה השקופה, פריים אחרי פריים.
//   node cap.js --scene <scene.json> --out <תיקיית פריימים>                 כל הפריימים: 00000.png, 00001.png ...
//   node cap.js --scene <scene.json> --out <תיקייה> --stills 1.0,2.5        רק סטילס: still-1.0.png ...
// רשות: --chrome <exe>  --puppeteer <dir>  --fonts-dir <dir> (אפשר כמה)  --workers <n>
// כל פריים הוא קריאה ל-window.R(t) ואז צילום. מפני ש-R תלויה רק ב-t, אפשר לפצל את הטווח לכמה דפים במקביל.
const fs = require('fs'), path = require('path');
const env = require('./env.js');

(async () => {
  const a = env.parseArgs(process.argv.slice(2), ['fonts-dir']);
  if (!a.scene || !a.out) env.fail('שימוש: node cap.js --scene <scene.json> --out <dir> [--stills t1,t2] [--workers n]');
  const D = JSON.parse(fs.readFileSync(a.scene, 'utf8'));
  const fonts = env.fontSetup(a['fonts-dir']);
  const missAliases = [...new Set(fonts.missing.map(f => f.alias))].filter(al => !fonts.found.some(f => f.alias === al));
  if (missAliases.length) console.log('FONTS NOT FOUND (fallback will be used): ' + missAliases.join(', '));
  fs.mkdirSync(a.out, { recursive: true });
  const stage = env.pathToFileURL(path.join(env.SKILL_DIR, 'stage.html')).href;
  const browser = await env.launch(a);
  let failed = false;

  async function openPage() {
    const p = await browser.newPage();
    await p.setViewport({ width: D.w, height: D.h, deviceScaleFactor: 1 });
    p.on('pageerror', e => { failed = true; console.error('PAGE ERROR', e.message); });
    await p.evaluateOnNewDocument((scene, css, roles) => { window.SCENE = scene; window.FONT_CSS = css; window.FONT_ROLES = roles; }, D, fonts.css, fonts.roles);
    await p.goto(stage);
    const info = await p.evaluate(() => window.READY);
    if (info.fontsFailed.length) { failed = true; console.error('FONTS NOT LOADED: ' + info.fontsFailed.join(', ')); }
    return p;
  }

  try {
    if (a.stills) {
      const p = await openPage();
      for (const s of String(a.stills).split(',')) {
        await p.evaluate(t => window.R(t), +s);
        const out = path.join(a.out, `still-${s}.png`);
        await p.screenshot({ path: out, omitBackground: true });
        console.log(out);
      }
    } else {
      const n = D.frames || Math.floor(D.dur * D.fps + 0.5);
      const workers = Math.max(1, Math.min(8, parseInt(a.workers || '1', 10) || 1));
      const t0 = Date.now();
      await Promise.all([...Array(workers).keys()].map(async w => {
        const p = await openPage();
        for (let i = w; i < n; i += workers) {
          await p.evaluate(t => window.R(t), i / D.fps);
          await p.screenshot({ path: path.join(a.out, String(i).padStart(5, '0') + '.png'), omitBackground: true, optimizeForSpeed: true });
        }
      }));
      console.log(`frames ${n} workers ${workers} seconds ${((Date.now() - t0) / 1000).toFixed(1)}`);
    }
  } finally {
    await browser.close();
  }
  if (failed) process.exit(1);
})().catch(e => { console.error(e); process.exit(1); });
