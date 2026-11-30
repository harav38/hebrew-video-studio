// משותף לסקריפטי הצילום: איתור Chrome, טעינת puppeteer-core, ובניית עמוד הבמה מהתבנית.
// puppeteer-core לא מצורף לסקיל. הוא נטען מ-NODE_PATH (הסקריפטים בפייתון מגדירים אותו: SERIES_NODE_MODULES,
// או node_modules של HyperFrames בתיקיית הכלים). Chrome: SERIES_CHROME, או chrome-headless-shell מהמטמון של HyperFrames.
const fs = require('fs'), path = require('path'), os = require('os');
const { pathToFileURL } = require('url');

function newest(dir, re) {
  if (!fs.existsSync(dir)) return null;
  const ds = fs.readdirSync(dir).filter(d => re.test(d)).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  return ds.length ? path.join(dir, ds[ds.length - 1]) : null;
}

function findChrome() {
  const env = process.env.SERIES_CHROME || process.env.PUPPETEER_EXECUTABLE_PATH;
  if (env && fs.existsSync(env)) return env;
  const exe = process.platform === 'win32' ? '.exe' : '';
  for (const cache of [path.join(os.homedir(), '.cache', 'hyperframes', 'chrome'), path.join(os.homedir(), '.cache', 'puppeteer')]) {
    const v = newest(path.join(cache, 'chrome-headless-shell'), /./);
    if (v) {
      const sub = newest(v, /^chrome-headless-shell/);
      const p = sub && path.join(sub, 'chrome-headless-shell' + exe);
      if (p && fs.existsSync(p)) return p;
    }
  }
  const sys = process.platform === 'win32'
    ? [process.env['PROGRAMFILES'], process.env['PROGRAMFILES(X86)'], process.env['LOCALAPPDATA']].filter(Boolean).map(d => path.join(d, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    : ['/usr/bin/google-chrome', '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'];
  for (const p of sys) if (fs.existsSync(p)) return p;
  throw new Error('Chrome not found. Set SERIES_CHROME to chrome-headless-shell or chrome.');
}

function loadPuppeteer() {
  try { return require('puppeteer-core'); } catch (e) {
    throw new Error('puppeteer-core not found. Set NODE_PATH (or SERIES_NODE_MODULES when running through the python scripts) to a node_modules folder that contains it.');
  }
}

async function launch(extraArgs) {
  const exe = findChrome();
  const shell = /headless-shell/i.test(path.basename(exe));
  return loadPuppeteer().launch({ executablePath: exe, headless: shell ? 'shell' : true, args: ['--allow-file-access-from-files', '--font-render-hinting=none'].concat(extraArgs || []) });
}

const url = p => pathToFileURL(path.resolve(p)).href;

function fontCss(fonts) {
  return (fonts || []).map(f => `@font-face{font-family:${f.family};src:url("${url(f.file)}");font-weight:${f.weight}}`).join('\n');
}

// כותב עמוד במה מהתבנית: __FONTS__ = הגדרות הפונטים, __DATA__ = כתובת data.js, __GFX__ = כתובת תיקיית הגרפיקה,
// __EXTRA__ = סקריפטים נוספים מתיקיית העבודה (intro.shape_js: איור משלכם שמחליף את window.INTRO_SHAPE)
function writeStage(template, outFile, opts) {
  const html = fs.readFileSync(template, 'utf8')
    .split('__FONTS__').join(fontCss(opts.fonts))
    .split('__DATA__').join(opts.data ? url(opts.data) : '')
    .split('__GFX__').join(url(__dirname))
    .split('__EXTRA__').join((opts.extra || []).filter(Boolean).map(f => `<script src="${url(f)}"></script>`).join(''));
  fs.writeFileSync(outFile, html);
  return url(outFile);
}

module.exports = { findChrome, loadPuppeteer, launch, url, fontCss, writeStage };
