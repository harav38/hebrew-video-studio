# -*- coding: utf-8 -*-
"""משותף לכל סקריפטי series-builder: תיקיית העבודה, הגדרות הסדרה, נתיבי כלים, ffmpeg, פונטים.

אין כאן נתיבים קשיחים:
  תיקיית העבודה   --work <dir>  או משתנה הסביבה SERIES_WORK  (נתיב באנגלית בלבד, לא בתיקייה מסונכרנת)
  סקריפטי הצינור  ../../video-pipeline/scripts יחסית לקובץ הזה, או SERIES_PIPELINE_SCRIPTS
  node_modules     SERIES_NODE_MODULES, או <paths.tools_dir>/hyperframes/node_modules מקובץ ההגדרות של הצינור
  Chrome           SERIES_CHROME, או המטמון של HyperFrames (ראו gfx/find_chrome.js)
  מקודד            SERIES_ENCODER = nvenc | x264 (ברירת מחדל: nvenc כשהוא עובד במחשב)
"""
import os, sys, json, subprocess, shutil, glob

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PLUGIN = os.path.dirname(os.path.dirname(SKILL))
PIPE = os.environ.get("SERIES_PIPELINE_SCRIPTS") or os.path.join(os.path.dirname(SKILL), "video-pipeline", "scripts")
GFX = os.path.join(SKILL, "gfx")
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def utf8():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def pipeline_common():
    """המודול common של video-pipeline, או None כשקובץ ההגדרות של הצינור לא קיים במחשב."""
    if PIPE not in sys.path:
        sys.path.insert(0, PIPE)
    try:
        import common
        return common
    except BaseException:
        return None


def need_pipeline(name):
    p = os.path.join(PIPE, name)
    if not os.path.exists(p):
        sys.exit("לא נמצא הסקריפט של הצינור: %s\nמגדירים את SERIES_PIPELINE_SCRIPTS לתיקיית הסקריפטים של video-pipeline." % p)
    return p


def work_dir(explicit=None, ep=None):
    """תיקיית העבודה: הפרמטר, משתנה הסביבה, או שתי רמות מעל תיקיית הפרק (<work>/ep/<key>)."""
    w = explicit or os.environ.get("SERIES_WORK")
    if not w and ep:
        w = os.path.dirname(os.path.dirname(os.path.abspath(ep)))
    if not w:
        sys.exit("חסרה תיקיית העבודה: --work <dir> או משתנה הסביבה SERIES_WORK")
    w = os.path.abspath(w)
    if not os.path.isdir(w):
        sys.exit("תיקיית העבודה לא קיימת: " + w)
    return w


def ep_dir(work, key_or_path):
    """מפתח פרק או נתיב לתיקיית הפרק -> נתיב מלא."""
    if os.path.isdir(key_or_path) and os.path.exists(os.path.join(key_or_path, "config.json")):
        return os.path.abspath(key_or_path)
    return os.path.join(work, "ep", key_or_path)


def wp(work, p):
    """נתיב מההגדרות: מוחלט נשאר, יחסי = יחסית לתיקיית העבודה."""
    if not p:
        return p
    p = os.path.expanduser(os.path.expandvars(p))
    return p if os.path.isabs(p) else os.path.join(work, p)


def load_json(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(obj, p, indent=1):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def load_series(work):
    """הגדרות הסדרה (<work>/series.json). קובץ חסר = מילון ריק."""
    p = os.path.join(work, "series.json")
    return load_json(p) if os.path.exists(p) else {}


def load_ep(work, ep):
    """הגדרות פרק: ברירות המחדל של הסדרה (series.json -> defaults) ומעליהן config.json של הפרק."""
    S = load_series(work)
    C = dict(S.get("defaults") or {})
    C.update(load_json(os.path.join(ep, "config.json")))
    return S, C


def run(cmd, cwd=None, check=True):
    r = subprocess.run([str(x) for x in cmd], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode:
        print(" ".join(str(x) for x in cmd)[:700])
        print(r.stderr[-2500:])
        sys.exit(1)
    return r


def frames(path):
    r = run([FFPROBE, "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", path])
    return int((r.stdout.strip().split(",")[0] or "0"))


def duration(path):
    return float(run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout.strip())


def size(path):
    """רוחב וגובה כפי שהם מוצגים (אחרי סיבוב)."""
    o = json.loads(run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:stream_side_data=rotation:stream_tags=rotate",
                        "-of", "json", path]).stdout)["streams"][0]
    w, h = int(o["width"]), int(o["height"])
    rot = 0
    for sd in o.get("side_data_list") or []:
        rot = int(float(sd.get("rotation", 0) or 0))
    rot = rot or int((o.get("tags") or {}).get("rotate", 0) or 0)
    return (h, w) if abs(rot) in (90, 270) else (w, h)


def wtext(w):
    return (w.get("text") if w.get("text") is not None else w.get("word") or "").strip()


# ---------------------------------------------------------------- מקודד
_ENC = None


def encoder():
    global _ENC
    if _ENC is None:
        want = (os.environ.get("SERIES_ENCODER") or "").lower()
        if want in ("nvenc", "x264"):
            _ENC = want
        else:
            r = subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2:r=25", "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True)
            _ENC = "nvenc" if r.returncode == 0 else "x264"
    return _ENC


