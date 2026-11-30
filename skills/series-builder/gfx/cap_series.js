// node cap_series.js <episode dir> <scale 1|2> [t1,t2,... | from-to frames]
// מצלם את שכבת הגרפיקה השקופה של פרק. scale 2 על במה של 1920x1080 = פריימים של 3840x2160.
//   בלי פרמטר שלישי: כל הפריימים אל <ep>/fr<scale>/00000.png ...
//   "a-b": טווח פריימים (כך מפצלים את הצילום לכמה תהליכים; R(t) תלוי רק ב-t)
//   "3.2,5.6": תמונות בודדות בזמנים האלה אל <ep>/still-<t>.png (לבדיקה מהירה של עיצוב)
const path = require('path'), fs = require('fs');
const G = require('./gfx_common.js');
(async () => {
  const ep = path.resolve(process.argv[2]), scale = +(process.argv[3] || 1), arg = process.argv[4];
  const DJ = JSON.parse(fs.readFileSync(path.join(ep, 'data.json'), 'utf8'));
  const stageFile = path.join(ep, '_stage_' + process.pid + '.html');
  process.on('exit', () => { try { fs.unlinkSync(stageFile); } catch (e) { } });
  const stage = G.writeStage(path.join(__dirname, 'stage_' + (DJ.stage || 'series') + '.html'), stageFile, { fonts: DJ.fonts, data: path.join(ep, 'data.js'), extra: [DJ.intro && DJ.intro.shape_js] });
  const b = await G.launch();
  const p = await b.newPage();
  await p.setViewport({ width: DJ.vw || 1920, height: DJ.vh || 1080, deviceScaleFactor: scale });
  p.on('pageerror', e => console.error('PAGE ERROR', e.message));
  await p.goto(stage);
  const info = await p.evaluate(() => window.READY);
  if (info.fonts.length) console.error('FONTS NOT LOADED', info.fonts);
  const n = Math.round(info.dur * info.fps);
  if (arg && (arg.indexOf(',') >= 0 || arg.indexOf('-') < 0)) {
    for (const s of arg.split(',')) {
      await p.evaluate(t => window.R(t), +s);
      await p.screenshot({ path: path.join(ep, `still-${s}.png`), omitBackground: true });
    }
    console.log('stills', arg);
  } else {
    const dir = path.join(ep, 'fr' + scale); fs.mkdirSync(dir, { recursive: true });
    let a = 0, z = n;
    if (arg) { const m = arg.split('-'); a = +m[0]; z = Math.min(n, +m[1]); }
    for (let i = a; i < z; i++) {
      await p.evaluate(t => window.R(t), i / info.fps);
      await p.screenshot({ path: path.join(dir, String(i).padStart(5, '0') + '.png'), omitBackground: true, optimizeForSpeed: true });
    }
    console.log('frames', a, z, 'of', n);
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
