// node measure.js <episode dir> <t> [scale]  - מודד את מיקום כל רכיב בפריים בזמן t (במקום להעריך בעין).
// מחזיר JSON: לכל רכיב עם שם (data-m) [top, bottom, left, right] בפיקסלים של הבמה, ורק לרכיבים שנראים באותו רגע.
// שימוש אופייני: למרכז קבוצה בדיוק בין שני גבולות, או לוודא שכתוביות וכותרת לא עולות זו על זו.
const path = require('path'), fs = require('fs');
const G = require('./gfx_common.js');
(async () => {
  const ep = path.resolve(process.argv[2]), t = +(process.argv[3] || 0);
  const DJ = JSON.parse(fs.readFileSync(path.join(ep, 'data.json'), 'utf8'));
  const stageFile = path.join(ep, '_stage_' + process.pid + '.html');
  process.on('exit', () => { try { fs.unlinkSync(stageFile); } catch (e) { } });
  const stage = G.writeStage(path.join(__dirname, 'stage_' + (DJ.stage || 'series') + '.html'), stageFile, { fonts: DJ.fonts, data: path.join(ep, 'data.js'), extra: [DJ.intro && DJ.intro.shape_js] });
  const b = await G.launch();
  const p = await b.newPage(); await p.setViewport({ width: DJ.vw || 1920, height: DJ.vh || 1080 });
  await p.goto(stage); await p.evaluate(() => window.READY);
  const r = await p.evaluate(tt => {
    window.R(tt);
    const out = {};
    document.querySelectorAll('[data-m]').forEach(e => {
      const cs = getComputedStyle(e), x = e.getBoundingClientRect();
      if (cs.display === 'none' || +cs.opacity < .05 || x.width < 1 || x.height < 1) return;
      let k = e.dataset.m, i = 2; while (k in out) k = e.dataset.m + i++;
      out[k] = [Math.round(x.top), Math.round(x.bottom), Math.round(x.left), Math.round(x.right)];
    });
    return out;
  }, t);
  console.log(JSON.stringify(r)); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
