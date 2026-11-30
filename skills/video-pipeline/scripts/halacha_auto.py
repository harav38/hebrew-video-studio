# -*- coding: utf-8 -*-
"""
halacha_auto.py - עריכה אוטומטית של הסרטון היומי (אפיק הסרטון היומי מקצה לקצה).
השם היסטורי: זה אפיק הסרטון היומי. שם הקובץ, תיקיית המצב (halacha-auto) וכותרת הוובהוק (X-Halacha-Key) נשארו כדי לא לשבור תאימות; שם המשימה המתוזמנת: <task_prefix>-DailyClipAuto.

הזרימה:
1. קובץ נוחת ב-"<תיקיית האפיק>\\1-מקור" בדרייב (drive_folders.daily_clip), גם בשם הזמני "DD.MM.YYYY HH-MM - ממתין לכותרת.mp4" → העיבוד מתחיל מיד
   (אחרי שהגודל יציב בין שתי סריקות): תמלול (GPU) → תיקון תמלול בקלוד → חיתוך קצוות → ניקוי שמע → כתוביות → רינדור → תצוגה.
   התוצרים מחכים בתיקיית העבודה במחשב.
2. כשלקובץ יש כותרת ("DD.MM.YYYY - <כותרת>.mp4"; הזיהוי לפי טביעת אצבע: גודל + SHA1 של 8MB הראשונים, שלא משתנה בשינוי שם):
   התוצרים מועתקים ל-"3-מוכן" בשם עם הכותרת, המלא והתצוגה עולים לשרת הקבצים (scp, server.* בהגדרות),
   ו-POST "תוצר מוכן" נשלח ל-n8n. ב---dry-run שני השלבים האחרונים לא רצים.

הממשק עם n8n (שדות ה-payload, הכותרת, תור התיקונים) נקבע בצד השרת; הסקריפט רק שולח.
סודות (כותרת הוובהוק, כתובת הוובהוק, מפתח Claude) נקראים בזמן ריצה מהכספת ולא נשמרים בשום קובץ (חוץ מעותק מטמון בתיקיית הסודות).
מיועד למשימה מתוזמנת כל 2 דקות (<task_prefix>-DailyClipAuto, ראו tasks.json).
"""
import os, sys, re, json, time, shutil, hashlib, subprocess, argparse, datetime, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DRIVE_ROOT, WORK_ROOT, FOLDERS, FFMPEG, FFPROBE, probe, load_json, save_json, cfg, state_dir, secret_name,  # noqa: E402
                    claude_cli, CLAUDE_WORK_DIR, SECRETS_DIR, BWS, BWS_TOKEN_FILE, SPEAKER_NAME, CONTENT_DAILY, TASK_PREFIX)

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
SRC_DIR = os.path.join(DRIVE_ROOT, FOLDERS["daily_clip"], "1-מקור")
READY_DIR = os.path.join(DRIVE_ROOT, FOLDERS["daily_clip"], "3-מוכן")
PREVIEW_DIR = os.path.join(READY_DIR, "תצוגה-לאישור")
NOSUB_DIR = os.path.join(READY_DIR, "ללא-כתוביות")
# קובץ המצב והלוגים עברו לתיקייה מקומית שלא מסונכרנת לגוגל דרייב. עד אז הם ישבו ב-work\halacha-auto שבתיקיית הפרויקט (מסונכרנת),
# ו-GoogleDriveFS נעל את state-v2.json באמצע כתיבה (81 כשלי "Access is denied"). תיקיות העבודה של הסרטונים נשארו ב-WORK_ROOT.
STATE_DIR = state_dir("halacha-auto")
STATE_FILE = os.path.join(STATE_DIR, "state-v2.json")
LOG_FILE = os.path.join(STATE_DIR, "halacha-auto.log")
LOCK_FILE = os.path.join(STATE_DIR, "running.lock")
CSV_LOG = os.path.join(READY_DIR, "יומן-עיבוד-אוטומטי.csv")

# שרת הקבצים: לשם עולים הסרטון המלא והתצוגה, ומשם n8n מוריד אותם (server.* בהגדרות)
SSH_ALIAS = cfg("server.ssh_alias", "")
REMOTE_DIR = cfg("server.files_dir", "").rstrip("/")
PUBLIC_BASE = cfg("server.public_files_base_url", "").rstrip("/")
OPENSSH = r"C:\Windows\System32\OpenSSH"  # ה-ssh של ווינדוס (עובד עם ssh-agent של ווינדוס), לא של Git Bash

# n8n: כותרת האימות, שם המפתח בכספת, והכתובות (מההגדרות; אם הכתובת שמורה בכספת - שם הסוד שלה)
WEBHOOK_HEADER = cfg("n8n.headers.daily_clip", "X-Halacha-Key")
VAULT_KEY_NAME = secret_name("daily_clip_webhook_key", secret_name("n8n_webhook_token", ""))
VAULT_URL_NAME = secret_name("daily_clip_webhook_url", "")   # רק אם הכתובת המלאה שמורה בכספת ולא ב-n8n.webhooks.daily_clip_ready
WEBHOOK_URL_FILE = os.path.join(STATE_DIR, "webhook-url.txt")  # גיבוי מקומי לכתובת (אינה סוד)
USER_AGENT = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) {TASK_PREFIX}DailyClipAuto/1.0"

# תיקון תמלול בקלוד: דרך Claude Code שמותקן במחשב, לא דרך ה-API
CLAUDE_MODEL = cfg("claude.model", "opus")  # בתיקון האוטומטי וביישור תיקונים מהקבוצה
# קודם העותק בתיקיית הכלים (paths.tools_dir\claude-cli): התקנת npm מתוך אפליקציית קלוד (חבילת MSIX) נכתבת לתיקייה וירטואלית,
# ותהליך רגיל כמו המשימה המתוזמנת לא רואה אותה ("Claude Code לא נמצא").
CLAUDE_CLI = claude_cli()
# ה-exe ישירות (בלי cmd.exe): עטיפת ה-.cmd דרך shell שברה את הארגומנטים הארוכים בעברית (נבדק)
CLAUDE_FIX_DIR = CLAUDE_WORK_DIR  # ספריית עבודה ריקה: בלי CLAUDE.md של פרויקט, בלי קבצים
CLAUDE_TIMEOUT = 120
FIX_LESSONS_FILE = os.path.join(os.path.dirname(SCRIPTS), "transcript-lessons.txt")  # לקחים מצטברים מהמשתמש לתיקון התמלול
FIX_SEG_MAX_WORD_RATIO = 0.6   # הגנה לכל סגמנט בנפרד: סגמנט של 4+ מילים שיותר מ-60% ממילותיו הוחלפו = חשד לשכתוב, רק הוא מדולג (תיקונים תמיד מיושמים, אין דחייה גורפת)
FIX_SEG_MIN_WORDS_FOR_RATIO = 4
LEARN_SCRIPT = os.path.join(SCRIPTS, "learn_fixes.py")  # לומד תיקונים ידניים מאושרים לקובץ הלקחים 
# תור תיקונים מהקבוצה (אישור תמלול בשלבים): הנתיב נגזר מכתובת הקבלה
FIX_QUEUE_ENABLED = bool(cfg("daily_clip.fix_queue", True))   # דורש תור תיקונים בצד השרת
FIX_QUEUE_TIMEOUT = 30
FIX_QUEUE_PATH = "/fix-queue"
FIX_QUEUE_ACK_PATH = "/fix-queue/ack"
FIX_ALIGN_SYSTEM = (
    "חבר צוות כתב בקבוצת וואטסאפ תיקון לכתוביות של " + CONTENT_DAILY + " של " + SPEAKER_NAME + ". "
    "מקבלים את שורות הכתוביות הסופיות (ממוספרות, כמו שהצוות רואה אותן) ואת הודעת התיקון. "
    "ההודעה יכולה להיות בצורות: '2: מכוונות' (מספר שורה + המילה או הנוסח הנכון), 'מדרבל => מדרבן' (שגוי => נכון), "
    "שורה שלמה מתוקנת, או כמה תיקונים יחד. יש למצוא לכל תיקון את השורה ואת הקטע המדויק שצריך להחליף. "
    "old חייב להיות טקסט שמופיע מילה במילה בשורה (רצוי הקטע הקצר ביותר שמזהה את המקום, עם מילת הקשר אם המילה מופיעה פעמיים); "
    "new הוא הנוסח המתוקן של אותו קטע. אם ההודעה אינה תיקון (שאלה, שיחה, תודה, אמוג'י בלבד) או שאי אפשר לזהות מה לתקן: no_fix=true. "
    "לא ממציאים תיקונים שלא נכתבו. החזר JSON בלבד, בלי הסברים ובלי גדרות קוד: "
    '{"fixes": [{"line": <מספר>, "old": "<טקסט בשורה>", "new": "<הנוסח המתוקן>"}], "no_fix": false}'
)
FIX_SYSTEM = (
    "זה תמלול אוטומטי של " + CONTENT_DAILY + " בעברית של " + SPEAKER_NAME + ", מחולק לסגמנטים של כתוביות. "
    "תקן רק שגיאות תמלול ברורות: מילים שנשמעות דומה ויצאו שגויות (למשל \"תמל\" במקום \"אמה\", \"ארס\" במקום \"הרס\", "
    "\"עורבות\" במקום \"אורוות\"), מילים שבורות, שמות ומונחים תורניים (ש\"ס, פוסקים, שמות ספרים, שמות רבנים, שמות מקומות), "
    "ראשי תיבות ופסוקים, וגם שגיאות כתיב של מנוע התמלול (אות כפולה: \"ייראת\" => \"יראת\"; \"עליו בשלום\" => \"עליו השלום\"; "
    "\"מתאמצעים\" => \"מתאמצים\"; \"מדרבל\" => \"מדרבן\"). כל שגיאה כזו חייבת להיות מתוקנת, גם אם יש הרבה כאלה בסרטון קצר. "
    "אל תשנה ניסוח, סדר מילים, דקדוק, סגנון דיבור או תוכן. אל תוסיף ואל תמחק משפטים. "
    "שמור על מספר הסגמנטים ועל המזהים בדיוק. תעתיק של ביטוי לועזי נשאר באותיות עבריות כפי שנאמר, אלא אם זה ביטוי מוכר, ואז בכתיב המקובל. "
    "אם אינך בטוח, השאר כמו שהוא. החזר JSON בלבד: מערך של אובייקטים {\"id\": <מספר>, \"text\": \"<הטקסט המתוקן או המקורי>\"}, "
    "בלי הסברים ובלי גדרות קוד."
)

