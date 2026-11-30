# -*- coding: utf-8 -*-
"""איתור הכלים שהמנוע צריך: ffmpeg, ffprobe, node, Chrome, puppeteer-core ותיקיות הפונטים.

סדר העדיפות לכל כלי: פרמטר בשורת הפקודה, משתנה סביבה, קובץ ההגדרות של הצינור
(skills/video-pipeline/scripts/common.py, אם קיים ותקין), ולבסוף חיפוש במקומות המקובלים.
המנוע עובד גם בלי קובץ ההגדרות של הצינור: אז נשארים הפרמטרים, משתני הסביבה והחיפוש.
"""
import glob
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
PLUGIN_ROOT = os.path.dirname(os.path.dirname(SKILL_DIR))
PIPELINE_SCRIPTS = os.path.join(PLUGIN_ROOT, "skills", "video-pipeline", "scripts")

_common = None
_tried = False


def common():
    """המודול common של הצינור, או None כשאין קובץ הגדרות (המנוע ממשיך בלעדיו)."""
    global _common, _tried
    if _tried:
        return _common
    _tried = True
    if os.path.isfile(os.path.join(PIPELINE_SCRIPTS, "common.py")):
        sys.path.insert(0, PIPELINE_SCRIPTS)
        try:
            import common as c  # noqa
            _common = c
        except SystemExit:
            _common = None
        except Exception:
            _common = None
        finally:
            if PIPELINE_SCRIPTS in sys.path:
                sys.path.remove(PIPELINE_SCRIPTS)
    if _common is None:
        for s in (sys.stdout, sys.stderr):
            try:
                s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    return _common


def _cfg(key, default=""):
    c = common()
    if c is None:
        return default
    try:
        return c.cfg(key, default)
    except SystemExit:
        return default


def ffmpeg():
    c = common()
    return os.environ.get("HVS_FFMPEG") or (c.FFMPEG if c else None) or shutil.which("ffmpeg") or "ffmpeg"


def ffprobe():
    c = common()
    return os.environ.get("HVS_FFPROBE") or (c.FFPROBE if c else None) or shutil.which("ffprobe") or "ffprobe"


def node():
    return os.environ.get("HVS_NODE") or _cfg("overlay.node_exe") or shutil.which("node") or "node"


def tools_dir():
    c = common()
    if c is not None:
        return c.TOOLS_DIR
    return os.environ.get("HVS_TOOLS_DIR") or os.path.join("C:" + os.sep, "video-tools")


def puppeteer(arg=None):
    """תיקיית החבילה puppeteer-core. ריק = להשאיר ל-node לחפש לבד."""
    cands = [arg, os.environ.get("HVS_PUPPETEER"), _cfg("overlay.puppeteer_dir"),
             os.path.join(tools_dir(), "hyperframes", "node_modules", "puppeteer-core")]
    for p in cands:
        if p and os.path.isdir(p):
            return p
    return ""


def chrome(arg=None):
    """קובץ ההרצה של Chrome (עדיף chrome-headless-shell). ריק = להשאיר ל-node לחפש לבד."""
    cands = [arg, os.environ.get("HVS_CHROME"), _cfg("overlay.chrome_exe")]
    home = os.path.expanduser("~")
    shells = glob.glob(os.path.join(home, ".cache", "hyperframes", "chrome", "chrome-headless-shell", "*", "*", "chrome-headless-shell*"))
    cands += sorted(shells, reverse=True)
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


def font_dirs(extra=None):
    """תיקיות פונטים, לפי סדר החיפוש: מהפרמטר, ממשתנה הסביבה, מההגדרות, ותיקיית הפונטים של הפלאגין."""
    out = []
    for p in list(extra or []) + [os.environ.get("HVS_FONTS_DIR"), _cfg("paths.fonts_dir"), os.path.join(PLUGIN_ROOT, "fonts")]:
        if p and os.path.isdir(p) and os.path.abspath(p) not in out:
            out.append(os.path.abspath(p))
    return out


def node_tool_args(args):
    """הפרמטרים שמעבירים לסקריפטי ה-node (cap.js, fontboard.js)."""
    out = []
    ch, pp = chrome(getattr(args, "chrome", None)), puppeteer(getattr(args, "puppeteer", None))
    if ch:
        out += ["--chrome", ch]
    if pp:
        out += ["--puppeteer", pp]
    for d in font_dirs(getattr(args, "fonts_dir", None)):
        out += ["--fonts-dir", d]
    return out


def add_tool_args(ap):
    ap.add_argument("--chrome", help="קובץ ההרצה של Chrome או chrome-headless-shell (ברירת מחדל: חיפוש אוטומטי)")
    ap.add_argument("--puppeteer", help="תיקיית החבילה puppeteer-core (ברירת מחדל: חיפוש אוטומטי)")
    ap.add_argument("--fonts-dir", action="append", help="תיקיית פונטים נוספת (אפשר כמה פעמים); נבדקת לפני תיקיית הפונטים של הפלאגין")
