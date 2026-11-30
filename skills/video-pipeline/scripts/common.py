# -*- coding: utf-8 -*-
"""משותף לכל סקריפטי צינור הווידאו: קובץ ההגדרות, נתיבים, ffmpeg, טעינת ספריות CUDA.

כל ערך שתלוי במקום (שם הארגון, שם הדובר, תיקיות, קבוצות, כתובות, שמות סודות) מגיע מקובץ הגדרות אחד:
  הנתיב שבמשתנה הסביבה VIDEO_CONFIG, ואם אין: %USERPROFILE%\\.claude\\video-config\\config.json
השלד: install\\config.template.json בשורש הפלאגין. הסבר לכל מפתח: install\\CONFIG-KEYS.md.
אין בקובץ ההגדרות סודות, רק השם של כל סוד בכספת.
"""
import os, sys, io, json, subprocess, shutil
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ---------- קובץ ההגדרות ----------
CONFIG_PATH = os.environ.get("VIDEO_CONFIG") or os.path.join(os.path.expanduser("~"), ".claude", "video-config", "config.json")
_MISSING = object()
_CONFIG = None


def _expand(v):
    """%USERPROFILE% ו-~ בתוך ערכי טקסט."""
    if isinstance(v, str):
        return os.path.expanduser(os.path.expandvars(v))
    if isinstance(v, list):
        return [_expand(x) for x in v]
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    return v


def load_config():
    global _CONFIG
    if _CONFIG is None:
        if not os.path.isfile(CONFIG_PATH):
            raise SystemExit(
                "קובץ ההגדרות של מערכת הוידאו לא נמצא: " + CONFIG_PATH + "\n"
                "מה עושים: מעתיקים את config.template.json (מתיקיית ההתקנה) לנתיב הזה וממלאים את הערכים, "
                "או מגדירים את משתנה הסביבה VIDEO_CONFIG לנתיב של קובץ ההגדרות.")
        try:
            with open(CONFIG_PATH, encoding="utf-8-sig") as f:
                _CONFIG = json.load(f)
        except ValueError as e:
            raise SystemExit(f"קובץ ההגדרות {CONFIG_PATH} אינו JSON תקין: {e}")
    return _CONFIG


def cfg(key, default=_MISSING):
    """ערך מההגדרות לפי נתיב עם נקודות, למשל cfg("whatsapp.groups.reels_upload").
    ערך חסר או ריק: מחזיר את default אם ניתן; בלי default המפתח הוא חובה, והריצה נעצרת עם הסבר."""
    cur = load_config()
    for part in key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            cur = None
            break
    if cur is None or cur == "" or cur == [] or cur == {}:
        if default is _MISSING:
            raise SystemExit(f'בקובץ ההגדרות חסר ערך חובה: "{key}"\nהקובץ: {CONFIG_PATH}\nממלאים את הערך ומריצים שוב (הסבר לכל מפתח: CONFIG-KEYS.md).')
        return default
    return _expand(cur)


# ---------- מי אנחנו ----------
SITE_NAME = cfg("site.name")                        # שם הארגון, כפי שייכתב בפרומפטים ("אתה עורך הווידאו של ...")
SPEAKER_NAME = cfg("site.speaker_name")             # שם הדובר המלא, עם התואר
SPEAKER_SHORT = cfg("site.speaker_short", SPEAKER_NAME)   # הכינוי הקצר של הדובר בתוך משפט ("שיעור של ...")
SPEAKER_TITLE = cfg("site.speaker_title", "")       # התפקיד של הדובר (שורה אחת)
TASK_PREFIX = cfg("site.task_prefix", "Video")      # קידומת המשימות המתוזמנות: <קידומת>-<שם המשימה>
# איך מתארים לקלוד את החומר (נכנס לפרומפטים של תיקון התמלול)
CONTENT_DAILY = cfg("content.daily_clip_desc", "סרטון יומי קצר")
CONTENT_LONG = cfg("content.long_desc", "הקלטה ארוכה")
CONTENT_LONG_CONTEXT = cfg("content.long_context", "נאום, שיעור, ראיון או תוכנית רדיו עם מגיש; לפעמים שאלות מהקהל")