SUB_SIZE_HORIZONTAL = 0.09   # חלק מגובה הסרטון (1080p ≈ 97px). קטן מזה לא נקרא בטלפון
SUB_SIZE_VERTICAL = 0.07     # (1920 ≈ 134px)
SUB_MAX_CHARS_HORIZONTAL = 26
SUB_MAX_CHARS_VERTICAL = 16
FULL_CQ = 23  # nvenc cq 23 ≈ 6-9 מגה-ביט ל-1080p30 (יוטיוב מקודד מחדש, 8 מגה-ביט מספיק)
PREVIEW_TARGET_MB = 15.0
PREVIEW_MAX_MB = 16.0
VIDEO_EXT = r"(mp4|mov|m4v|mkv|webm|3gp|avi|MP4|MOV|M4V|MKV|WEBM|3GP|AVI)"  # ffmpeg ממיר הכל ל-H.264 mp4
TITLED_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4}) - (.+)\." + VIDEO_EXT + r"$")
PENDING_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4}) (\d{2})-(\d{2}) - ממתין לכותרת\." + VIDEO_EXT + r"$")
UPLOAD_MAX_ATTEMPTS = 5          # scp: ניסיונות ברווחים גדלים (5, 10, 20, 40, 80 דקות), ואז upload-failed סופי
NOTIFY_WAIT_AFTER_NOK = 1800     # POST שחזר ok:false בלי retry_after: להמתין 30 דקות
RENAME_RESEND = False            # שינוי שם בדרייב של סרטון שנמסר = שליחה מחדש כגרסה חדשה (כבוי כברירת מחדל: כשהשרת מטפל בכותרת חדשה, שליחה מכאן מכפילה את ההודעה)
WORK_RETENTION_DAYS = 14         # ניקוי תיקיות עבודה ישנות במחשב
_live_from = cfg("daily_clip.live_from_date", "")   # YYYY-MM-DD: התאריך שבו האפיק עלה לאוויר; ריק = בלי הגבלה
LIVE_FROM_DATE = datetime.date.fromisoformat(_live_from) if _live_from else datetime.date.min  # גם עם --live: סרטון מתאריך מוקדם יותר נשלח כבדיקה (לא יופץ), כי אולי כבר הופץ ידנית
PENDING_MARK = "ממתין לכותרת"
# יציבות
MAX_ATTEMPTS = 3                 # כשל בעריכה או במסירה מנוסה שוב (דרייב שנעלם לרגע, כרטיס מסך תפוס, רשת); רק אחרי 3 = failed סופי
RETRY_BACKOFF = 180              # שניות בין ניסיונות, כפול מספר הניסיון
UPLOAD_GIVEUP_HOURS = 48         # ההעלאה לשרת מנסה שוב ושוב עד 48 שעות (ויתור אחרי שעה ורבע היה מוקדם מדי: תקלות רשת נמשכות לפעמים יותר)
NO_TITLE_EXPIRE_HOURS = 12       # לא מחכים לכותרת יותר מ-12 שעות.
                                 # הפריט נסגר ותיקיית העבודה שלו נמחקת; כותרת שתגיע בכל זאת פותחת אותו מחדש (עריכה מההתחלה)
# בלם הצפה: האפיק היומי = סרטון אחד ביום. כשיש באותו תאריך יותר מ-FLOOD_MAX_PER_DAY סרטונים בתיקיית המקור (מישהו העלה בטעות
# הרבה קבצים), סרטון בלי כותרת לא נערך (מחכה לכותרת), והקבוצה מקבלת הודעה אחת לאותו יום. סרטון עם כותרת נערך ונמסר כרגיל.
# בלי הבלם: כל הקבצים נערכו, כל אחד הוציא הודעות סטטוס, והכותרת הוצמדה לקטע הלא נכון. --once עוקף את הבלם.
FLOOD_MAX_PER_DAY = int(cfg("daily_clip.flood_max_per_day", 2))
ANY_VIDEO_RE = re.compile(r"^(\d{2})\.(\d{2})\.(\d{4}) .*\." + VIDEO_EXT + r"$")
LOG_MAX_MB = 5                   # הלוג מתחלף כשהוא עובר את הגודל הזה (נשמר עותק אחד קודם)
VAULT_CACHE_FILE = os.path.join(SECRETS_DIR, "halacha-vault-cache.json")
VAULT_CACHE_TTL = 6 * 3600       # עותק מקומי של 3 הסודות של האפיק, בתיקיית הסודות (מחוץ לדרייב ולגיט)


# ---------- עזרים ----------
def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def save_state(state):
    """כתיבה אטומית (קובץ זמני ואז החלפה) + גיבוי של הגרסה הקודמת, כדי שקובץ המצב לא יישבר באמצע כתיבה."""
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
        f.flush(); os.fsync(f.fileno())
    # התיקייה מסונכרנת לגוגל דרייב, ו-GoogleDriveFS נועל את הקובץ לרגע (81 כשלי "Access is denied" בלוג). ניסיונות חוזרים קצרים.
    last = None
    for attempt in range(8):
        try:
            if os.path.exists(STATE_FILE):
                shutil.copy2(STATE_FILE, STATE_FILE + ".bak")
            os.replace(tmp, STATE_FILE)
            return
        except PermissionError as e:
            last = e
            time.sleep(0.5 * (attempt + 1))
    raise last


def load_state():
    """קורא את המצב; אם הקובץ שבור, עובר לגיבוי ושומר את השבור בצד (לא מתחילים מאפס, כדי לא לשלוח שוב פריטים שכבר נשלחו)."""
    for path in (STATE_FILE, STATE_FILE + ".bak"):
        if os.path.exists(path):
            try:
                st = load_json(path)
                if path != STATE_FILE:
                    log(f"קובץ המצב היה שבור; נטען מהגיבוי {os.path.basename(path)}")
                return st
            except Exception as e:
                bad = f"{STATE_FILE}.corrupt-{datetime.datetime.now():%Y%m%d-%H%M%S}"
                try:
                    shutil.copy2(path, bad)
                except OSError:
                    pass
                log(f"קובץ המצב {os.path.basename(path)} שבור ({str(e)[:80]}); עותק נשמר כ-{os.path.basename(bad)}")
    return {"files": {}, "items": {}}


def hebrew_date(d):
    try:
        from pyluach import dates
        return dates.GregorianDate(d.year, d.month, d.day).to_heb().hebrew_date_string()
    except Exception:
        return ""


def safe_filename(s):
    s = re.sub(r'[\\/:*?"<>|]', "-", s).strip().rstrip(".")
    return re.sub(r"\s+", " ", s)


