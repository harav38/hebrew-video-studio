// node card_shot.js <out.png> <card.json> [scale]  - מצלם כרטיס מלא (card_stop.html). scale 2 = 3840x2160.
// card.json: {top, kind, teaser, go, tab:[..], theme:{..}, bg, fonts:[{family,file,weight}]}  (נכתב על ידי make_stops.py)
const path = require('path'), fs = require('fs');
const G = require('./gfx_common.js');
(async () => {
  const [out, cardFile, sc] = process.argv.slice(2);
  const card = JSON.parse(fs.readFileSync(cardFile, 'utf8'));
  if (card.bg) card.bg = G.url(card.bg);
  const js = cardFile.replace(/\.json$/i, '') + '.card.js';
  fs.writeFileSync(js, 'window.CARD=' + JSON.stringify(card) + ';');
  const page = G.writeStage(path.join(__dirname, 'card_stop.html'), cardFile.replace(/\.json$/i, '') + '.card.html', { fonts: card.fonts, data: js });
  const b = await G.launch();
  const p = await b.newPage(); await p.setViewport({ width: 1920, height: 1080, deviceScaleFactor: +(sc || 1) });
  p.on('pageerror', e => console.error('PAGE ERROR', e.message));
  await p.goto(page); await p.evaluate(() => window.READY); await new Promise(r => setTimeout(r, 150));
  await p.screenshot({ path: out }); await b.close();
  console.log('card', out);
})().catch(e => { console.error(e); process.exit(1); });