def task_name(short):
    """שם המשימה המתוזמנת, למשל task_name("ReelsLearn") => "Video-ReelsLearn"."""
    return f"{TASK_PREFIX}-{short}"


# ---------- תיקיות ----------
DRIVE_ROOT = cfg("paths.drive_root")
PROJECT = cfg("paths.project_dir")
FONTS_DIR = cfg("paths.fonts_dir", os.path.join(PROJECT, "fonts"))
WORK_ROOT = cfg("paths.work_root", os.path.join(PROJECT, "work"))
TOOLS_DIR = cfg("paths.tools_dir", "C:/video-tools".replace("/", os.sep))
STATE_ROOT = cfg("paths.state_dir", os.path.join(os.path.expanduser("~"), ".claude", "state"))
ASCII_WORK_DIR = cfg("paths.ascii_work_dir", os.path.join(os.path.expanduser("~"), "video-work"))
SKILLS_DIR = cfg("paths.skills_dir", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GPU_PY = cfg("paths.pyannote_python", "C:/dev/pyannote-venv/Scripts/python.exe".replace("/", os.sep))                # פייתון של סביבה נפרדת עם torch CUDA (הפרדת דוברים, הפרדת קול); אם הקובץ לא קיים: הפייתון הרגיל
CLAUDE_WORK_DIR = cfg("paths.claude_work_dir", os.path.join(STATE_ROOT, "claude-empty-dir"))   # ספריית עבודה ריקה ל-claude -p: בלי CLAUDE.md, בלי הוקים

# שמות תיקיות האפיקים בתוך DRIVE_ROOT (אפשר לשנות בהגדרות; ברירות המחדל הן השמות שבמסמכי הסקילים)
FOLDERS = {
    "daily_clip": cfg("drive_folders.daily_clip", "הלכה יומית"),
    "reel": cfg("drive_folders.reel", "רילס"),
    "long_recordings": cfg("drive_folders.long_recordings", "שיעורים"),
    "events": cfg("drive_folders.events", "אירועים"),
    "shoot_day": cfg("drive_folders.shoot_day", "יום צילום"),
    "transcribe_inbox": cfg("drive_folders.transcribe_inbox", "שליחה לתמלול"),
    "music": cfg("drive_folders.music", "מוזיקה"),
}
# מזהי התיקיות בדרייב, לפי שם התיקייה (כמו שהסקריפטים מקבלים ב---format)
DRIVE_IDS = {os.path.basename(DRIVE_ROOT.rstrip("\\/")): cfg("drive_ids.root", "")}
for _k, _name in FOLDERS.items():
    DRIVE_IDS[_name] = cfg("drive_ids." + _k, "")
MUSIC_DIR = os.path.join(DRIVE_ROOT, FOLDERS["music"])

ASR_MODEL = cfg("asr.model", "ivrit-ai/whisper-large-v3-turbo-ct2")
FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"


def state_dir(name):
    """תיקיית המצב של אפיק (קובץ מצב, לוג, נעילה). מחוץ לדרייב."""
    return os.path.join(STATE_ROOT, name)


def tool_path(*parts):
    """נתיב לכלי חיצוני בתוך תיקיית הכלים (paths.tools_dir)."""
    return os.path.join(TOOLS_DIR, *parts)


def claude_cli():
    """הנתיב ל-Claude Code במחשב, או "" כשלא נמצא."""
    cands = [
        tool_path("claude-cli", "claude.exe"),
        os.path.join(os.environ.get("APPDATA", ""), "npm", "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe"),
        shutil.which("claude") or "",
    ]
    return next((p for p in cands if p and os.path.exists(p)), "")


def google_drivefs_dir():
    """תיקיית החשבון של Google Drive Desktop (בה metadata_sqlite_db). מההגדרות, ואם אין: החשבון היחיד שמותקן."""
    p = cfg("paths.drivefs_account_dir", "")
    if p:
        return p
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "DriveFS")
    found = [os.path.join(base, d) for d in (os.listdir(base) if os.path.isdir(base) else [])
             if d.isdigit() and os.path.exists(os.path.join(base, d, "metadata_sqlite_db"))]
    if len(found) == 1:
        return found[0]
    raise SystemExit("לא נמצאה תיקיית חשבון אחת של Google Drive Desktop. ממלאים בהגדרות את paths.drivefs_account_dir "
                     "(התיקייה עם המספר הארוך בתוך %LOCALAPPDATA%\\Google\\DriveFS).")