def fingerprint(path, size):
    """גודל + SHA1 של 8MB הראשונים: לא משתנה כשהקובץ מקבל שם חדש בדרייב."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read(8 * 1024 * 1024))
    return f"{size}-{h.hexdigest()[:12]}"


def item_id(fp, d):
    return f"{d:%Y%m%d}-{hashlib.sha1(fp.encode()).hexdigest()[:6]}"


def parse_name(name):
    """מחזיר dict עם date, title (או None), ext; או None אם זה לא קובץ של המערכת."""
    m = TITLED_RE.match(name)
    if m and PENDING_MARK not in name:
        dd, mm, yyyy, title, ext = m.groups()
        try:
            return {"date": datetime.date(int(yyyy), int(mm), int(dd)), "title": title.strip(), "ext": ext.lower()}
        except ValueError:
            return None
    m = PENDING_RE.match(name)
    if m:
        dd, mm, yyyy, hh, mi, ext = m.groups()
        try:
            return {"date": datetime.date(int(yyyy), int(mm), int(dd)), "title": None, "ext": ext.lower(), "time": f"{hh}:{mi}"}
        except ValueError:
            return None
    return None


def scan_sources():
    """מחזיר (רשימת קבצים, האם תיקיית המקור נקראה בהצלחה). הדופק נכתב רק כשהיא נקראה."""
    items = []
    try:
        names = os.listdir(SRC_DIR)
    except OSError as e:
        log(f"תיקיית המקור לא נגישה: {SRC_DIR} ({e})")
        return items, False
    for name in names:
        info = parse_name(name)
        if not info:
            continue
        p = os.path.join(SRC_DIR, name)
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        items.append({"name": name, "path": p, "size": size, **info})
    return items, True


def videos_per_day():
    """כמה קובצי וידאו יש בתיקיית המקור לכל תאריך (לפי תחילת השם), כולל כפילויות כמו "ממתין לכותרת (1)" שהסריקה הרגילה לא מזהה."""
    counts = {}
    try:
        for name in os.listdir(SRC_DIR):
            m = ANY_VIDEO_RE.match(name)
            if m:
                key = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
                counts[key] = counts.get(key, 0) + 1
    except OSError:
        pass
    return counts


def output_name(title, d):
    return safe_filename(f"{title} - {FOLDERS['daily_clip']} - {d:%Y-%m-%d}") + ".mp4"


def run_step(args, label):
    log(f"  > {label}")
    r = subprocess.run([PY, "-I"] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        tail = (r.stderr or r.stdout)[-1500:]
        raise RuntimeError(f"{label} נכשל (קוד {r.returncode}): {tail}")
    return r.stdout


def csv_row(fields):
    """שורה ביומן המעקב שבדרייב. לעולם לא זורקת. היומן יושב בדרייב, ונעילה שלו (GoogleDriveFS, או קובץ פתוח באקסל)
    אחרי עריכה או שליחה מוצלחת הייתה מסמנת את הפריט כ"נכשל" ועוצרת את שאר הפריטים בריצה."""
    try:
        os.makedirs(READY_DIR, exist_ok=True)
        new = not os.path.exists(CSV_LOG)
        with open(CSV_LOG, "a", encoding="utf-8-sig", newline="") as f:
            if new:
                f.write("זמן,שלב,קובץ מקור,תוצר,מצב,משך (שניות),מלא MB,תצוגה MB,תיקוני תמלול,הערה\n")
            f.write(",".join('"' + str(x).replace('"', "'") + '"' for x in fields) + "\n")
    except Exception as e:  # noqa: BLE001
        log(f"  (שורה ביומן ה-CSV לא נכתבה: {str(e)[:100]}; ממשיכים)")


# ---------- כספת ----------
_vault_cache = None


def vault_secret(key_name, required=True):
    """קורא סוד מהכספת. הערך נשאר במשתנה, לא מודפס ולא נכתב. הרשימה נקראת פעם אחת לריצה."""
    global _vault_cache
    if not key_name:
        if required:
            raise RuntimeError("שם הסוד לא הוגדר בקובץ ההגדרות (secrets.names.daily_clip_webhook_key או n8n_webhook_token)")
        return None
    if _vault_cache is None:
        # עד היום כל ריצה (720 ביום) משכה את כל הכספת, וכשהכספת לא ענתה נפלו יחד הסטטוסים, השליחה והתיקונים.
        # עכשיו: עותק מקומי של 3 הסודות של האפיק, תקף 6 שעות; כשהכספת לא עונה משתמשים בעותק גם אם הוא ישן.
        keys = tuple(k for k in (VAULT_KEY_NAME, VAULT_URL_NAME, VAULT_STATUS_URL) if k)
        cached = None
        try:
            if os.path.exists(VAULT_CACHE_FILE):
                cached = json.load(open(VAULT_CACHE_FILE, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            cached = None
        if cached and time.time() - cached.get("at", 0) < VAULT_CACHE_TTL and cached.get("secrets", {}).get(VAULT_KEY_NAME):
            _vault_cache = cached["secrets"]
        else:
            try:
                if not (os.path.exists(BWS) and os.path.exists(BWS_TOKEN_FILE)):
                    raise RuntimeError("הכספת לא זמינה במחשב (bws או קובץ האסימון חסרים)")
                env = dict(os.environ)
                env["BWS_ACCESS_TOKEN"] = open(BWS_TOKEN_FILE, encoding="utf-8").read().strip()
                r = subprocess.run([BWS, "secret", "list", "-o", "json"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", env=env, timeout=60)
                if r.returncode != 0:
                    raise RuntimeError("קריאה מהכספת נכשלה (לא מדפיסים את הפלט)")
                live = {s.get("key"): s.get("value") for s in json.loads(r.stdout)}
                _vault_cache = {k: live.get(k) for k in keys}
                try:
                    tmp = VAULT_CACHE_FILE + ".tmp"
                    json.dump({"at": time.time(), "secrets": _vault_cache}, open(tmp, "w", encoding="utf-8"))
                    os.replace(tmp, VAULT_CACHE_FILE)
                except Exception:  # noqa: BLE001
                    pass
            except Exception as e:  # noqa: BLE001
                if cached and cached.get("secrets", {}).get(VAULT_KEY_NAME):
                    log(f"  הכספת לא זמינה ({str(e)[:80]}); משתמשים בעותק המקומי מלפני {(time.time() - cached.get('at', 0)) / 3600:.1f} שעות")
                    _vault_cache = cached["secrets"]
                else:
                    raise
    v = _vault_cache.get(key_name)
    if not v and required:
        raise RuntimeError(f"הסוד {key_name} לא נמצא בכספת")
    return v


# ---------- תיקון תמלול בקלוד ----------
def _segment_words(words, seg):
    return [w for w in words if w["start"] >= seg["start"] - 0.01 and w["end"] <= seg["end"] + 0.01]


def _word_fixes(old_tokens, new_tokens):
    """הבדל בין שני רצפי מילים → שורות 'שגוי => נכון' מינימליות (שני הצדדים לא ריקים), כדי לשמור את זמני המילים."""
    import difflib
    out = []
    if not old_tokens:
        return out
    sm = difflib.SequenceMatcher(a=old_tokens, b=new_tokens, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        # עוגן של מילת הקשר אחת מכל צד: apply_fixes מחליף כל מופע של הביטוי, ובלי עוגן תיקון כמו "תמל => אמה על"
        # היה נדבק גם למופע השני של "תמל" באותו משפט (מילה שחוזרת פעמיים באותו משפט)
        li, ri = max(i1 - 1, 0), min(i2 + 1, len(old_tokens))
        left = old_tokens[li:ri]
        right = old_tokens[li:i1] + new_tokens[j1:j2] + old_tokens[i2:ri]
        if left and right and left != right:
            out.append((" ".join(left), " ".join(right)))
    return out


def fix_transcript_with_claude(tr_json, work):
    """תיקון אוטומטי של התמלול לפני הכתוביות (דלוק כברירת מחדל).
    שולחים רק טקסט (סגמנטים עם מזהה וזמנים), מקבלים אותם מזהים עם טקסט מתוקן, והופכים להבדלים ברמת מילה.
    בלמים: JSON לא תקין / מספר סגמנטים שונה / מעל 25% סגמנטים שונו = נשארים עם המקורי.
    מחזיר (נתיב json לשימוש, דוח טקסטואלי, מספר תיקוני מילים)."""
    t = load_json(tr_json)
    segs = t["segments"]
    req_items = [{"id": i, "start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"]} for i, s in enumerate(segs)]
    if not CLAUDE_CLI or not os.path.exists(CLAUDE_CLI):
        raise RuntimeError("Claude Code (claude) לא נמצא במחשב")
    os.makedirs(CLAUDE_FIX_DIR, exist_ok=True)
    # לקחים מצטברים מהמשתמש (video-pipeline\transcript-lessons.txt): נכנסים להוראת המערכת, כדי שהשגיאות שתוקנו ידנית לא יחזרו
    system = FIX_SYSTEM
    if os.path.exists(FIX_LESSONS_FILE):
        lessons = [l.strip() for l in open(FIX_LESSONS_FILE, encoding="utf-8") if l.strip() and not l.startswith("#")]
        if lessons:
            system += "\n\nלקחים מתיקונים קודמים של הצוות (לפעול לפיהם):\n" + "\n".join(lessons)
    prompt = "הסגמנטים:\n" + json.dumps(req_items, ensure_ascii=False)
    t0 = time.time()
    # מריצים את Claude בתיקייה נקייה ועם --setting-sources project, כדי שהגדרות הפרויקט והמשתמש לא ישפיעו על הפלט.
    # (--bare מנתק את ההתחברות ולכן לא בשימוש.) --tools "": בלי כלים. הוראת המערכת ב---system-prompt.
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", CLAUDE_MODEL, "--output-format", "json", "--max-turns", "1",
                        "--tools", "", "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=CLAUDE_FIX_DIR, timeout=CLAUDE_TIMEOUT, shell=CLAUDE_CLI.lower().endswith(".cmd"))
    elapsed = round(time.time() - t0, 1)
    if r.returncode != 0:
        raise RuntimeError(f"claude -p נכשל (קוד {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    try:
        out = json.loads(r.stdout)
    except Exception:
        raise RuntimeError("הפלט של claude -p אינו JSON: " + r.stdout[:200])
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    answer = str(out.get("result", "")).strip()
    answer = re.sub(r"^```(?:json)?\s*|\s*```$", "", answer, flags=re.S).strip()
    # המודל מוסיף לפעמים שורת הסבר אחרי ה-JSON: לוקחים רק את המערך הראשון
    m = re.search(r"\[.*\]", answer, flags=re.S)
    if m:
        answer = m.group(0)
    report = [f"תיקון תמלול אוטומטי (Claude Code, מודל {CLAUDE_MODEL}), {datetime.datetime.now():%d.%m.%Y %H:%M}",
              f"סגמנטים: {len(segs)} | זמן הקריאה: {elapsed} שניות | סבבים: {out.get('num_turns', '?')}"]
    try:
        fixed_items = json.loads(answer)
        assert isinstance(fixed_items, list) and len(fixed_items) == len(segs)
        by_id = {int(x["id"]): str(x["text"]).strip() for x in fixed_items}
        assert sorted(by_id) == list(range(len(segs)))
    except Exception as e:
        report.append(f"תיקון לא בוצע: התשובה לא תקינה ({e}); נשארים עם התמלול המקורי")
        log("  " + report[-1])
        return tr_json, "\n".join(report), 0
    changed = [(i, segs[i]["text"].strip(), by_id[i]) for i in range(len(segs)) if by_id[i] != segs[i]["text"].strip()]
    # הגנה מפני שכתוב, לכל סגמנט בנפרד. דחייה גורפת של כל התיקון (כשיותר מ-25% מהסגמנטים השתנו) נוסתה ונפסלה:
    # היא זרקה תיקונים נכונים בסרטון קצר. לכן רק סגמנט שרובו הוחלף מדולג.
    import difflib
    # ההגנה נמדדת גם לפי דמיון אותיות (claude_fix.rewrite_suspect). עד היום סגמנט שרוב מילותיו הוחלפו נזרק תמיד,
    # ולכן פסוק מעוות שתוקן נכון ("על יעזבנו ועל יצשינו" → "אל יעזבנו ואל יטשנו") נשאר שגוי בכתוביות.
    from claude_fix import rewrite_suspect
    kept, skipped = [], []
    for i, o, n in changed:
        suspect, ratio, _char_sim = rewrite_suspect(o, n)
        if suspect:
            skipped.append((i, o, n, ratio))
        else:
            kept.append((i, o, n))
    for i, o, n, ratio in skipped:
        report.append(f"  [{i}] דולג (חשד לשכתוב, {int(ratio*100)}% מהמילים הוחלפו): {o}\n      → {n}")
        log(f"  סגמנט {i} דולג: {int(ratio*100)}% מהמילים הוחלפו (חשד לשכתוב)")
    changed = kept
    fixes = []
    for i, o, n in changed:
        old_tokens = [w["text"] for w in _segment_words(t["words"], segs[i])] or o.split()
        fixes += _word_fixes(old_tokens, n.split())
    seen, uniq = set(), []
    for l, r in fixes:
        if (l, r) not in seen and l != r:
            seen.add((l, r)); uniq.append((l, r))
    report.append(f"סגמנטים שתוקנו: {len(changed)} | תיקוני מילים: {len(uniq)}")
    for l, r in uniq:
        report.append(f"  {l}  →  {r}")
    log(f"  תיקון תמלול (Claude): {len(changed)} סגמנטים, {len(uniq)} תיקוני מילים" + (": " + "; ".join(f"{l}→{r}" for l, r in uniq[:5]) if uniq else ""))
    if not uniq:
        return tr_json, "\n".join(report), 0
    fixes_path = os.path.join(work, "fixes.txt")
    open(fixes_path, "w", encoding="utf-8").write("\n".join(f"{l} => {r}" for l, r in uniq) + "\n")
    fixed = os.path.join(work, "source.transcript.fixed.json")
    run_step([os.path.join(SCRIPTS, "apply_fixes.py"), tr_json, fixes_path, "--out", fixed], "החלת התיקונים על התמלול")
    ft = load_json(fixed)
    with open(fixed.replace(".json", ".txt"), "w", encoding="utf-8") as f:
        for s in ft["segments"]:
            f.write(f"[{int(s['start'])//60:02d}:{int(s['start'])%60:02d}] {s['text']}\n")
    return fixed, "\n".join(report), len(uniq)


# ---------- עיבוד ----------
def make_preview(src, out, duration):
    """תצוגה לוואטסאפ: אורך מלא, H.264 main, AAC, ≤16MB. 720p כשמספיק, 480p כשלא, ורק אם גם זה לא נכנס: 90 שניות ראשונות."""
    audio_kbps = 96
    attempts = []
    for height in (720, 480):
        video_kbps = int(PREVIEW_TARGET_MB * 8 * 1024 / max(duration, 1)) - audio_kbps
        if video_kbps >= (700 if height == 720 else 350):
            attempts.append((height, video_kbps, None))
    attempts.append((480, 500, 90.0))
    for height, vk, clip in attempts:
        cmd = [FFMPEG, "-y", "-v", "error", "-i", src]
        if clip:
            cmd += ["-t", str(clip)]
        cmd += ["-vf", f"scale=-2:{height}", "-c:v", "libx264", "-profile:v", "main", "-level", "4.0",
                "-preset", "medium", "-b:v", f"{vk}k", "-maxrate", f"{int(vk*1.3)}k", "-bufsize", f"{vk*2}k",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ac", "2",
                "-movflags", "+faststart", out]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("יצירת התצוגה נכשלה: " + r.stderr[-800:])
        mb = os.path.getsize(out) / (1024 * 1024)
        log(f"  תצוגה {height}p @ {vk}k{' (90 שניות)' if clip else ''}: {mb:.1f}MB")
        if mb <= PREVIEW_MAX_MB:
            return {"height": height, "truncated": bool(clip), "sizeMB": round(mb, 1)}
    raise RuntimeError("התצוגה לא נכנסה ל-16MB גם אחרי קיצוץ")


def final_transcript_json(work):
    """התמלול הסופי שבו נעשו הכתוביות בתיקיית עבודה: הקובץ המאוחר ביותר מבין manual / fixed / raw."""
    cands = [os.path.join(work, n) for n in ("source.transcript.manual.json", "source.transcript.fixed.json", "source.transcript.json")]
    cands = [c for c in cands if os.path.exists(c)]
    if not cands:
        return None
    return max(cands, key=os.path.getmtime)


def edit(rec, it, fix_transcript, source_tag="test-video-dept", extra_fixes=None, base_transcript=None, partial_ok=False):
    """שלב העיבוד: מהקובץ (עם או בלי כותרת) לתוצרים בתיקיית העבודה. לא נוגע בדרייב חוץ מהעתקת המקור."""
    work = rec["work"]
    os.makedirs(work, exist_ok=True)
    log(f"מעבד: {it['name']} (id {rec['id']})")
    send_status("edit_started", it["name"], rec["id"], source_tag, title=it.get("title") or "")
    t0 = time.time()
    src = os.path.join(work, "source." + it["ext"])
    if not os.path.exists(src) or os.path.getsize(src) != it["size"]:
        log("  > העתקה מהדרייב לתיקיית העבודה")
        shutil.copy2(it["path"], src)

    tr_json = os.path.join(work, "source.transcript.json")
    tr_txt = os.path.join(work, "source.transcript.txt")
    fix_report, fix_count = "", 0
    if base_transcript and os.path.exists(base_transcript):
        # גרסה מתוקנת מהקבוצה : מתחילים מהתמלול הסופי של הגרסה שבקבוצה (כולל כל התיקונים שכבר אושרו),
        # בלי תמלול חדש ובלי תיקון אוטומטי, כדי שהתיקון של הצוות יתווסף ולא יחליף.
        shutil.copy2(base_transcript, tr_json)
        bt = load_json(tr_json)
        with open(tr_txt, "w", encoding="utf-8") as f:
            for sg in bt["segments"]:
                f.write(f"[{int(sg['start'])//60:02d}:{int(sg['start'])%60:02d}] {sg['text']}\n")
        fix_transcript = False
        fix_report = f"בסיס: התמלול הסופי של הגרסה הקודמת ({os.path.basename(os.path.dirname(base_transcript))})"
        log("  > תמלול: נלקח מהגרסה הקודמת (תיקון מהקבוצה)")
    else:
        run_step([os.path.join(SCRIPTS, "transcribe.py"), src, "--out", os.path.join(work, "source.transcript")], "תמלול")
    if extra_fixes and os.path.exists(extra_fixes):
        # תיקונים ידניים (שורות "שגוי => נכון") שהמשתמש אישר, מוחלים אחרי התיקון האוטומטי
        fixed2 = os.path.join(work, "source.transcript.manual.json")
        out_af = run_step([os.path.join(SCRIPTS, "apply_fixes.py"), tr_json, extra_fixes, "--out", fixed2], "תיקונים ידניים")
        # apply_fixes מחזיר קוד 2 כשאף תיקון לא נתפס (run_step זורק), ומדפיס "לא נמצא בתמלול: ..." לכל תיקון שלא נמצא.
        # תיקון שלא נמצא = שגיאה (לא שולחים "גרסה מתוקנת" שבה התיקון חסר); עד היום זה עבר בשקט והסרטון יצא בלי התיקון.
        af_lines = [l.strip() for l in (out_af or "").splitlines() if l.strip()]
        for l in af_lines:
            log("    " + l[:200])
        missing = [l for l in af_lines if l.startswith("לא נמצא בתמלול")]
        if missing and not partial_ok:
            raise RuntimeError("תיקונים ידניים: " + " ; ".join(missing)[:400])
        if missing:
            # תיקון מהקבוצה: מה שנמצא מוחל, ומה שלא נמצא מדווח (עד היום ביטוי אחד שלא נמצא הפיל את כל הגרסה)
            rec["_missedFixes"] = [m.replace("לא נמצא בתמלול: ", "").strip() for m in missing]
        tr_json = fixed2
        ft = load_json(fixed2)
        tr_txt = fixed2.replace(".json", ".txt")
        with open(tr_txt, "w", encoding="utf-8") as f:
            for s in ft["segments"]:
                f.write(f"[{int(s['start'])//60:02d}:{int(s['start'])%60:02d}] {s['text']}\n")
        lines = [l.strip() for l in open(extra_fixes, encoding="utf-8") if "=>" in l]
        fix_report += ("\n" if fix_report else "") + "תיקונים ידניים (אושרו על ידי המשתמש):\n" + "\n".join("  " + l for l in lines)
        fix_count += len(lines)
        # למידה: כל תיקון ידני מאושר נכנס לקובץ הלקחים, ומשם להוראת המערכת של התיקון האוטומטי בסרטונים הבאים
        if DRY_RUN:
            log("  למידה: מדולגת ב-dry-run")
        else:
            try:
                r = subprocess.run([sys.executable, LEARN_SCRIPT, extra_fixes, "--title", it.get("title") or it["name"]],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
                log("  למידה: " + (r.stdout or r.stderr).strip().replace(chr(10), " | ")[:300])
            except Exception as e:
                log(f"  למידה מהתיקונים הידניים נכשלה (לא עוצר): {e}")
    if fix_transcript:
        # ניסיון שני לפני שמוותרים, וכשהתיקון לא רץ הקבוצה יודעת (עד היום זה נראה כמו "0 תיקונים, הכל תקין")
        fix_err = ""
        for _attempt in range(2):
            try:
                tr_json2, rep, n = fix_transcript_with_claude(tr_json, work)
                if "תיקון לא בוצע" in rep:
                    fix_err = rep.splitlines()[-1][:200]; continue
                tr_json = tr_json2
                fix_report = (fix_report + "\n" + rep) if fix_report else rep
                fix_count += n
                if n:
                    tr_txt = tr_json.replace(".json", ".txt")
                fix_err = ""
                break
            except Exception as e:
                fix_err = str(e)[:200]
        if fix_err:
            fix_report = (fix_report + "\n" if fix_report else "") + f"תיקון לא בוצע: {fix_err}"
            log(f"  תיקון התמלול דרך Claude נכשל פעמיים, ממשיכים עם התמלול הגולמי: {fix_err}")
            rec["transcriptFixFailed"] = True
            if not rec.get("revisionNote"):
                rec["revisionNote"] = "שימו לב: התיקון האוטומטי של התמלול לא רץ בסרטון הזה. כדאי לעבור על הכתוביות לפני 👍."
        else:
            rec.pop("transcriptFixFailed", None)
    if fix_transcript or extra_fixes:
        open(os.path.join(work, "תיקוני-תמלול.txt"), "w", encoding="utf-8").write(fix_report + "\n")

    trim = os.path.join(work, "1-trim.mp4")
    run_step([os.path.join(SCRIPTS, "trim_ends.py"), src, tr_json, trim, "--pad", "0.25"], "חיתוך קצוות")
    trim_tr = os.path.join(work, "1-trim.transcript.json")
    audio = os.path.join(work, "2-audio.mp4")
    run_step([os.path.join(SCRIPTS, "audio_clean.py"), trim, audio], "ניקוי שמע ועוצמה אחידה")
    info = probe(audio)
    ass = os.path.join(work, "captions.ass")
    # גודל הכתוביות: 34px ו-6.5% מהגובה נוסו ויצאו קטנים מדי בטלפון → אופקי 9% מהגובה (1080p ≈ 97px),
    # אנכי 7% (1920 ≈ 134px); שורה קצרה (26/16 תווים); קו מתאר עבה. ראו גם הסקיל daily-clip-edit.
    vertical = info["height"] > info["width"]
    sub_size = int(info["height"] * (SUB_SIZE_VERTICAL if vertical else SUB_SIZE_HORIZONTAL))
    run_step([os.path.join(SCRIPTS, "captions.py"), trim_tr, "--style", "lines", "--w", str(info["width"]),
              "--h", str(info["height"]), "--font", "Heebo", "--size", str(sub_size), "--outline", str(max(5, sub_size // 10)),
              "--max-chars", str(SUB_MAX_CHARS_VERTICAL if vertical else SUB_MAX_CHARS_HORIZONTAL), "--out", ass], f"כתוביות ({sub_size}px)")
    full = os.path.join(work, "full.mp4")
    run_step([os.path.join(SCRIPTS, "render.py"), audio, full, "--ass", ass, "--cq", str(FULL_CQ)], "רינדור עם כתוביות (H.264)")
    nosub = os.path.join(work, "nosub.mp4")
    run_step([os.path.join(SCRIPTS, "render.py"), audio, nosub, "--cq", str(FULL_CQ)], "רינדור ללא כתוביות (H.264)")
    preview = os.path.join(work, "preview.mp4")
    pv = make_preview(full, preview, info["duration"])

    transcript = open(tr_txt, encoding="utf-8").read().strip() if os.path.exists(tr_txt) else ""
    rec.update({
        "status": "processed", "processedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "durationSec": round(info["duration"]), "fullSizeMB": round(os.path.getsize(full) / (1024 * 1024), 1),
        "previewSizeMB": pv["sizeMB"], "previewTruncated": pv["truncated"], "transcriptFixes": fix_count,
        "transcript": transcript, "editSeconds": round(time.time() - t0),
    })
    log(f"  העיבוד הסתיים ב-{rec['editSeconds']} שניות; מלא {rec['fullSizeMB']}MB, תצוגה {pv['sizeMB']}MB")
    send_status("edit_done", it["name"], rec["id"], source_tag, title=it.get("title") or rec.get("title") or "")
    csv_row([rec["processedAt"], "עיבוד", it["name"], "", "עובד" + (" (ממתין לכותרת)" if not it["title"] else ""),
             rec["durationSec"], rec["fullSizeMB"], pv["sizeMB"], fix_count, f"{rec['editSeconds']} שניות"])


# ---------- מסירה ----------
def copy_to_drive(src, dst_dir, name):
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, name)
    shutil.copy2(src, dst)
    return dst


def ssh_cmd(exe):
    p = os.path.join(OPENSSH, exe + ".exe")
    return p if os.path.exists(p) else exe


def upload(local, remote_name, subdir=""):
    if not (SSH_ALIAS and REMOTE_DIR and PUBLIC_BASE):
        raise RuntimeError("חסרות הגדרות שרת הקבצים (server.ssh_alias / server.files_dir / server.public_files_base_url)")
    remote = f"{REMOTE_DIR}/{subdir + '/' if subdir else ''}{remote_name}"
    r = subprocess.run([ssh_cmd("scp"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", local, f"{SSH_ALIAS}:{remote}"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise RuntimeError("scp נכשל: " + (r.stderr or r.stdout)[-500:])
    # scp יוצר את הקובץ כבר כ-644 (umask של root בשרת). chmod נפרד ב-ssh עלול להיתקע מתוך משימה מתוזמנת (מחכה ל-stdin),
    # ולכן הוא עכשיו best-effort: ssh עם -n (בלי stdin), ConnectTimeout, timeout קצר, וכשל בו לא מכשיל את ההעלאה.
    try:
        subprocess.run([ssh_cmd("ssh"), "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", SSH_ALIAS, f"chmod 644 '{remote}'"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, stdin=subprocess.DEVNULL)
    except Exception as e:
        log(f"  chmod בשרת לא הושלם ({str(e)[:80]}); הקובץ כבר 644 מה-scp, ממשיכים")
    return f"{PUBLIC_BASE}/{subdir + '/' if subdir else ''}{remote_name}"


HEARTBEAT_REMOTE = f"{REMOTE_DIR}/.heartbeat"  # דופק: כל ריצה מתוזמנת כותבת חותמת זמן; הניטור בשרת מתריע כשהיא ישנה


def heartbeat(failed_count=0):
    if not (SSH_ALIAS and REMOTE_DIR):
        return
    """חותמת זמן בשרת בסוף ריצה מתוזמנת שבה תיקיית המקור נקראה. שורה 1: זמן UTC; שורה 2: failed=<מספר פריטים כושלים>.
    כשל כאן לא עוצר כלום (ההתראה על היעדר דופק היא בשרת)."""
    try:
        r = subprocess.run([ssh_cmd("ssh"), "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", SSH_ALIAS,
                            f"printf '%s\\nfailed={int(failed_count)}\\n' \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\" > {HEARTBEAT_REMOTE} && chmod 644 {HEARTBEAT_REMOTE}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            log("דופק לשרת נכשל: " + (r.stderr or r.stdout)[-200:])
    except Exception as e:
        log(f"דופק לשרת נכשל: {e}")


def read_webhook_url():
    u = cfg("n8n.webhooks.daily_clip_ready", "")
    if u:
        return u.strip()
    try:
        u = vault_secret(VAULT_URL_NAME, required=False)
        if u:
            return u.strip()
    except Exception as e:
        log(f"  כתובת הוובהוק לא נקראה מהכספת ({e}); מנסים קובץ מקומי")
    if os.path.exists(WEBHOOK_URL_FILE):
        u = open(WEBHOOK_URL_FILE, encoding="utf-8").read().strip()
        return u or None
    return None


VAULT_STATUS_URL = secret_name("daily_clip_status_url", "")  # כניסת הודעות הסטטוס לקבוצת האפיק, רק אם הכתובת שמורה בכספת ולא ב-n8n.webhooks.daily_clip_status
STATUS_TIMEOUT = 10


DRY_RUN = False  # נקבע ב-main לפי --dry-run; הודעות הסטטוס מסומנות dry 


def send_status(stage, file_name, item_key, source_tag, title="", detail="", dry=False):
    """הודעת סטטוס לקבוצת הוואטסאפ של האפיק דרך n8n ("התקבל קובץ, העריכה החלה, הסתיימה, שולח לאישור").
    stage: edit_started / edit_done / sending_for_approval / failed. לעולם לא עוצרת את העיבוד: timeout 10 שניות, כשל = שורה ביומן בלבד,
    בלי ניסיונות חוזרים (הדדופ לפי itemKey+stage הוא בשרת; בשבת/חג השרת לא שולח). מחזירה את גוף התשובה או None."""
    dry = dry or DRY_RUN
    try:
        url = cfg("n8n.webhooks.daily_clip_status", "") or vault_secret(VAULT_STATUS_URL, required=False)
        if not url:
            log(f"  סטטוס {stage}: אין כתובת (לא בהגדרות ולא בכספת), מדלגים")
            return None
        key = vault_secret(VAULT_KEY_NAME)
        body = {"stage": stage, "fileName": file_name, "title": title or "", "itemKey": item_key, "source": source_tag}
        if detail:
            body["detail"] = detail[:300]
        if dry:
            body["dry"] = True
        req = urllib.request.Request(url.strip(), data=json.dumps(body, ensure_ascii=False).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8", WEBHOOK_HEADER: key,
                                              "User-Agent": USER_AGENT,
                                              "Accept": "application/json"})
        key = None
        try:
            with urllib.request.urlopen(req, timeout=STATUS_TIMEOUT) as resp:
                out = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            out = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:150]}"
        log(f"  סטטוס {stage}{' (dry)' if dry else ''}: {out[:160]}")
        return out
    except Exception as e:
        log(f"  סטטוס {stage} לא נשלח ({str(e)[:120]}); ממשיכים")
        return None


def post_ready(payload):
    url = read_webhook_url()
    if not url:
        raise RuntimeError("אין עדיין כתובת וובהוק (לא בכספת ולא בקובץ); צריך למלא את n8n.webhooks.daily_clip_ready בהגדרות")
    key = vault_secret(VAULT_KEY_NAME)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    # Cloudflare לפני n8n עלול לחסום User-Agent של פייתון (403, error code 1010). UA של דפדפן פותר.
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8", WEBHOOK_HEADER: key,
                                          "User-Agent": USER_AGENT,
                                          "Accept": "application/json"})
    key = None
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def build_payload(rec, titled_name, source_tag):
    d = datetime.date.fromisoformat(rec["date"])
    return {
        "requestId": "",  # לא זמין במחשב; n8n משלים מהגיליון לפי sourceFileName (עמודה F → K)
        "sourceFileName": titled_name,
        "originalFileName": rec["firstName"],
        "title": rec["title"],
        "date": f"{d:%d.%m.%Y}",
        "hebrewDate": hebrew_date(d),
        "sentBy": "",  # n8n משלים מהגיליון (עמודה H)
        "fullUrl": f"{PUBLIC_BASE}/{rec['id']}-full.mp4",
        "previewUrl": f"{PUBLIC_BASE}/preview/{rec['id']}-preview.mp4",
        "previewTruncated": rec.get("previewTruncated", False),
        "durationSec": rec.get("durationSec"),
        "fullSizeMB": rec.get("fullSizeMB"),
        "previewSizeMB": rec.get("previewSizeMB"),
        "transcript": rec.get("transcript", ""),  # אחרי תיקון אוטומטי, אם רץ
        "transcriptFixes": rec.get("transcriptFixes", 0),
        "sourceDriveFile": "",
        "outputDriveName": output_name(rec["title"], d),
        "producedAt": rec.get("processedAt"),
        "source": source_tag,
        "revisionNote": rec.get("revisionNote", ""),  # הסבר קצר למה יש גרסה חדשה (מוצג בקבוצה; ריק בגרסה ראשונה)
        **({"fixSource": "group", "appliedFixes": rec["groupFix"].get("appliedFixes", []),
            "humanFixes": rec["groupFix"].get("humanFixes", 0), "fixRequestId": rec["groupFix"].get("requestIds", [None])[0],
            "fixRequestIds": rec["groupFix"].get("requestIds", [])} if rec.get("groupFix") else {}),
    }


# ---------- תור תיקונים מהקבוצה ----------
def fix_queue_call(path, body=None):
    """GET/POST לתור התיקונים בשרת (אותה כותרת ומפתח כמו הקבלה). מחזיר (status, json או None)."""
    base = read_webhook_url()
    if not base:
        raise RuntimeError("אין כתובת קבלה (לא בכספת ולא בקובץ)")
    url = base.rstrip("/") + path
    key = vault_secret(VAULT_KEY_NAME)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json; charset=utf-8", WEBHOOK_HEADER: key,
                                          "User-Agent": USER_AGENT,
                                          "Accept": "application/json"})
    key = None
    try:
        with urllib.request.urlopen(req, timeout=FIX_QUEUE_TIMEOUT) as resp:
            status, out = resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, out = e.code, e.read().decode("utf-8", "replace")
    try:
        j = json.loads(out)
    except Exception:
        j = None
    return status, j if j is not None else out[:200]


def fix_queue_ack(req_id, status, dry_run, **extra):
    body = {"id": req_id, "status": status, **{k: v for k, v in extra.items() if v is not None}}
    if dry_run:
        log(f"  [dry-run] ack {status} לבקשה {req_id}: {json.dumps({k: v for k, v in body.items() if k != 'id'}, ensure_ascii=False)[:200]}")
        return True
    try:
        st, j = fix_queue_call(FIX_QUEUE_ACK_PATH, body)
        ok = st == 200 and isinstance(j, dict) and j.get("ok") is True
        log(f"  ack {status} לבקשה {req_id}: {st} {json.dumps(j, ensure_ascii=False)[:120] if isinstance(j, dict) else j}")
        return ok
    except Exception as e:
        log(f"  ack {status} לבקשה {req_id} נכשל: {str(e)[:150]}")
        return False


def transcript_lines(text):
    """שורות התמלול כמו שהצוות רואה אותן בקבוצה: בלי [mm:ss], ממוספרות מ-1."""
    lines = []
    for ln in (text or "").splitlines():
        ln = re.sub(r"^\[\d{2}:\d{2}\]\s*", "", ln).strip()
        if ln:
            lines.append(ln)
    return lines


_BIDI = "‎‏‪‫‬‭‮⁦⁧⁨⁩"
_PUNCT = ',.;:!?()[]' + '"' + "'" + '«»־-' + _BIDI


def _toks(s):
    return [t.strip(_PUNCT) for t in str(s).split() if t.strip(_PUNCT)]


def _count_occ(lines, toks):
    n = 0
    for l in lines:
        lt = _toks(l)
        n += sum(1 for i in range(len(lt) - len(toks) + 1) if lt[i:i + len(toks)] == toks)
    return n


def anchor_group_fix(lines, ln, old, new):
    """apply_fixes מחליף כל מופע של הביטוי בתמלול, ולכן תיקון לשורה אחת ("אמר לחבר => החבר") היה נדבק גם לשורה אחרת
    ("אמר לחבר שלו, בוא"). כשהביטוי מופיע ביותר ממקום אחד מוסיפים מילות הקשר מהשורה שצוינה (קודם אחרי, ואז לפני)
    עד שהוא ייחודי; אותן מילים נוספות גם לצד הנכון. ההשוואה מתעלמת מפיסוק ומתווי כיווניות, כמו apply_fixes."""
    ot, nt = _toks(old), _toks(new)
    if not ot or not (1 <= ln <= len(lines)) or _count_occ(lines, ot) <= 1:
        return old, new
    lt = _toks(lines[ln - 1])
    pos = next((i for i in range(len(lt) - len(ot) + 1) if lt[i:i + len(ot)] == ot), None)
    if pos is None:
        return old, new
    s0, e0 = pos, pos + len(ot)
    while _count_occ(lines, lt[s0:e0]) > 1 and (e0 < len(lt) or s0 > 0):
        if e0 < len(lt):
            e0 += 1
        else:
            s0 -= 1
    return " ".join(lt[s0:e0]), " ".join(lt[s0:pos] + nt + lt[pos + len(ot):e0])


def align_group_fix(lines, messages, work):
    """Claude מיישר את הודעות התיקון של הצוות לשורות הכתוביות → רשימת זוגות (old, new). (old חייב להופיע בשורה.)"""
    if not CLAUDE_CLI or not os.path.exists(CLAUDE_CLI):
        raise RuntimeError("Claude Code (claude) לא נמצא במחשב")
    os.makedirs(CLAUDE_FIX_DIR, exist_ok=True)
    numbered = "\n".join(f"{i+1}. {ln}" for i, ln in enumerate(lines))
    msgs = "\n".join(f"- {m}" for m in messages)
    prompt = f"שורות הכתוביות:\n{numbered}\n\nהודעות התיקון מהקבוצה:\n{msgs}"
    t0 = time.time()
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", CLAUDE_MODEL, "--output-format", "json", "--max-turns", "1",
                        "--tools", "", "--no-session-persistence", "--setting-sources", "project", "--system-prompt", FIX_ALIGN_SYSTEM],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=CLAUDE_FIX_DIR, timeout=CLAUDE_TIMEOUT, shell=CLAUDE_CLI.lower().endswith(".cmd"))
    if r.returncode != 0:
        raise RuntimeError(f"claude -p נכשל (קוד {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    answer = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(out.get("result", "")).strip(), flags=re.S).strip()
    m = re.search(r"\{.*\}", answer, flags=re.S)
    parsed = json.loads(m.group(0) if m else answer)
    open(os.path.join(work, "group-fix-claude.json"), "w", encoding="utf-8").write(json.dumps(
        {"prompt": prompt, "answer": parsed, "seconds": round(time.time() - t0, 1), "model": CLAUDE_MODEL}, ensure_ascii=False, indent=1))
    if parsed.get("no_fix") or not parsed.get("fixes"):
        return []
    pairs, bad = [], []
    for f in parsed["fixes"]:
        try:
            ln = int(f.get("line", 0)); old = str(f.get("old", "")).strip(); new = str(f.get("new", "")).strip()
        except Exception:
            continue
        if not old or not new or old == new:
            continue
        if 1 <= ln <= len(lines) and old in lines[ln - 1]:
            pairs.append((old, new, ln))
        elif any(old in l for l in lines):  # מספר שורה שגוי אבל הטקסט קיים
            pairs.append((old, new, next(i + 1 for i, l in enumerate(lines) if old in l)))
        else:
            bad.append((ln, old, new))
    for ln, old, new in bad:
        log(f"  תיקון מהקבוצה שלא נמצא בשורה {ln}: «{old}» → «{new}» (מדולג)")
    seen, uniq = set(), []
    for o, n, ln in pairs:
        o2, n2 = anchor_group_fix(lines, ln, o, n)
        if (o2, n2) != (o, n):
            log(f"  עוגן הקשר (הביטוי «{o}» מופיע ביותר משורה אחת): «{o2}» => «{n2}»")
        if o2 not in seen:
            seen.add(o2); uniq.append((o2, n2))
    return uniq


def process_fix_queue(state, items, scanned, a):
    """בכל ריצה: מושך את תור התיקונים מהקבוצה, מיישר ב-Claude, מעבד גרסה חדשה מהתמלול הסופי הקודם, שולח ומאשר (ack).
    כמה תיקונים לאותו פריט = גרסה אחת. כשל = ack failed עם הסבר קצר (השרת מודיע בקבוצה). ב-dry-run: בלי ack ובלי POST (רק לוג)."""
    try:
        st, j = fix_queue_call(FIX_QUEUE_PATH)
    except Exception as e:
        log(f"תור התיקונים: לא נקרא ({str(e)[:150]})")
        return
    if st != 200 or not isinstance(j, dict) or not j.get("ok"):
        log(f"תור התיקונים: תשובה לא תקינה ({st}: {str(j)[:150]})")
        return
    reqs = [r for r in (j.get("requests") or []) if isinstance(r, dict) and r.get("id") is not None]
    if not reqs:
        return
    handled = state.setdefault("fixRequests", {})
    fresh = []
    for r in reqs:
        h = handled.get(str(r["id"]))
        if not h or h.get("status") == "taken":
            fresh.append(r)
        elif not a.dry_run and h.get("status") in ("done", "failed", "no_fix") and time.time() - h.get("reackAt", 0) > 1800:
            # הבקשה כבר טופלה כאן אבל חזרה בתור, כלומר האישור לא הגיע לשרת. שולחים אותו שוב (לכל היותר פעם בחצי שעה).
            fix_queue_ack(r["id"], h["status"], False, note=h.get("note"), itemId=h.get("version") or r.get("itemId"))
            h["reackAt"] = time.time()
    reqs = fresh
    if not reqs:
        return
    log(f"תור התיקונים: {len(reqs)} בקשות")
    by_item = {}
    for r in sorted(reqs, key=lambda x: int(x["id"])):
        item_key = str(r.get("itemId") or "")
        base = re.sub(r"-v\d+$", "", item_key)
        by_item.setdefault(base, []).append(r)
    scanned_by_name = {it["name"]: it for it in scanned}
    for base, group in by_item.items():
        ids = [r["id"] for r in group]
        # הרשומה במחשב: לפי מזהה הבסיס
        fp, rec = next(((k, v) for k, v in items.items() if re.sub(r"-v\d+$", "", v.get("id", "")) == base), (None, None))
        it = scanned_by_name.get(rec.get("currentName") or rec.get("titledName") or "") if rec else None
        def fail(note):
            log(f"  תיקון מהקבוצה לפריט {base}: {note}")
            for r in group:
                fix_queue_ack(r["id"], "failed", a.dry_run, note=note, itemId=r.get("itemId"))
                handled[str(r["id"])] = {"status": "failed", "note": note, "at": datetime.datetime.now().isoformat(timespec="seconds")}
        if not rec:
            fail("הפריט לא מוכר במחשב"); continue
        if not it:
            fail("קובץ המקור כבר לא בתיקיית 1-מקור"); continue
        if rec.get("status") not in ("posted", "upload-pending", "upload-ok-notify-pending", "delivered-dry-run"):
            fail(f"הפריט במצב {rec.get('status')} במחשב, לא ניתן לתקן כרגע"); continue
        prev_tr = final_transcript_json(rec["work"])
        if not prev_tr:
            fail("אין תמלול של הגרסה הקודמת בתיקיית העבודה"); continue
        if a.dry_run:
            import copy
            rec = copy.deepcopy(rec)  # dry-run: עובדים על עותק; הרשומה האמיתית וקובץ המצב לא משתנים, וגם לא נרשם ב-fixRequests
            handled = {}
            log(f"  [dry-run] עובדים על עותק של הרשומה {rec['id']}; בלי ack, בלי מסירה, בלי שינוי במצב")
        for r in group:
            fix_queue_ack(r["id"], "taken", a.dry_run, itemId=r.get("itemId"))
            handled[str(r["id"])] = {"status": "taken", "at": datetime.datetime.now().isoformat(timespec="seconds")}
        if not a.dry_run:
            save_state(state)
        lines = transcript_lines(rec.get("transcript") or "")
        if not lines:
            lines = [sg["text"].strip() for sg in load_json(prev_tr)["segments"]]
        messages = [str(r.get("text") or "").strip() for r in group if str(r.get("text") or "").strip()]
        log(f"  תיקון מהקבוצה לפריט {rec['id']}: {len(messages)} הודעות: " + " | ".join(m[:60] for m in messages))
        pairs, align_err = None, ""
        for _attempt in range(2):   # כשל זמני של Claude (timeout, תשובה לא תקינה) מנוסה פעם שנייה
            try:
                pairs = align_group_fix(lines, messages, rec["work"]); break
            except Exception as e:
                align_err = str(e)[:120]
        if pairs is None:
            fail(f"יישור התיקון ב-Claude נכשל: {align_err}"); continue
        if not pairs:
            log("  Claude לא זיהה תיקון בהודעות")
            for r in group:
                fix_queue_ack(r["id"], "no_fix", a.dry_run, itemId=r.get("itemId"), text=r.get("text"))
                handled[str(r["id"])] = {"status": "no_fix", "at": datetime.datetime.now().isoformat(timespec="seconds")}
            continue
        applied = [f"{o} => {n}" for o, n in pairs]
        log("  תיקונים שזוהו: " + " ; ".join(applied))
        # גרסה חדשה (כמו --reprocess)
        # צילום הרשומה לפני השינוי. בלי זה, כשל בגרסה המתוקנת השאיר את הרשומה "failed" עם המזהה החדש,
        # וכל תיקון נוסף נדחה ("הפריט במצב failed"), למרות שהגרסה הקודמת עדיין בקבוצה ותקינה.
        import copy as _copy
        snapshot = _copy.deepcopy(rec)
        old_id, old_work = rec["id"], rec["work"]
        d = datetime.date.fromisoformat(rec["date"])
        n = int(re.search(r"-v(\d+)$", old_id).group(1)) + 1 if re.search(r"-v\d+$", old_id) else 2
        rec["previousIds"] = rec.get("previousIds", []) + [old_id]
        rec["id"] = f"{base}-v{n}"
        rec["work"] = os.path.join(WORK_ROOT, f"הלכה-auto-{d:%Y-%m-%d}-{rec['id'][-9:].replace('-', '')}")
        for k in ("driveDelivered", "uploaded", "uploadAttempts", "nextUploadAt", "nextNotifyAt", "notifyFailures", "outputName", "approvalStatusSent", "titleStatusSent"):
            rec.pop(k, None)
        rec["status"] = "new"
        orig_auto = rec.get("transcriptFixes", 0) if not rec.get("groupFix") else rec["groupFix"].get("originalTranscriptFixes", 0)
        rec["groupFix"] = {"requestIds": ids, "appliedFixes": applied, "humanFixes": len(applied) + (rec.get("groupFix") or {}).get("humanFixes", 0),
                           "originalTranscriptFixes": orig_auto, "messages": messages, "from": old_id}
        rec["revisionNote"] = "תיקון מהקבוצה: " + " ; ".join(applied)[:200]
        os.makedirs(rec["work"], exist_ok=True)
        fixes_path = os.path.join(rec["work"], "group-fixes.txt")
        open(fixes_path, "w", encoding="utf-8").write("\n".join(applied) + "\n")
        log(f"  גרסה חדשה {rec['id']} מתוך {old_id}")
        tag = a.source_tag
        if a.live and d < LIVE_FROM_DATE and not a.source_tag_forced and not a.force_live_date:
            tag = "test-video-dept"
        try:
            edit(rec, it, False, tag, fixes_path, base_transcript=prev_tr, partial_ok=True)
            missed = rec.pop("_missedFixes", [])
            if missed:
                applied = [x for x in applied if x not in missed]
                rec["groupFix"]["appliedFixes"] = applied; rec["groupFix"]["missedFixes"] = missed
                rec["revisionNote"] = ("תיקון מהקבוצה: " + " ; ".join(applied) + " | לא נמצא בכתוביות (לשלוח שוב במילים המדויקות): " + " ; ".join(missed))[:300]
                log("  תיקונים שלא נמצאו בכתוביות (השאר הוחלו): " + " ; ".join(missed))
            rec["transcriptFixes"] = orig_auto  # אוטומטיים של הגרסה המקורית; תיקוני האדם ב-humanFixes
            rec["humanFixes"] = rec["groupFix"]["humanFixes"]
            if a.dry_run:
                payload = build_payload(rec, rec.get("titledName") or it["name"], tag)
                save_json(payload, os.path.join(rec["work"], "payload.json"))
                log(f"  [dry-run] הגרסה {rec['id']} עובדה בלבד (בלי 3-מוכן, בלי scp, בלי POST). payload: {os.path.join(rec['work'], 'payload.json')}")
                continue
            deliver(rec, rec.get("titledName") or it["name"], a.dry_run, tag)
        except Exception as e:
            log(f"  כשל בגרסה המתוקנת {rec['id']}: {str(e)[:300]}; הרשומה חוזרת לגרסה {snapshot.get('id')} (נשארת בתוקף, אפשר לתקן שוב)")
            rec.clear(); rec.update(snapshot)
            fail(f"העיבוד של הגרסה המתוקנת נכשל: {str(e)[:100]}")
            if not a.dry_run:
                save_state(state)
            continue
        if rec.get("status") == "posted":
            for r in group:
                fix_queue_ack(r["id"], "done", False, appliedFixes=applied, itemId=rec["id"], title=rec.get("title"))
                handled[str(r["id"])] = {"status": "done", "version": rec["id"], "at": datetime.datetime.now().isoformat(timespec="seconds")}
        else:
            fail(f"הגרסה המתוקנת עובדה אבל השליחה לשרת לא הצליחה (מצב {rec.get('status')})")
        save_state(state)


def deliver(rec, titled_name, dry_run, source_tag):
    """כשיש כותרת: תוצרים ל-3-מוכן (פעם אחת), העלאה לשרת (עם ניסיונות מוגבלים), POST (עם המתנה לפי השרת).
    כל שלב נשמר במצב, כך שכשל בשלב אחד לא מריץ מחדש את השלבים שלפניו. ב-dry-run: רק 3-מוכן + payload.json."""
    work = rec["work"]
    d = datetime.date.fromisoformat(rec["date"])
    out_name = output_name(rec["title"], d)
    rec["outputName"] = out_name
    now = time.time()
    if not rec.get("driveDelivered"):
        log(f"מוסר: {titled_name} → {out_name}{' [dry-run]' if dry_run else ''}")
        log("  > העתקה ל-3-מוכן")
        copy_to_drive(os.path.join(work, "full.mp4"), READY_DIR, out_name)
        copy_to_drive(os.path.join(work, "nosub.mp4"), NOSUB_DIR, out_name.replace(".mp4", " - ללא כתוביות.mp4"))
        copy_to_drive(os.path.join(work, "preview.mp4"), PREVIEW_DIR, out_name.replace(".mp4", " - תצוגה.mp4"))
        if os.path.exists(os.path.join(work, "תיקוני-תמלול.txt")):
            copy_to_drive(os.path.join(work, "תיקוני-תמלול.txt"), READY_DIR, out_name.replace(".mp4", " - תיקוני תמלול.txt"))
        rec["driveDelivered"] = True
    payload = build_payload(rec, titled_name, source_tag)
    save_json(payload, os.path.join(work, "payload.json"))
    if dry_run:
        rec["status"] = "delivered-dry-run"
        log(f"  dry-run: לא מעלים לשרת ולא שולחים POST. payload: {os.path.join(work, 'payload.json')}")
        csv_row([datetime.datetime.now().isoformat(timespec="seconds"), "מסירה", titled_name, out_name, "dry-run", rec.get("durationSec"), rec.get("fullSizeMB"), rec.get("previewSizeMB"), rec.get("transcriptFixes", 0), "בלי scp/POST"])
        return
    # שלב ההעלאה: ניסיונות מוגבלים ברווחים גדלים, בלי לעבד מחדש
    if not rec.get("uploaded"):
        if rec.get("nextUploadAt", 0) > now:
            rec["status"] = "upload-pending"
            log(f"  העלאה: ממתינים לניסיון הבא בעוד {(rec['nextUploadAt']-now)/60:.0f} דקות ({rec.get('uploadAttempts',0)} כשלונות)")
            return
        try:
            log("  > העלאה לשרת הקבצים")
            upload(os.path.join(work, "full.mp4"), f"{rec['id']}-full.mp4")
            upload(os.path.join(work, "preview.mp4"), f"{rec['id']}-preview.mp4", "preview")
            rec["uploaded"] = True
            rec.pop("uploadAttempts", None); rec.pop("nextUploadAt", None); rec.pop("uploadFirstFailAt", None); rec.pop("uploadAlertSent", None)
        except Exception as e:
            n = rec.get("uploadAttempts", 0) + 1
            rec["uploadAttempts"] = n
            # ממשיכים לנסות עד 48 שעות (5, 5, 10, 10 דקות ואז כל 5), והקבוצה מקבלת הודעה אחת אחרי חצי שעה.
            # הודעת הסטטוס יוצאת ב-HTTPS ולכן מגיעה גם כשהרשת הפנימית (Tailscale) נפלה.
            rec.setdefault("uploadFirstFailAt", now)
            waited = now - rec["uploadFirstFailAt"]
            if waited < UPLOAD_GIVEUP_HOURS * 3600:
                delay = 600 if n in (3, 4) else 300
                rec["status"] = "upload-pending"; rec["nextUploadAt"] = now + delay
                log(f"  העלאה נכשלה (ניסיון {n}, {waited/60:.0f} דקות מהכשל הראשון): {str(e)[:200]}; הניסיון הבא בעוד {delay//60} דקות")
                if waited >= 1800 and not rec.get("uploadAlertSent"):
                    send_status("failed", titled_name, rec["id"], source_tag, title=rec.get("title", ""),
                                detail=f"ההעלאה לשרת לא מצליחה כבר {waited/60:.0f} דקות (כנראה תקלת רשת במחשב העריכה). המחשב ממשיך לנסות לבד כל כמה דקות, והסרטון יישלח לאישור כשהחיבור יחזור")
                    rec["uploadAlertSent"] = True
            elif n >= UPLOAD_MAX_ATTEMPTS:
                rec["status"] = "upload-failed"; rec["error"] = f"scp נכשל {n} פעמים: {str(e)[:300]}"
                log(f"  העלאה נכשלה סופית אחרי {n} ניסיונות: {str(e)[:200]}")
                send_status("failed", titled_name, rec["id"], source_tag, title=rec.get("title", ""), detail=f"scp נכשל {n} פעמים: {str(e)[:200]}")
                csv_row([datetime.datetime.now().isoformat(timespec="seconds"), "שגיאה", titled_name, out_name, "העלאה נכשלה סופית", "", "", "", "", str(e)[:200]])
            else:
                delay = 300 * (2 ** (n - 1))
                rec["status"] = "upload-pending"; rec["nextUploadAt"] = now + delay
                log(f"  העלאה נכשלה (ניסיון {n}/{UPLOAD_MAX_ATTEMPTS}): {str(e)[:200]}; הניסיון הבא בעוד {delay//60} דקות")
            return
    # שלב ההודעה: כל ריצה, אלא אם השרת ביקש להמתין
    if rec.get("nextNotifyAt", 0) > now:
        rec["status"] = "upload-ok-notify-pending"
        log(f"  POST: ממתינים לפי בקשת השרת עוד {(rec['nextNotifyAt']-now)/60:.0f} דקות")
        return
    if not rec.get("approvalStatusSent"):
        send_status("sending_for_approval", titled_name, rec["id"], source_tag, title=rec.get("title", ""))
        rec["approvalStatusSent"] = True  # פעם אחת לפריט, גם אם ה-POST ינוסה שוב
    notify(rec, payload)


def notify(rec, payload):
    log("  > POST ל-n8n")
    ok, retry_after, server_nok = False, None, False
    try:
        status, body = post_ready(payload)
        log(f"  תשובה: {status} {body[:200]}")
        try:
            j = json.loads(body)
        except Exception:
            j = {}
        ok = status == 200 and j.get("ok") is True
        if not ok and isinstance(j, dict) and j.get("ok") is False:
            server_nok = True
            retry_after = j.get("retry_after")
    except Exception as e:
        log(f"  POST נכשל: {str(e)[:200]}")
    rec["status"] = "posted" if ok else "upload-ok-notify-pending"
    if ok:
        rec.pop("notifyFailures", None); rec.pop("nextNotifyAt", None)
    else:
        rec["notifyFailures"] = rec.get("notifyFailures", 0) + 1
        if server_nok:
            try:
                wait = int(retry_after) if retry_after else NOTIFY_WAIT_AFTER_NOK
            except (TypeError, ValueError):
                wait = NOTIFY_WAIT_AFTER_NOK
            rec["nextNotifyAt"] = time.time() + max(wait, 60)
            log(f"  השרת ענה ok:false; הניסיון הבא בעוד {wait//60} דקות")
        # כשל חיבור/5xx/403: ניסיון בריצה הבאה (5 דקות). ההתראה לאדם היא בשרת (כותרת בלי פריט)
        if rec["notifyFailures"] in (6, 24, 96):
            log(f"  אזהרה: {rec['notifyFailures']} כשלונות POST רצופים לפריט {rec['id']}; ממשיכים לנסות")
    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), "מסירה", payload["sourceFileName"], payload["outputDriveName"],
             "נשלח" if ok else "הועלה, ממתין להודעה", rec.get("durationSec"), rec.get("fullSizeMB"), rec.get("previewSizeMB"), rec.get("transcriptFixes", 0), ""])


def cleanup_work(items):
    """מוחק תיקיות עבודה של פריטים שנסגרו (posted / dry-run / legacy / failed) אחרי WORK_RETENTION_DAYS ימים. רק תחת work\\הלכה-auto-*."""
    cutoff = time.time() - WORK_RETENTION_DAYS * 86400
    closed = {rec["work"] for rec in items.values() if rec.get("status") in ("posted", "delivered-dry-run", "legacy-delivered", "failed", "upload-failed", "expired-no-title")}
    try:
        for name in os.listdir(WORK_ROOT):
            p = os.path.join(WORK_ROOT, name)
            if name.startswith("הלכה-auto-") and os.path.isdir(p) and os.path.getmtime(p) < cutoff and (p in closed or not any(r["work"] == p for r in items.values())):
                shutil.rmtree(p, ignore_errors=True)
                log(f"ניקוי: נמחקה תיקיית עבודה ישנה {name}")
    except OSError:
        pass


# ---------- ריצה ----------
def main():
    ap = argparse.ArgumentParser(description="עריכה אוטומטית של הסרטון היומי")
    ap.add_argument("--dry-run", action="store_true", help="לעבד ולשמור ב-3-מוכן בלי scp ובלי POST")
    ap.add_argument("--once", help="רק קובץ אחד (שם ב-1-מקור), בלי בדיקת יציבות")
    ap.add_argument("--force", action="store_true", help="עם --once: לעבד מחדש גם אם כבר עובד")
    ap.add_argument("--list", action="store_true", help="רק להציג מצב")
    ap.add_argument("--no-fix-transcript", action="store_true", help="לדלג על תיקון התמלול בקלוד (ברירת המחדל: דלוק)")
    ap.add_argument("--extra-fixes", help='עם --once: קובץ תיקוני תמלול ידניים ("שגוי => נכון" בכל שורה) שהמשתמש אישר, מוחל אחרי התיקון האוטומטי')
    ap.add_argument("--reprocess", action="store_true", help="עם --once: לעבד מחדש כפריט חדש (מזהה חדש עם סיומת -v2/-v3), למשל אחרי שינוי עיצוב")
    ap.add_argument("--from-previous-transcript", action="store_true", help="עם --once --reprocess: בלי תמלול חדש, מתחילים מהתמלול הסופי של הגרסה הקודמת (כמו תיקון מהקבוצה), ומחילים רק --extra-fixes")
    ap.add_argument("--force-live-date", action="store_true", help="עם --live: לשלוח כפריט אמיתי גם סרטון מלפני LIVE_FROM_DATE (עקיפה חד-פעמית, רק באישור מפורש)")
    ap.add_argument("--revision-note", default=None, help='עם --once: הסבר קצר לקבוצה למה נשלחת גרסה חדשה (למשל "תיקוני תמלול: מדרבל → מדרבן ועוד 3"), נשמר ברשומה כ-revisionNote')
    ap.add_argument("--fix-queue", action="store_true", help="למשוך את תור התיקונים מהקבוצה גם כש-FIX_QUEUE_ENABLED כבוי (לבדיקות עם --dry-run)")
    ap.add_argument("--deliver-only", action="store_true", help="עם --once: לא לעבד מחדש, רק למסור/לשלוח שוב מהתוצרים הקיימים בתיקיית העבודה")
    ap.add_argument("--live", action="store_true", help='רק אחרי אישור "go live" של מי שמתפעל את צד השרת: source="video-dept" (יוטיוב ציבורי + הפצה). בלי הדגל: "test-video-dept" (לא רשום, בלי הפצה)')
    ap.add_argument("--source-tag", default=None, help="דריסה ידנית של השדה source ב-POST")
    a = ap.parse_args()
    # מצב טסט קשיח: עד go-live כל POST יוצא עם source שמתחיל ב-test
    a.source_tag_forced = bool(a.source_tag)
    a.source_tag = a.source_tag or ("video-dept" if a.live else "test-video-dept")
    global DRY_RUN
    DRY_RUN = bool(a.dry_run)
    os.makedirs(STATE_DIR, exist_ok=True)
    try:   # הלוג הגיע ל-6.3MB בלי ניקוי
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_MB * 1024 * 1024:
            os.replace(LOG_FILE, LOG_FILE + ".1")
    except OSError:
        pass

    if os.path.exists(LOCK_FILE):
        age = time.time() - os.path.getmtime(LOCK_FILE)
        # נעילה של תהליך שכבר לא רץ (המחשב כובה, המשימה נהרגה) משתחררת מיד, ולא חוסמת את האפיק 3 שעות
        lock_alive = True
        try:
            import ctypes
            lock_pid = int(open(LOCK_FILE).read().strip() or 0)
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, lock_pid) if lock_pid else 0
            if h:
                code = ctypes.c_ulong()
                okc = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
                ctypes.windll.kernel32.CloseHandle(h)
                lock_alive = bool(okc) and code.value == 259
            elif lock_pid:
                lock_alive = False
        except Exception:  # noqa: BLE001
            lock_alive = True
        if age < 3 * 3600 and lock_alive:
            log(f"ריצה אחרת פעילה (נעילה בת {age/60:.0f} דקות), יוצא")
            return
        log("נעילה ישנה (מעל 3 שעות, או של תהליך שכבר לא רץ), מסירים")
        os.remove(LOCK_FILE)
    open(LOCK_FILE, "w").write(str(os.getpid()))
    try:
        state = load_state()
        files, items = state["files"], state["items"]
        scanned, src_ok = scan_sources()
        if a.once:
            scanned = [it for it in scanned if it["name"] == os.path.basename(a.once)]
            if not scanned:
                log(f"לא נמצא בתיקיית המקור: {os.path.basename(a.once)}")
                return
        present = set()
        pending = {}  # fp -> הקובץ שנסרק עכשיו (לא נשמר במצב: מכיל date, שאינו JSON, וכתיבה שלו שוברת את קובץ המצב)
        for it in scanned:
            present.add(it["name"])
            f = files.get(it["name"])
            if f and f["size"] == it["size"] and f.get("fp"):
                fp = f["fp"]
            elif a.once or (f and f["size"] == it["size"]):
                fp = fingerprint(it["path"], it["size"])
                files[it["name"]] = {"size": it["size"], "fp": fp, "seenAt": time.time()}
            else:
                files[it["name"]] = {"size": it["size"], "fp": None, "seenAt": time.time()}
                log(f"ממתין ליציבות (סריקה ראשונה או הגודל משתנה): {it['name']}")
                continue
            rec = items.get(fp)
            if not rec:
                rec = items[fp] = {"id": item_id(fp, it["date"]), "firstName": it["name"], "date": it["date"].isoformat(),
                                   "title": it["title"], "work": os.path.join(WORK_ROOT, f"הלכה-auto-{it['date']:%Y-%m-%d}-{item_id(fp, it['date'])[-6:]}"),
                                   "status": "new", "firstSeen": datetime.datetime.now().isoformat(timespec="seconds")}
                # תוצר ישן מריצות קודמות (לפני טביעת האצבע): לא לעבד שוב בלי --force
                if it["title"] and os.path.exists(os.path.join(READY_DIR, output_name(it["title"], it["date"]))) and not a.force:
                    rec["status"] = "legacy-delivered"
                    rec["outputName"] = output_name(it["title"], it["date"])
                    log(f"קיים כבר תוצר ב-3-מוכן עבור {it['name']}; מסומן כנמסר (ישן)")
            if a.once and a.reprocess:
                base = rec["id"].split("-v")[0] if re.search(r"-v\d+$", rec["id"]) else rec["id"]
                n = int(re.search(r"-v(\d+)$", rec["id"]).group(1)) + 1 if re.search(r"-v\d+$", rec["id"]) else 2
                rec["previousIds"] = rec.get("previousIds", []) + [rec["id"]]
                prev_work = rec.get("work")
                rec["id"] = f"{base}-v{n}"
                rec["work"] = os.path.join(WORK_ROOT, f"הלכה-auto-{it['date']:%Y-%m-%d}-{rec['id'][-9:].replace('-', '')}")
                for k in ("driveDelivered", "uploaded", "uploadAttempts", "nextUploadAt", "nextNotifyAt", "notifyFailures", "outputName", "approvalStatusSent", "titleStatusSent"):
                    rec.pop(k, None)
                rec["status"] = "new"
                rec.pop("_baseTranscript", None)
                if a.from_previous_transcript:
                    bt = final_transcript_json(prev_work) if prev_work else None
                    if not bt:
                        log(f"--from-previous-transcript: אין תמלול סופי בתיקיית העבודה הקודמת ({prev_work}); מתמללים מחדש")
                    else:
                        rec["_baseTranscript"] = bt
                        log(f"  התמלול יילקח מהגרסה הקודמת: {bt}")
                log(f"עיבוד מחדש כפריט חדש: {rec['id']} (הקודם: {rec['previousIds'][-1]})")
            if a.once and a.revision_note is not None:
                rec["revisionNote"] = a.revision_note
            if a.once and a.deliver_only:
                if os.path.exists(os.path.join(rec["work"], "full.mp4")) and os.path.exists(os.path.join(rec["work"], "preview.mp4")):
                    rec["status"] = "processed"; rec.pop("uploaded", None)
                else:
                    log(f"--deliver-only: אין תוצרים בתיקיית העבודה של {it['name']}; צריך עיבוד קודם")
                    continue
            elif a.force and a.once:
                rec["status"] = "new"; rec.pop("uploaded", None)
            if it["title"]:
                first_title = not rec.get("titledName")
                # כותרת חדשה לסרטון שכבר נמסר (שם הקובץ בדרייב השתנה אחרי שליחה) = התהליך מתחיל מחדש:
                # גרסה חדשה (-vN) עם הכותרת החדשה. אם התוצרים קיימים בתיקיית העבודה: מסירה בלבד (שומר תיקוני כתוביות מאושרים); אחרת עריכה מלאה.
                # השרת מבטל לבד את הגרסה הקודמת לפני 👍, ואחרי 👍 מסמן כפילות בלי פרסום כפול.
                # כבוי כברירת מחדל: כותרת חדשה בקבוצה מטופלת בשרת (שם חדש בדרייב + הודעת אישור חדשה);
                # שליחה מחדש מכאן הייתה מוציאה כל כותרת פעמיים לאישור. RENAME_RESEND=True מחזיר את ההתנהגות.
                if (RENAME_RESEND and not first_title and rec.get("title") and it["title"] != rec["title"] and not a.once
                        and rec.get("status") in ("posted", "upload-pending", "upload-ok-notify-pending", "upload-failed", "legacy-delivered")):
                    base = rec["id"].split("-v")[0] if re.search(r"-v\d+$", rec["id"]) else rec["id"]
                    n = int(re.search(r"-v(\d+)$", rec["id"]).group(1)) + 1 if re.search(r"-v\d+$", rec["id"]) else 2
                    old_work, old_title = rec["work"], rec["title"]
                    rec["previousIds"] = rec.get("previousIds", []) + [rec["id"]]
                    rec["id"] = f"{base}-v{n}"
                    rec["work"] = os.path.join(WORK_ROOT, f"הלכה-auto-{it['date']:%Y-%m-%d}-{rec['id'][-9:].replace('-', '')}")
                    for k in ("driveDelivered", "uploaded", "uploadAttempts", "nextUploadAt", "nextNotifyAt", "notifyFailures", "outputName", "approvalStatusSent", "titleStatusSent"):
                        rec.pop(k, None)
                    if all(os.path.exists(os.path.join(old_work, f)) for f in ("full.mp4", "preview.mp4", "nosub.mp4")):
                        shutil.copytree(old_work, rec["work"], dirs_exist_ok=True)
                        rec["status"] = "processed"
                        log(f"כותרת חדשה «{it['title']}» (הייתה «{old_title}»): שליחה מחדש כגרסה {rec['id']} מהתוצרים הקיימים")
                    else:
                        rec["status"] = "new"
                        log(f"כותרת חדשה «{it['title']}» (הייתה «{old_title}»): עריכה מחדש כגרסה {rec['id']}")
                if rec.get("status") == "expired-no-title":
                    has_out = all(os.path.exists(os.path.join(rec["work"], f)) for f in ("full.mp4", "preview.mp4", "nosub.mp4"))
                    rec["status"] = "processed" if has_out else "new"
                    log(f"הגיעה כותרת לפריט שנסגר בלי כותרת: {it['name']} → {'מסירה' if has_out else 'עריכה מחדש'}")
                rec["title"] = it["title"]; rec["titledName"] = it["name"]
                if first_title and rec.get("status") not in ("new",) and not rec.get("titleStatusSent"):
                    # הכותרת הגיעה אחרי שהעיבוד כבר התחיל/הסתיים: הודעת סטטוס לקבוצה (כלב השמירה בשרת נשען עליה)
                    rec["_sendTitleStatus"] = True
            rec["currentName"] = it["name"]; pending[fp] = it
        if a.list:
            for fp, rec in items.items():
                print(f"{rec.get('currentName', rec['firstName'])} | {rec['status']} | כותרת: {rec.get('title') or 'אין'}")
            save_state(state)
            return
        if (FIX_QUEUE_ENABLED or a.fix_queue) and not a.once:
            try:
                process_fix_queue(state, items, scanned, a)
            except Exception as e:
                log(f"תור התיקונים: שגיאה לא צפויה ({str(e)[:200]}); ממשיכים")
            save_state(state)
        day_counts = videos_per_day()
        # תאריך שכבר נמסר בו סרטון לאישור: סרטון נוסף בלי כותרת באותו תאריך לא נערך ולא מוציא הודעה; עם כותרת נערך כרגיל.
        # המשמעות: סרטון שני באותו יום, גם לגיטימי, דורש כותרת מפורשת.
        done_days = {r.get("date") for r in items.values() if r.get("status") == "posted" and r.get("date")}
        for fp, it in list(pending.items()):
            rec = items[fp]
            tag = a.source_tag
            if a.live and datetime.date.fromisoformat(rec["date"]) < LIVE_FROM_DATE and not a.source_tag_forced and not a.force_live_date:
                tag = "test-video-dept"
            if rec.get("nextTryAt", 0) > time.time() and not a.once:
                continue   # ממתין לניסיון החוזר
            prev_status = rec["status"]
            try:
                if rec.pop("_sendTitleStatus", False):
                    send_status("title_received", it["name"], rec["id"], tag, title=it.get("title") or "")
                    rec["titleStatusSent"] = True
                if (rec["status"] == "new" and not rec.get("titledName") and not a.once
                        and (day_counts.get(rec["date"], 0) > FLOOD_MAX_PER_DAY or rec["date"] in done_days)):
                    # בלם הצפה: יותר מדי סרטונים לאותו יום, או שהסרטון של אותו יום כבר נמסר; בלי כותרת לא עורכים.
                    # כשתגיע כותרת, הסרטון ייערך ויימסר כרגיל.
                    n_day = day_counts.get(rec["date"], 0)
                    day_done = rec["date"] in done_days
                    if not rec.get("floodHeld"):
                        rec["floodHeld"] = True
                        why = "הסרטון של היום כבר נמסר" if day_done else f"{n_day} סרטונים בתאריך {rec['date']}"
                        log(f"בלם הצפה: {why}; לא עורך בלי כותרת: {it['name']}")
                    notified = state.setdefault("floodNotified", {})
                    if rec["date"] not in notified and not a.dry_run and not day_done:
                        notified[rec["date"]] = datetime.datetime.now().isoformat(timespec="seconds")
                        # הודעה אחת ליום. השלב flood_hold צריך להיות מוכר לוורקפלואו הסטטוס בשרת (נוסח קבוע ורגוע; detail = מספר הסרטונים).
                        # בלי כתובת סטטוס או בלי השלב הזה בשרת: נשארת רק שורת היומן שלמעלה.
                        send_status("flood_hold", it["name"], f"flood-{rec['date']}", tag, detail=str(n_day))
                    continue
                if rec["status"] == "new":  # 'failed' = סופי, לא מנוסה שוב (רק --once --force)
                    edit(rec, it, not a.no_fix_transcript, tag, a.extra_fixes if a.once else None, base_transcript=rec.pop("_baseTranscript", None))
                if rec["status"] in ("processed", "upload-pending", "upload-ok-notify-pending") and rec.get("titledName"):
                    if tag != a.source_tag:
                        log(f"  סרטון מלפני תאריך הלייב ({LIVE_FROM_DATE:%d.%m.%Y}): נשלח כבדיקה בלבד")
                    deliver(rec, rec["titledName"], a.dry_run, tag)
                elif rec["status"] == "processed":
                    # שורת לוג פעם בשעה (לא כל 2 דקות), ופריט שמחכה לכותרת יותר מ-12 שעות נסגר
                    try:
                        age_hours = (time.time() - datetime.datetime.fromisoformat(rec.get("processedAt")).timestamp()) / 3600
                    except Exception:  # noqa: BLE001
                        age_hours = 0
                    if age_hours > NO_TITLE_EXPIRE_HOURS:
                        rec["status"] = "expired-no-title"
                        wdir = rec.get("work") or ""
                        if os.path.basename(wdir).startswith("הלכה-auto-") and os.path.dirname(wdir) == WORK_ROOT and os.path.isdir(wdir):
                            shutil.rmtree(wdir, ignore_errors=True)   # קובצי ביניים בלבד; המקור נשאר ב-1-מקור
                        log(f"ממתין לכותרת יותר מ-{NO_TITLE_EXPIRE_HOURS} שעות, נסגר והתהליך נוקה: {rec['currentName']} (כותרת שתגיע תפתח אותו מחדש)")
                    elif time.time() - rec.get("waitLogAt", 0) >= 3600:
                        log(f"עובד, ממתין לכותרת: {rec['currentName']}"); rec["waitLogAt"] = time.time()
                elif rec["status"] in ("failed", "upload-failed"):
                    pass  # סופי; הניטור בשרת (כותרת בלי פריט) מתריע, הטיפול ידני: --once <קובץ> --force
                if rec["status"] not in ("new",):
                    rec.pop("attempts", None); rec.pop("nextTryAt", None)
            except Exception as e:
                # כשל זמני (דרייב שנעלם לרגע, כרטיס מסך תפוס על ידי אפיק הרילסים, ffmpeg, רשת) מנוסה שוב. רק אחרי MAX_ATTEMPTS = סופי.
                n_try = rec.get("attempts", 0) + 1
                rec["attempts"] = n_try
                if n_try < MAX_ATTEMPTS and not a.once:
                    rec["status"] = prev_status if prev_status in ("new", "processed", "upload-pending", "upload-ok-notify-pending") else "new"
                    rec["nextTryAt"] = time.time() + RETRY_BACKOFF * n_try
                    rec["error"] = str(e)[:500]
                    log(f"כשל בעיבוד {rec.get('currentName')} (ניסיון {n_try}/{MAX_ATTEMPTS}, ינוסה שוב בעוד {RETRY_BACKOFF * n_try // 60} דקות): {str(e)[:400]}")
                else:
                    log(f"כשל בעיבוד {rec.get('currentName')} (סופי אחרי {n_try} ניסיונות, לא ינוסה שוב אוטומטית): {str(e)[:500]}")
                    rec["status"] = "failed"; rec["error"] = str(e)[:500]
                    send_status("failed", rec.get("currentName", ""), rec["id"], tag, title=rec.get("title") or "", detail=str(e)[:250])
                    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), "שגיאה", rec.get("currentName"), "", "נכשל", "", "", "", "", str(e)[:200]])
            finally:
                save_state(state)
        save_state(state)
        if not scanned and src_ok:
            log("אין קבצים בתיקיית המקור")
        if not a.dry_run and not a.once:
            cleanup_work(items)
            if src_ok:
                heartbeat(sum(1 for r in items.values() if r.get("status") in ("failed", "upload-failed")))
            else:
                log("הדופק לא נכתב: תיקיית המקור לא נקראה בריצה הזו")
    finally:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)


if __name__ == "__main__":
    main()
