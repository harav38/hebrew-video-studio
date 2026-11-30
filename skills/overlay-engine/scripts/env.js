// משותף ל-cap.js ול-fontboard.js: פרמטרים, איתור Chrome ו-puppeteer-core, והגדרות הפונטים.
// סדר העדיפות: פרמטר בשורת הפקודה, משתנה סביבה (HVS_CHROME, HVS_PUPPETEER, HVS_FONTS_DIR), חיפוש במקומות המקובלים.
const fs = require('fs'), os = require('os'), path = require('path');
const { pathToFileURL } = require('url');

const SKILL_DIR = path.dirname(__dirname);
const PLUGIN_ROOT = path.dirname(path.dirname(SKILL_DIR));

function parseArgs(argv, multi = []) {
  const a = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const x = argv[i];
    if (!x.startsWith('--')) { a._.push(x); continue; }
    const k = x.slice(2);
    const v = (i + 1 < argv.length && !argv[i + 1].startsWith('--')) ? argv[++i] : true;
    if (multi.includes(k)) (a[k] = a[k] || []).push(v); else a[k] = v;
  }
  return a;
}

function fail(msg) { console.error(msg); process.exit(2); }

function loadPuppeteer(arg) {
  const tools = process.env.HVS_TOOLS_DIR || 'C:/video-tools';
  const cands = [arg, process.env.HVS_PUPPETEER, path.join(tools, 'hyperframes', 'node_modules', 'puppeteer-core')].filter(Boolean);
  for (const c of cands) {
    for (const p of [c, path.join(c, 'puppeteer-core'), path.join(c, 'node_modules', 'puppeteer-core')]) {
      if (fs.existsSync(path.join(p, 'package.json'))) return require(p);
    }
  }
  for (const name of ['puppeteer-core', 'puppeteer']) { try { return require(name); } catch (e) { /* ממשיכים */ } }
  fail('לא נמצאה החבילה puppeteer-core. מעבירים --puppeteer <תיקיית החבילה> או מגדירים HVS_PUPPETEER.\n' +
       'היא מותקנת יחד עם HyperFrames (node_modules/puppeteer-core בתיקיית הכלים).');
}

function findChrome(arg) {
  const cands = [arg, process.env.HVS_CHROME].filter(Boolean);
  const base = path.join(os.homedir(), '.cache', 'hyperframes', 'chrome', 'chrome-headless-shell');
  if (fs.existsSync(base)) {
    for (const ver of fs.readdirSync(base).sort().reverse()) {
      const vd = path.join(base, ver);
      if (!fs.statSync(vd).isDirectory()) continue;
      for (const sub of fs.readdirSync(vd)) {
        for (const exe of ['chrome-headless-shell.exe', 'chrome-headless-shell']) cands.push(path.join(vd, sub, exe));
      }
    }
  }
  for (const root of [process.env.PROGRAMFILES, process.env['PROGRAMFILES(X86)'], process.env.LOCALAPPDATA].filter(Boolean)) {
    cands.push(path.join(root, 'Google', 'Chrome', 'Application', 'chrome.exe'));
  }
  cands.push('/usr/bin/chromium', '/usr/bin/google-chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
  for (const c of cands) if (c && fs.existsSync(c) && fs.statSync(c).isFile()) return c;
  fail('לא נמצא Chrome. מעבירים --chrome <קובץ ההרצה> או מגדירים HVS_CHROME.\n' +
       'מומלץ chrome-headless-shell, שיורד יחד עם HyperFrames.');
}

async function launch(args) {
  const puppeteer = loadPuppeteer(args.puppeteer);
  const exe = findChrome(args.chrome);
  const shell = /headless-shell/i.test(path.basename(exe));
  return puppeteer.launch({
    executablePath: exe, headless: shell ? 'shell' : true,
    args: ['--allow-file-access-from-files', '--force-device-scale-factor=1', '--font-render-hinting=none', '--hide-scrollbars'],
  });
}

function fontDirs(extra) {
  const out = [];
  for (const d of [...(extra || []), process.env.HVS_FONTS_DIR, path.join(PLUGIN_ROOT, 'fonts')]) {
    if (d && d !== true && fs.existsSync(d) && !out.includes(path.resolve(d))) out.push(path.resolve(d));
  }
  return out;
}

// מחזיר { css, roles, found:[{alias,name,he,file}], missing:[...] } לפי fonts.json והקבצים שנמצאו בפועל.
function fontSetup(extraDirs) {
  const cfg = JSON.parse(fs.readFileSync(path.join(SKILL_DIR, 'fonts.json'), 'utf8'));
  const dirs = fontDirs(extraDirs);
  let css = ''; const found = [], missing = [];
  for (const f of cfg.faces) {
    const dir = dirs.find(d => fs.existsSync(path.join(d, f.file)));
    if (!dir) { missing.push(f); continue; }
    css += `@font-face{font-family:${f.alias};src:url("${pathToFileURL(path.join(dir, f.file)).href}");font-weight:${f.weight}` +
           (f.stretch ? `;font-stretch:${f.stretch}` : '') + '}\n';
    found.push(f);
  }
  return { css, roles: cfg.roles, found, missing, faces: cfg.faces, dirs };
}

module.exports = { SKILL_DIR, PLUGIN_ROOT, parseArgs, fail, launch, fontSetup, pathToFileURL };