# ---------- סודות: רק שמות ומיקומים, אף פעם לא ערכים ----------
SECRETS_DIR = cfg("secrets.local_cache_dir", os.path.join(os.path.expanduser("~"), ".claude-secrets"))
BWS = cfg("secrets.bws_exe", os.path.join(SECRETS_DIR, "bws", "bws.exe"))
BWS_TOKEN_FILE = os.path.join(SECRETS_DIR, cfg("secrets.vault_token_file", "vault-token.txt"))


def secret_name(key, default=_MISSING):
    """השם של סוד בכספת, מתוך secrets.names.<key> בהגדרות."""
    return cfg("secrets.names." + key, default)


def vault_secrets():
    """כל הסודות שהאסימון של המחשב רשאי לקרוא, כמילון {שם: ערך}. לא מודפס ולא נשמר. זורק RuntimeError בכשל."""
    if not (os.path.exists(BWS) and os.path.exists(BWS_TOKEN_FILE)):
        raise RuntimeError("הכספת לא זמינה במחשב (bws או קובץ האסימון חסרים)")
    env = dict(os.environ, BWS_ACCESS_TOKEN=open(BWS_TOKEN_FILE, encoding="utf-8").read().strip())
    r = subprocess.run([BWS, "secret", "list", "-o", "json"], capture_output=True, text=True, encoding="utf-8", env=env, timeout=90)
    if r.returncode != 0:
        raise RuntimeError("קריאת הכספת נכשלה (bws)")
    return {s.get("key"): s.get("value") for s in json.loads(r.stdout)}


# ---------- וואטסאפ (WAHA) ----------
def waha_base():
    return cfg("whatsapp.waha_base_url").rstrip("/")


def waha_key_name(session):
    """שם הסוד של מפתח ה-WAHA לסשן: סשן השליחה או סשן הקריאה שבהגדרות."""
    if session == cfg("whatsapp.session_send", ""):
        return secret_name("waha_api_key_send")
    if session == cfg("whatsapp.session_read", ""):
        return secret_name("waha_api_key_read")
    raise SystemExit(f"הסשן {session} אינו סשן השליחה או הקריאה שבקובץ ההגדרות (whatsapp.session_send / whatsapp.session_read)")


def add_cuda_dlls():
    base = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
    for d in ("cublas", "cudnn", "cuda_nvrtc"):
        p = os.path.join(base, d, "bin")
        if os.path.isdir(p):
            os.add_dll_directory(p)
            os.environ["PATH"] = p + ";" + os.environ.get("PATH", "")


def run(cmd, quiet=True):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.stderr.write(r.stderr[-3000:] + "\n")
        raise SystemExit(f"נכשל: {cmd[0]} (קוד {r.returncode})")
    return r


def probe(path):
    r = run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    info = json.loads(r.stdout)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"].get("duration", 0))
    fps = 30.0
    if v and v.get("r_frame_rate"):
        n, d = v["r_frame_rate"].split("/"); fps = float(n) / float(d or 1)
    return {"duration": dur, "width": int(v["width"]) if v else 0, "height": int(v["height"]) if v else 0,
            "fps": fps, "has_audio": a is not None}


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json(obj, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def nvenc_args(cq=20):
    return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(cq), "-b:v", "0", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