def venc(kind, fps=25, kbps=None):
    """פרמטרי קידוד: seg = מקטעי ביניים כמעט בלי איבוד, master = מאסטר, hd = עותק צפייה בקצב נתונים נתון."""
    nv = encoder() == "nvenc"
    if kind == "seg":
        return (["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "12"] if nv else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "10"]) + \
               ["-g", str(fps), "-bf", "0", "-pix_fmt", "yuv420p"]
    if kind == "master":
        return (["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "18", "-b:v", "0", "-maxrate", "80M", "-bufsize", "160M"] if nv
                else ["-c:v", "libx264", "-preset", "medium", "-crf", "17"]) + ["-profile:v", "high", "-g", str(fps * 2), "-pix_fmt", "yuv420p"]
    if kind == "hd":
        return (["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr"] if nv else ["-c:v", "libx264", "-preset", "medium"]) + \
               ["-b:v", "%dk" % kbps, "-maxrate", "%dk" % int(kbps * 1.4), "-bufsize", "%dk" % (kbps * 2), "-pix_fmt", "yuv420p"]
    raise ValueError(kind)


def hd_kbps(dur, target_mb=58, cap=9000):
    """קצב נתונים לעותק הצפייה כך שהקובץ יוצא בערך target_mb (עובר בוואטסאפ דרך קישור)."""
    return int(max(600, min(cap, target_mb * 8000 / max(dur, 1) - 200)))


def lut_filter(work, lut):
    """lut3d=... לשרשרת הפילטרים, או מחרוזת ריקה כשאין LUT. ffmpeg רץ עם cwd=work, ולכן הנתיב יחסי אליה."""
    if not lut:
        return ""
    p = wp(work, lut)
    if not os.path.exists(p):
        sys.exit("קובץ ה-LUT לא נמצא: %s (יוצרים עם make_lut.py)" % p)
    try:
        rel = os.path.relpath(p, work).replace("\\", "/")
    except ValueError:
        rel = None
    if rel is None or rel.startswith(".."):
        rel = p.replace("\\", "/").replace(":", "\\:")
    return "lut3d='%s'," % rel


# ---------------------------------------------------------------- פונטים
# משפחות הגרפיקה: UI = כותרות וכרטיסים, Cap = כתוביות רצות. לכל משפחה רשימת מועמדים; הראשון שכל קבציו קיימים נבחר.
FONT_DEFAULTS = {
    "UI": [
        [["IBMPlexSansHebrew-Regular.ttf", "400"], ["IBMPlexSansHebrew-Medium.ttf", "500"], ["IBMPlexSansHebrew-SemiBold.ttf", "600"], ["IBMPlexSansHebrew-Bold.ttf", "700"]],
        [["Heebo[wght].ttf", "100 900"]],
        [["Assistant[wght].ttf", "200 800"]],
    ],
    "Cap": [
        [["Karantina-Bold.ttf", "700"]],
        [["Heebo[wght].ttf", "100 900"]],
        [["SecularOne-Regular.ttf", "400"]],
    ],
}


def font_dirs(work, S, extra=None):
    out = []
    for d in [extra, os.environ.get("SERIES_FONTS"), wp(work, S.get("fonts_dir")) if S.get("fonts_dir") else None,
              os.path.join(work, "fonts"), os.path.join(PLUGIN, "fonts")]:
        if d and os.path.isdir(d) and d not in out:
            out.append(d)
    return out


def resolve_fonts(work, S, extra=None):
    """רשימת {family, file, weight} לבמה. series.json יכול לקבוע fonts: {"UI": [[קובץ, משקל], ...], "Cap": [...]}."""
    dirs = font_dirs(work, S, extra)

    def find(name):
        if os.path.isabs(name) and os.path.exists(name):
            return name
        for d in dirs:
            p = os.path.join(d, name)
            if os.path.exists(p):
                return p
        return None

    out, notes = [], []
    for fam, cands in FONT_DEFAULTS.items():
        user = (S.get("fonts") or {}).get(fam)
        opts = ([user] if user else []) + cands
        for i, opt in enumerate(opts):
            got = [(find(f), w) for f, w in opt]
            if all(p for p, _ in got):
                out += [dict(family=fam, file=p, weight=str(w)) for p, w in got]
                if i > 0:
                    notes.append("%s: %s לא נמצא, נבחר %s" % (fam, opts[0][0][0], opt[0][0]))
                break
        else:
            sys.exit("לא נמצא אף פונט למשפחה %s. תיקיות שנבדקו: %s" % (fam, dirs))
    return out, notes


# ---------------------------------------------------------------- node
def node_env():
    env = dict(os.environ)
    cands = [os.environ.get("SERIES_NODE_MODULES")]
    c = pipeline_common()
    if c is not None:
        try:
            cands.append(c.tool_path("hyperframes", "node_modules"))
        except BaseException:
            pass
    cands += glob.glob(os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "npm", "node_modules"))
    have = [p for p in cands if p and os.path.isdir(os.path.join(p, "puppeteer-core"))]
    if have:
        env["NODE_PATH"] = os.pathsep.join(have + ([env["NODE_PATH"]] if env.get("NODE_PATH") else []))
    return env


def node():
    n = shutil.which("node")
    if not n:
        sys.exit("node לא מותקן (נדרש לצילום שכבת הגרפיקה)")
    return n


def yunet():
    p = os.environ.get("SERIES_YUNET") or os.path.join(PIPE, "face_detection_yunet_2023mar.onnx")
    if not os.path.exists(p):
        sys.exit("מודל זיהוי הפנים לא נמצא: %s (SERIES_YUNET)" % p)
    return p
