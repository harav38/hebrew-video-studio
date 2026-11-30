# -*- coding: utf-8 -*-
"""
lecture_auto.py - אפיק "רילסים מתוך הקלטה ארוכה" (שיעור, נאום, ראיון) מקצה לקצה, במודל של אפיק הסרטון היומי.

מה הוא עושה בכל ריצה (המשימה המתוזמנת <task_prefix>-LectureAuto כל 10 דקות):
1. מחפש שיעורים חדשים מעל 10 דקות: (א) קובץ וידאו חדש ב-"<תיקיית ההקלטות הארוכות>\\1-מקור" בדרייב (drive_folders.long_recordings) (גודל יציב בין שתי סריקות),
   (ב) סרטון חדש בערוץ היוטיוב שבהגדרות (youtube.channel_id; ריק = בלי יוטיוב) שאינו שידור חי פעיל/בעיבוד.
   בריצה הראשונה כל מה שכבר קיים נרשם כ"נראה" ולא מעובד (אחרת כל הסרטונים הישנים בערוץ היו נכנסים לתור).
2. לכל שיעור חדש: lecture_prepare.py (הורדה/העתקה, תמלול, תיקון בקלוד, הפרדת דוברים, מועמדים) →
   select_highlights.py (קלוד בוחר 5-6 קטעים לפי highlight-lessons.txt) → produce_reels.py (הפקה מלאה + בקרת איכות) →
   deliver.py לכל רילס תקין (<תיקיית האפיק>\\3-מוכן\\<שיעור>\\, קישור דרייב) → POST לוובהוק הרילסים ב-n8n (רילס לדקה) →
   השרת שולח לקבוצת ההעלאה של הרילסים עם שורת 👍, ו-👍 של אדם = פרסום לרשתות.
3. קובץ מצב, לוג ונעילה ב-<paths.state_dir>\\lecture-auto\\ (מחוץ לדרייב, כמו האפיק היומי).

סודות: המפתח (והכתובת, אם היא שמורה בכספת) מהכספת, לפי השמות ב-secrets.names.reels_webhook_key / reels_webhook_url;
הכתובת יכולה לבוא גם מ-n8n.webhooks.reels_ready. גיבוי: קובץ מקומי בתיקיית הסודות (secrets.reels_local_file, {"url","key","queue_url"}). לא מודפסים.

שימוש: python lecture_auto.py [--dry-run] [--once <שם קובץ ב-1-מקור | מזהה יוטיוב | קישור>] [--list] [--no-webhook] [--baseline]
--dry-run: הכל חוץ מ-POST לוובהוק. --baseline: רק לרשום את הקיים כ"נראה". --once: פריט אחד, גם אם כבר נראה.
"""
import os, sys, io, re, json, time, shutil, hashlib, subprocess, argparse, datetime, urllib.request, urllib.error
# במשימה המתוזמנת (conhost מוסתר, בלי PYTHONIOENCODING) yt-dlp הדפיס את כותרת השיעור בקידוד הקונסולה,
# הפענוח כ-UTF-8 נתן ���� והכותרת המשובשת הגיעה לשם התיקייה, לדרייב ולכיתוב שעולה לרשתות. כל תהליך-בן יורש מעכשיו UTF-8.
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DRIVE_ROOT, WORK_ROOT, FOLDERS, FFPROBE, probe, load_json, save_json, cfg, state_dir, secret_name,  # noqa: E402
                    vault_secrets, SECRETS_DIR, BWS, BWS_TOKEN_FILE, SPEAKER_NAME, SPEAKER_SHORT)
from write_bio import write_bio  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
SRC_DIR = os.path.join(DRIVE_ROOT, FOLDERS["long_recordings"], "1-מקור")
READY_DIR = os.path.join(DRIVE_ROOT, FOLDERS["long_recordings"], "3-מוכן")
STATE_DIR = state_dir("lecture-auto")
STATE_FILE = os.path.join(STATE_DIR, "state.json")
LOG_FILE = os.path.join(STATE_DIR, "lecture-auto.log")
LOCK_FILE = os.path.join(STATE_DIR, "running.lock")
CSV_LOG = os.path.join(READY_DIR, "יומן-אפיק-רילסים.csv")
CHANNEL = cfg("youtube.channel_id", "")   # ריק = האפיק עובד רק מתיקיית הדרייב
MIN_SECONDS = 600            # רק הקלטות מעל 10 דקות
MAX_SECONDS = 3 * 3600
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
N_REELS = 6                  # מפיקים 6, כדי שיישארו לפחות 5 אחרי בקרת האיכות
# בלי בודק שני הרילסים יצאו בינוניים, ולכן יש בודק שני מחמיר בבחירה (select_highlights.py). כשהוא משאיר
# פחות מ-6 קטעים ראויים גם אחרי סבב השלמה, שולחים פחות רילסים טובים ולא ממלאים בקטעים שנפסלו. הרצפה: 3.
MIN_REELS = 3
RESERVE = 2                  # קטעי עתודה בבחירה: מחליפים רילס שנכשל בהפקה או יצא קצר מדי אחרי קיצור ההפסקות
MIN_FINAL_SEC = 40           # רילס שיצא קצר מזה אחרי ההידוק לא נשלח (ההידוק מקצר; הכלל: 45-90)
POST_LIVE_TRY_AFTER = 3600   # שידור חי שיוטיוב עדיין מסמן "מעובד": אחרי שעה בודקים אם אפשר כבר להוריד (הסימון נשאר לפעמים ימים אחרי שהסרטון כבר זמין)
POST_LIVE_ALERT_AFTER = 6 * 3600
HEB_RE = re.compile(r"[א-ת]")
YT_FORMAT = "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b"   # אותו פורמט כמו ב-lecture_prepare.py
REFINE_PHRASE = cfg("content.refine_phrase", "בוא נשפר את הרילסים")   # המשפט שמעלה בסשן חדש את כל הפרויקט לשיפור
# מזהי תוכנית רדיו בכותרת. גם הנוסח האנגלי, כי רשימת הערוץ חוזרת לפעמים מתורגמת לאנגלית.
# שמות תוכניות הרדיו של הדובר (radio.programs) ומילים בכותרת שמסמנות שידור (radio.title_markers) מההגדרות
RADIO_PROGRAMS = tuple(cfg("radio.programs", []))
_RADIO_MARKERS = list(RADIO_PROGRAMS) + list(cfg("radio.title_markers", [])) + ["בהגשת", "בהנחיית", "רדיו", "[Hh]osted by"]
RADIO_RE = re.compile("|".join(m if m.startswith("[") else re.escape(m) for m in _RADIO_MARKERS), re.I)
RADIO_FOOTER = cfg("radio.footer_right", "")
# downloads.insecure_ssl (ברירת מחדל false): yt-dlp בלי בדיקת תעודות. רק ברשת שמבצעת בדיקת תעבורה, ורק כשמבינים את הסיכון.
YTDLP_SSL = ["--no-check-certificates"] if cfg("downloads.insecure_ssl", False) else []
SEND_MAX = 99                # כל הרילסים נשלחים לקבוצה; מכסת ההעלאות היומית היא עניין של תזמון האישורים, לא של העריכה
WEBHOOK_GAP = 60             # רילס לדקה לקבוצה (כדי לא להציף את השרת ואת הקבוצה)
WEBHOOK_LOCAL = os.path.join(SECRETS_DIR, cfg("secrets.reels_local_file", "reels-webhook.json"))
WEBHOOK_HEADER = cfg("n8n.headers.reels", "X-Reels-Key")
DRY = False
REPRODUCE = False
REFRESH = False      # --refresh: שליחה חוזרת של רילסים שנשלחו בלי ביו (השרת מעדכן את הפריט ושולח הודעה חדשה)
ONLY_REEL = 0


def log(msg):
    os.makedirs(STATE_DIR, exist_ok=True)
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


ALERTS_FILE = os.path.join(STATE_DIR, "alerts.jsonl")


def alert(msg, key="", group_text=""):
    """תקלה שאדם צריך לדעת עליה. הפירוט הטכני נרשם בלוג וב-alerts.jsonl. group_text = נוסח פשוט לצוות, נשלח לקבוצת ההעלאה דרך
    וובהוק הרילסים (כמו באפיק היומי, שבו כל הודעות המערכת הולכות לקבוצה של האפיק). השרת לא שולח בשבת/חג."""
    log("🚨 " + msg)
    try:
        with open(ALERTS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.datetime.now().isoformat(timespec="seconds"), "key": key, "msg": msg}, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass
    if group_text and not DRY:
        try:
            url, wkey = webhook_config()
            if url and wkey:
                post_webhook(url, wkey, {"kind": "lecture_done", "text": group_text, "title": "הודעת מערכת", "reelCount": 0, "source": "video-dept-reels"})
                log("  הודעת מערכת נשלחה לקבוצה")
        except Exception as e:  # noqa: BLE001
            log(f"  (הודעת המערכת לא נשלחה לקבוצה: {str(e)[:100]})")


def pid_alive(pid):
    """האם תהליך עם המזהה הזה עדיין רץ (Windows). כשאי אפשר לדעת: True, כדי לא לשחרר נעילה של ריצה חיה."""
    try:
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok) and code.value == 259
    except Exception:  # noqa: BLE001
        return True


def load_state():
    if os.path.exists(STATE_FILE):
        return load_json(STATE_FILE)
    return {"seen_drive": {}, "seen_youtube": {}, "items": {}, "baseline_done": False}


def save_state(st):
    os.makedirs(STATE_DIR, exist_ok=True)
    for _ in range(5):
        try:
            save_json(st, STATE_FILE); return
        except PermissionError:
            time.sleep(1)


def csv_row(fields):
    try:
        new = not os.path.exists(CSV_LOG)
        with open(CSV_LOG, "a", encoding="utf-8-sig") as f:
            if new:
                f.write("זמן,מקור,שיעור,שלב,פרטים\n")
            f.write(",".join('"' + str(x).replace('"', "'") + '"' for x in fields) + "\n")
    except Exception:
        pass


# מילים שלא נכנסות לשם התיקייה (שם הדובר בעברית ובאנגלית): מההגדרות
_SLUG_SKIP = {w.lower() for w in (SPEAKER_NAME + " " + " ".join(cfg("site.speaker_name_words_en", []))).split()} | {"|"}


def slugify(title, n=5):
    t = re.sub(r"[\\/:*?\"<>|\[\]{}()#@!،,.;'\u05f4\u05f3]+", " ", title)
    t = re.sub(r"\s+", " ", t).strip()
    words = [w for w in t.split() if w.lower() not in _SLUG_SKIP]
    return "-".join(words[:n])[:40] or "שיעור"


# ---------- שער שבת וחג ----------
# השרת זורק בשקט פריטים שמגיעים בשבת/חג. כדי שרילסים לא יאבדו ושלא יעבדו בשבת: לא מתחילים שיעור חדש מ-90 דקות לפני הדלקת
# נרות, לא שולחים לוובהוק מ-15 דקות לפני, עד 10 דקות אחרי ההבדלה. זמני ירושלים מ-Hebcal (כולל ערבי חג; c=on מחזיר candles/havdalah).
_GATE_CACHE = {}


def shabbat_closed(margin_min):
    now = datetime.datetime.now().astimezone()
    try:
        key = now.date().isoformat()
        if key not in _GATE_CACHE:
            u = (f"https://www.hebcal.com/hebcal?v=1&cfg=json&maj=on&c=on&M=on&geonameid={cfg('shabbat.geonameid', 281184)}"
                 f"&start={now.date() - datetime.timedelta(days=3)}&end={now.date() + datetime.timedelta(days=3)}")
            d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read())
            ev = [(it["category"], datetime.datetime.fromisoformat(it["date"])) for it in d.get("items", []) if it.get("category") in ("candles", "havdalah") and "T" in it.get("date", "")]
            _GATE_CACHE[key] = sorted(ev, key=lambda x: x[1])
        ev = _GATE_CACHE[key]
    except Exception as e:  # noqa: BLE001
        log(f"שער שבת: Hebcal לא זמין ({str(e)[:80]}); בשישי-שבת סגור ליתר ביטחון")
        return now.weekday() in (4, 5)
    for i, (cat, t) in enumerate(ev):
        if cat != "candles":
            continue
        hav = next((t2 for c2, t2 in ev[i + 1:] if c2 == "havdalah"), None)
        if hav and t - datetime.timedelta(minutes=margin_min) <= now <= hav + datetime.timedelta(minutes=10):
            return True
    return False


# ---------- סודות ----------
def webhook_config():
    url, key = cfg("n8n.webhooks.reels_ready", "") or None, None
    try:
        sec = vault_secrets()
        url = url or sec.get(secret_name("reels_webhook_url", "") or "-")
        key = sec.get(secret_name("reels_webhook_key", secret_name("n8n_webhook_token", "")) or "-")
        sec = None
    except Exception:
        pass
    if not (url and key) and os.path.exists(WEBHOOK_LOCAL):
        j = load_json(WEBHOOK_LOCAL); url, key = j.get("url"), j.get("key")
    return url, key


# ---------- מקורות ----------
def static_picture(path, start=60, seconds=240):
    """תמונה קבועה? מודד תנועה בין פריימים (ממוצע הפרש בהירות, פריים לשנייה, 320px). נמדד על 4 הקלטות:
    רדיו עם תמונה אחת 0.004 / 1.09 (חציון), שיעור אמיתי עם מצלמה קבועה 3.4 / 6.6. חילופי סצנה לא מבדילים (גם מצלמה קבועה = 0)."""
    try:
        r = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(start), "-t", str(seconds), "-i", path, "-vf",
                            "fps=1,scale=320:-1,format=gray,tblend=all_mode=difference,signalstats,metadata=print:key=lavfi.signalstats.YAVG", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
        vals = sorted(float(m) for m in re.findall(r"YAVG=([0-9.]+)", r.stderr))
        if len(vals) < 30:
            return False, {"n": len(vals)}
        med = vals[len(vals) // 2]; p90 = vals[int(len(vals) * 0.9)]
        return (med < 1.5 and p90 < 5.0), {"n": len(vals), "median": round(med, 3), "p90": round(p90, 3)}
    except Exception as e:  # noqa: BLE001
        log(f"  בדיקת תמונה קבועה נכשלה: {str(e)[:120]}"); return False, {"error": str(e)[:100]}


def radio_info(title):
    """שם התוכנית מהכותרת, לרילס הרדיו."""
    for part in re.split(r"\s*\|\s*", title):
        for prog in RADIO_PROGRAMS:
            if prog in part:
                return prog
    return "תוכנית רדיו"


def scan_drive(st):
    """קבצי וידאו ב-1-מקור מעל 10 דקות שגודלם יציב בין שתי סריקות."""
    found = []
    if not os.path.isdir(SRC_DIR):
        log("כונן G: לא זמין (Google Drive Desktop?)"); return found
    seen = st["seen_drive"]
    for name in os.listdir(SRC_DIR):
        # קובץ טקסט עם קישור יוטיוב (כך מוסבר לצוות ב"קרא-אותי") נכנס לתור כמו סרטון מהערוץ, גם אם הוא ישן
        if name.lower().endswith(".txt") and not name.startswith(("תבנית", "קרא")):
            rec = seen.get(name)
            if rec and rec.get("done"):
                continue
            try:
                m = re.search(r"(?:youtu\.be/|[?&]v=|/live/|/shorts/)([A-Za-z0-9_-]{11})", open(os.path.join(SRC_DIR, name), encoding="utf-8", errors="replace").read())
            except OSError:
                continue
            if not m:
                seen[name] = {"done": True, "skip": "no-link"}; continue
            vid = m.group(1)
            _st, d, title = video_info(vid)
            if d < MIN_SECONDS:
                seen[name] = {"done": True, "skip": f"link {vid}: {d:.0f}s"}; log(f"קובץ קישור {name}: הסרטון קצר מ-10 דקות או לא זמין, מדלג"); continue
            seen[name] = {"done": False, "link": vid}
            st["seen_youtube"][vid] = dict(st["seen_youtube"].get(vid, {}), title=title, duration=d, done=False, from_drive=name)
            found.append({"source": "youtube", "key": "yt:" + vid, "url": f"https://www.youtube.com/watch?v={vid}", "title": title or vid, "duration": d, "name": vid, "drive_txt": name})
            continue
        if not name.lower().endswith(VIDEO_EXT):
            continue
        p = os.path.join(SRC_DIR, name)
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        rec = seen.get(name)
        if rec and rec.get("done"):
            continue
        if not rec or rec.get("size") != size:
            seen[name] = {"size": size, "first": time.time(), "done": False}
            continue
        if time.time() - rec.get("first", 0) < 120:
            continue  # ממתינים שיציב לפחות 2 דקות
        try:
            dur = probe(p)["duration"]
        except Exception as e:
            log(f"לא ניתן לקרוא {name}: {e}"); rec["done"] = True; rec["skip"] = "unreadable"; continue
        if dur < MIN_SECONDS:
            rec["done"] = True; rec["skip"] = f"short {dur:.0f}s"; log(f"מדלג (קצר מ-10 דקות): {name}"); continue
        found.append({"source": "drive", "key": "drive:" + name, "path": p, "title": os.path.splitext(name)[0], "duration": dur, "name": name})
    return found


def scan_youtube(st):
    """סרטונים אחרונים בערוץ; מעל 10 דקות; לא שידור חי פעיל ולא בעיבוד."""
    found = []
    lines = []
    # שידורים חיים (וה-VOD שלהם) יושבים בלשונית streams, לא ב-videos. סורקים את שתיהן.
    for tab in ("videos", "streams"):
        try:
            r = subprocess.run(["yt-dlp"] + YTDLP_SSL + ["--flat-playlist", "--playlist-end", "20",
                                "--print", "%(id)s\t%(duration)s\t%(live_status)s\t%(title)s", f"https://www.youtube.com/channel/{CHANNEL}/{tab}"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
            lines += [l for l in r.stdout.splitlines() if "\t" in l]
        except Exception as e:
            log(f"yt-dlp ({tab}) נכשל: {e}")
    if not lines:
        log("yt-dlp החזיר רשימה ריקה; ממשיכים"); return found
    seen = st["seen_youtube"]
    LIVE = ("is_live", "is_upcoming", "post_live")
    now = time.time()
    done_ids = set()
    for l in lines:
        vid, dur, live, title = (l.split("\t", 3) + ["", "", ""])[:4]
        if vid in done_ids:
            continue
        done_ids.add(vid)
        rec = seen.get(vid)
        if rec and rec.get("done"):
            continue
        try:
            d = float(dur) if dur not in ("NA", "", "None") else 0.0
        except ValueError:
            d = 0.0
        status, info = live, None
        # הרשימה השטוחה אומרת was_live גם כשיוטיוב עוד מעבד את ה-VOD (post_live); בודקים את הסרטון עצמו לפני שמתחילים.
        # מאותה קריאה לוקחים גם את הכותרת: בדף הסרטון היא בעברית, וברשימה היא חוזרת לפעמים מתורגמת לאנגלית .
        if status not in LIVE and MIN_SECONDS <= d <= MAX_SECONDS and not (rec and rec.get("baseline_pending")):
            info = video_info(vid)
            if info[0] in LIVE:
                status = info[0]
        if status in ("is_live", "is_upcoming"):
            seen[vid] = {"title": title, "done": False, "wait": status}; continue   # לחזור כשיהיה VOD
        if status == "post_live":
            # המתנה שקטה ובלי גבול גרמה להקלטה לחכות ימים למרות שכבר אפשר היה להוריד אותה.
            since = rec.get("wait_since") if (rec and rec.get("wait") == "post_live" and rec.get("wait_since")) else now
            new = dict(rec or {}, title=title, done=False, wait="post_live", wait_since=since)
            seen[vid] = new
            waited = now - since
            ready = False
            if waited >= POST_LIVE_TRY_AFTER:
                ok, d2, t2 = video_info(vid, simulate=True)
                if ok == "ready" and MIN_SECONDS <= d2 <= MAX_SECONDS:
                    log(f"יוטיוב {vid}: עדיין מסומן post_live אחרי {waited/60:.0f} דקות, אבל הסרטון כבר ניתן להורדה. מתחילים: {(t2 or title)[:60]}")
                    d, title, ready = d2, (t2 or title), True
            if not ready:
                if now - new.get("last_log", 0) >= 3600:
                    log(f"יוטיוב {vid}: עדיין post_live ({waited/60:.0f} דקות), ממתינים ל-VOD: {title[:60]}"); new["last_log"] = now
                if waited >= POST_LIVE_ALERT_AFTER and not new.get("alerted"):
                    alert(f"אפיק הרילסים: השיעור «{title[:70]}» מחכה כבר {waited/3600:.0f} שעות שיוטיוב יסיים לעבד את השידור החי, ועדיין אי אפשר להוריד אותו. "
                          f"אפשר להריץ ידנית: lecture_auto.py --once {vid}", key="post_live:" + vid,
                          group_text=f"ℹ️ השיעור «{title.split('|')[0].strip()[:80]}» עלה ליוטיוב, אבל יוטיוב עדיין מעבד את השידור החי כבר {waited/3600:.0f} שעות, "
                                     "ולכן אי אפשר להפיק ממנו רילסים בינתיים. המערכת ממשיכה לבדוק לבד כל 10 דקות, והרילסים יגיעו לכאן כשהסרטון יהיה זמין.")
                    new["alerted"] = True
                continue
        if d <= 0:
            seen[vid] = {"title": title, "done": False, "wait": "no-duration"}; continue
        if d < MIN_SECONDS or d > MAX_SECONDS:
            seen[vid] = {"title": title, "done": True, "skip": f"{d:.0f}s"}; continue
        if not HEB_RE.search(title or ""):
            if info is None:
                info = video_info(vid)
            if HEB_RE.search(info[2] or ""):
                title = info[2]
        elif info and HEB_RE.search(info[2] or ""):
            title = info[2]
        seen[vid] = dict(seen.get(vid, {}), title=title, duration=d, done=False)
        found.append({"source": "youtube", "key": "yt:" + vid, "url": f"https://www.youtube.com/watch?v={vid}", "title": title, "duration": d, "name": vid})
    return found


def video_info(vid, simulate=False):
    """(מצב, אורך בשניות, כותרת) מדף הסרטון עצמו. simulate=True: בודק גם שיש פורמט להורדה, ואז המצב "ready" כשאפשר להוריד."""
    try:
        cmd = ["yt-dlp"] + YTDLP_SSL + (["--simulate", "-f", YT_FORMAT] if simulate else ["--skip-download"]) + \
              ["--print", "%(live_status)s\t%(duration)s\t%(title)s", f"https://www.youtube.com/watch?v={vid}"]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        line = next((x for x in reversed(r.stdout.strip().splitlines()) if "\t" in x), "")
        stt, dur, title = (line.split("\t", 2) + ["", ""])[:3]
        try:
            d = float(dur) if dur not in ("NA", "", "None") else 0.0
        except ValueError:
            d = 0.0
        if simulate:
            return ("ready" if (r.returncode == 0 and d > 0) else stt), d, title
        return stt, d, title
    except Exception:  # noqa: BLE001
        return "", 0.0, ""


# ---------- עיבוד ----------
def run_step(args, label, cwd=None, ok=(0,), timeout=7200):
    log(f"  > {label}")
    r = subprocess.run([PY, "-I", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    tail = (r.stdout or "").strip().splitlines()[-1:] if r.stdout else []
    if tail:
        log("    " + tail[0][:160])
    if r.returncode not in ok:
        raise RuntimeError(f"{label}: קוד {r.returncode}: " + ((r.stdout or "")[-400:] + (r.stderr or "")[-600:]).strip())
    return r.stdout


def deliver(path, sub):
    out = run_step([os.path.join(SCRIPTS, "deliver.py"), path, "--format", "שיעורים", "--sub", sub, "--timeout", "1800"], f"מסירה: {os.path.basename(path)}", ok=(0, 1))
    m = re.search(r"https://drive\.google\.com/file/d/([^/]+)/", out or "")
    return (m.group(0) if m else None), ("תוצאה: PASS" in (out or "") or "PASS" in (out or ""))


class GatedError(Exception):
    """השרת דחה בגלל שבת/חג: לא לסמן כנשלח, לנסות אחרי ההבדלה."""


def post_webhook(url, key, body):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json; charset=utf-8", WEBHOOK_HEADER: key,
                                                                          "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8", "replace")
    # השרת מחזיר JSON: {"ok":true,...} / {"ok":false,"gated":true,...} (שבת) / {"ok":false,"error":...}
    try:
        j = json.loads(raw) if raw.strip() else {}
    except ValueError:
        j = {}
    if j.get("gated"):
        raise GatedError(j.get("reason", "שבת/חג") + " · " + str(j.get("nextOpenAt", "")))
    if j and j.get("ok") is False:
        raise RuntimeError("השרת דחה: " + str(j.get("error", j))[:200])
    return 200


def process(item, st, no_webhook):
    key = item["key"]
    rec = st["items"].setdefault(key, {"title": item["title"], "source": item["source"], "status": "new", "created": datetime.datetime.now().isoformat(timespec="seconds")})
    slug = slugify(item["title"])
    date = datetime.date.today().isoformat()
    work = rec.get("work") or os.path.join(WORK_ROOT, f"שיעור-{slug}-{date}")
    slug = rec.get("slug") or slug
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})$", work)
    if m_date:
        date = m_date.group(1)   # התאריך של תיקיית העבודה, גם כשממשיכים ביום אחר (שמות הקבצים ותת-התיקייה בדרייב נשארים זהים)
    rec["work"] = work; rec["slug"] = slug
    save_state(st)
    log(f"מעבד שיעור: «{item['title']}» ({item['source']}, {item['duration']/60:.0f} דק') → {work}")
    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], "התחלה", f"{item['duration']/60:.0f} דק'"])
    src = item.get("url") or item["path"]
    # 1. הכנה
    if not os.path.exists(os.path.join(work, "מועמדים.md")):
        # --work: אותה תיקייה גם בניסיון חוזר למחרת (תיקייה חדשה לפי התאריך גרמה להמשך לחפש בתיקייה הישנה)
        run_step([os.path.join(SCRIPTS, "lecture_prepare.py"), src, "--name", slug, "--work", work, "--title", item["title"]],
                 "הכנה (הורדה/העתקה, תמלול, תיקון, הפרדת דוברים, מועמדים)")
    rec["status"] = "prepared"; save_state(st)
    # 1ב. תוכנית רדיו? לפי הכותרת, או לפי תמונה קבועה בקובץ (בערוצים רבים חלק ניכר מההקלטות הוא רדיו עם תמונה אחת)
    if "format" not in rec:
        by_title = bool(RADIO_RE.search(item["title"]))
        lecture_file = os.path.join(work, "lecture.mp4")
        static, motion = (static_picture(lecture_file) if os.path.exists(lecture_file) else (False, {}))
        rec["format"] = "radio" if (by_title or static) else "video"
        rec["radio_detect"] = {"title": by_title, "static": static, "motion": motion}
        if rec["format"] == "radio":
            rec["program"] = radio_info(item["title"])
            log(f"  זוהתה תוכנית רדיו ({'כותרת' if by_title else ''}{'+' if by_title and static else ''}{'תמונה קבועה' if static else ''}): «{rec['program']}» → רילס שידור")
            csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], "זוהה רדיו", rec["program"]])
        save_state(st)
    # 2. בחירה
    # הבחירה מחזירה N_REELS קטעים מדורגים + עתודה, אחרי בודק שני וסבב השלמה (select_highlights.py)
    sel_args = [os.path.join(SCRIPTS, "select_highlights.py"), work, "--n", str(N_REELS), "--reserve", str(RESERVE)]
    if not os.path.exists(os.path.join(work, "קטעים.json")):
        run_step(sel_args, "בחירת קטעים (קלוד + בודק שני)", ok=(0, 2), timeout=3600)
    segs = load_json(os.path.join(work, "קטעים.json"))["segments"]
    if len(segs) < MIN_REELS:
        log(f"  רק {len(segs)} קטעים עברו את הבדיקות; מנסים את הבחירה פעם נוספת")
        run_step(sel_args, "בחירת קטעים (ניסיון שני)", ok=(0, 2), timeout=3600)
        segs = load_json(os.path.join(work, "קטעים.json"))["segments"]
    if len(segs) < MIN_REELS:
        raise RuntimeError(f"נבחרו רק {len(segs)} קטעים ראויים (הרצפה {MIN_REELS}); לבדוק ידנית את קטעים.md")
    n_primary = min(len(segs), N_REELS)
    if n_primary < N_REELS:
        log(f"  הבודק השני השאיר {n_primary} קטעים ראויים (במקום {N_REELS}); מפיקים אותם ולא ממלאים בקטעים שנפסלו")
    rec["status"] = "selected"; rec["segments"] = n_primary; save_state(st)
    # הודעת פתיחה לקבוצה: "עלה שיעור חדש... בעוד כך וכך זמן יישלחו לכאן N רילסים", עם הכותרת והקישור
    if not rec.get("start_sent") and not (DRY or no_webhook):
        url0, wkey0 = webhook_config()
        if url0 and wkey0:
            eta = int(round(2 + 2.5 * n_primary + 1.2 * n_primary))   # הפקה (~2.5 דק' לרילס, עם תמלול שני) + שליחה (רילס לדקה) + מסירה
            body0 = {"kind": "lecture_start", "title": item["title"], "url": item.get("url", ""), "reelCount": n_primary, "format": rec.get("format", "video"),
                     "etaMinutes": max(10, eta), "source": "video-dept-reels"}
            try:
                post_webhook(url0, wkey0, body0); rec["start_sent"] = datetime.datetime.now().isoformat(timespec="seconds")
                log(f"  הודעת פתיחה נשלחה לקבוצה ({n_primary} רילסים, כ-{body0['etaMinutes']} דקות)"); save_state(st)
            except Exception as e:  # noqa: BLE001
                log(f"  הודעת הפתיחה נכשלה: {str(e)[:150]}")
    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], "נבחרו קטעים", len(segs)])
    # 3. הפקה (אם reels.json כבר קיים ויש בו רילסים תקינים, לא מפיקים שוב; --once --reproduce מכריח)
    rj = os.path.join(work, "reels.json")
    date = rec.setdefault("date", date)   # אותו תאריך בשמות הקבצים גם כשההפקה ממשיכה למחרת
    pbase = [os.path.join(SCRIPTS, "produce_reels.py"), work, "--lecture-slug", slug, "--date", date, "--lecture-title", item["title"]]
    if rec.get("format") == "radio":
        # שמע אולפן נקי: בלי Demucs; HyperFrames במקום חיתוך פנים (radio_reel.py)
        pbase += ["--radio", "--program", rec.get("program", ""), "--footer-right", RADIO_FOOTER, "--no-demucs"]
    label = "הפקת רילסים" + (" (פורמט רדיו)" if rec.get("format") == "radio" else "")

    def usable(r):
        """רילס שאפשר לשלוח: עבר את בקרת האיכות, הקובץ קיים, ולא יצא קצר מדי אחרי קיצור ההפסקות."""
        d = float(r.get("duration") or 0)   # 0 = האורך לא נרשם: לא פוסלים בגללו
        return r.get("verify") == "PASS" and os.path.exists(r.get("file", "")) and (d == 0 or d >= MIN_FINAL_SEC)

    def load_reels():
        return load_json(rj)["reels"] if os.path.exists(rj) else []

    have = [x for x in load_reels() if x.get("verify") == "PASS" and os.path.exists(x.get("file", ""))]
    if not have or REPRODUCE:
        run_step(pbase + ["--only"] + [str(i) for i in range(1, n_primary + 1)], label, ok=(0, 2))
    else:
        log(f"  > הפקה: {len(have)} רילסים תקינים כבר קיימים, מדלג")
    reels = load_reels()
    for r in reels:
        if r.get("verify") == "PASS" and not usable(r):
            log(f"  רילס {r['n']} יצא {float(r.get('duration') or 0):.0f} שניות אחרי קיצור ההפסקות (פחות מ-{MIN_FINAL_SEC}): לא נשלח")
    # עתודה: קטע שנכשל בהפקה או יצא קצר מדי מוחלף בקטע הבא בדירוג 
    nxt = n_primary + 1
    while sum(1 for r in reels if usable(r)) < n_primary and nxt <= len(segs):
        if not any(r.get("n") == nxt for r in reels):
            log(f"  מפיק קטע עתודה {nxt} במקום רילס שנפל")
            run_step(pbase + ["--only", str(nxt)], label + f" (עתודה {nxt})", ok=(0, 2))
            reels = load_reels()
        nxt += 1
    good = [r for r in reels if usable(r)][:N_REELS]
    if not good:
        raise RuntimeError("אף רילס לא עבר את בקרת האיכות; לבדוק את reels.json")
    rec["status"] = "produced"; rec["reels_ok"] = len(good); save_state(st)
    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], "הופקו", f"{len(good)}/{len(reels)}"])
    # 4. מסירה לדרייב (גם התמלול והקטעים)
    sub = f"{slug}-{date}"
    for fn in ("תמלול.txt", "קטעים.md", "מועמדים.md"):
        p = os.path.join(work, fn)
        if os.path.exists(p):
            run_step([os.path.join(SCRIPTS, "deliver.py"), p, "--format", "שיעורים", "--sub", sub, "--no-wait"], f"מסירה: {fn}", ok=(0, 1))
    sent = rec.setdefault("sent", {})
    url, wkey = (None, None) if (no_webhook or DRY) else webhook_config()
    if not (no_webhook or DRY) and not (url and wkey):
        log("  אין כתובת/מפתח לוובהוק הרילסים (כספת או קובץ מקומי); הרילסים נמסרו לדרייב בלבד")
    n_sent_total = 0
    for pos, r in enumerate(good, 1):
        n = r["n"]
        if ONLY_REEL and n != ONLY_REEL:
            continue
        prev_sent = sent.get(str(n), {})
        if prev_sent.get("code") == 200 and (prev_sent.get("with_bio") or not REFRESH):   # "dry"/"no-webhook" = עוד לא נשלח באמת
            n_sent_total += 1
            continue
        if n_sent_total >= SEND_MAX:
            log(f"  רילס {n}: נשאר בדרייב כעתודה (נשלחו כבר {SEND_MAX}, מכסת יוטיוב)"); continue
        link = prev_sent.get("drive") if REFRESH else None   # ברענון: אותו קישור בדיוק (השרת מזהה את הפריט לפי מזהה הדרייב)
        if not link:
            link, _ = deliver(r["file"], sub)
        if not link:
            log(f"  רילס {n}: אין עדיין קישור דרייב, ננסה בריצה הבאה"); continue
        r["drive"] = link
        lecture_title = item["title"]
        # הביו (caption = מה שעולה לרשתות): נכתב בצינור מתוך התמלול של הרילס (write_bio.py + bio-lessons.txt):
        # "ביו חזק על הרילס מתוך עריכה של התמלול שלו, שמתאים לרשתות ולדובר, מבוסס מאוד על הנאמר ברילס"; בלי "מתוך השיעור".
        bios = rec.setdefault("bios", {})
        if str(n) not in bios:
            try:
                txt_file = os.path.join(work, f"reel{n}-final-text.txt")
                bios[str(n)] = write_bio(open(txt_file, encoding="utf-8").read(), r["title"], lecture_title)
                open(os.path.join(work, f"reel{n}-bio.txt"), "w", encoding="utf-8").write(bios[str(n)] + "\n")
                log(f"  רילס {n}: ביו נכתב ({len(bios[str(n)])} תווים)"); save_state(st)
            except Exception as e:  # noqa: BLE001
                log(f"  רילס {n}: כתיבת הביו נכשלה ({str(e)[:150]}); לא נשלח, ננסה בריצה הבאה"); continue
        if url and wkey:
            clean_lecture = re.split(r"\s*\|\s*", lecture_title)[0].strip()
            # note = כל מה שלא עולה לרשתות (מוצג בקבוצה מתחת לקו): מתוך איזה שיעור, למה נבחר, סוג ואורך
            note = (f"📍 מתוך השיעור «{clean_lecture}» (דקה {int(r['start'])//60:02d}:{int(r['start'])%60:02d})\n"
                    f"ℹ️ למה נבחר: {r.get('why', '').strip()}\n"
                    f"🏷️ {r.get('type', '')} · {r.get('duration', 0):.0f} שניות")
            body = {"driveUrl": link, "title": r["title"][:80], "caption": bios[str(n)], "note": note[:700],
                    "lecture": lecture_title, "reelIndex": pos, "reelTotal": len(good), "source": "video-dept-reels"}   # pos: מספר רציף בקבוצה גם כשקטע עתודה החליף רילס
            if shabbat_closed(15):
                log(f"  רילס {n}: שבת/חג, לא שולחים עכשיו (ננסה אחרי ההבדלה)"); break
            try:
                code = post_webhook(url, wkey, body)
                sent[str(n)] = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "code": code, "drive": link, "with_bio": True,
                                **({"refreshed": True} if prev_sent.get("code") == 200 else {})}
                n_sent_total += 1
                log(f"  רילס {n} נשלח לוובהוק ({code}): {r['title']}")
                csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], f"נשלח רילס {n}", r["title"]])
            except GatedError as e:
                log(f"  רילס {n}: השרת סגור (שבת/חג: {e}); לא נשלח, ממשיכים אחרי ההבדלה"); break
            except Exception as e:  # noqa: BLE001
                log(f"  רילס {n}: שליחה לוובהוק נכשלה: {str(e)[:200]}")
            save_state(st)
            time.sleep(WEBHOOK_GAP)
        else:
            sent[str(n)] = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "code": "dry" if DRY else "no-webhook", "drive": link}
            save_state(st)
    pending = [r["n"] for r in good if not (sent.get(str(r["n"]), {}).get("code") == 200 or (DRY or no_webhook))]
    if pending:
        # שבת, ביו שנכשל או קישור שעוד לא מוכן: הפריט נשאר פתוח והריצה הבאה תשלים 
        rec["status"] = "pending_send"; save_state(st)
        log(f"  נשארו לשליחה: {pending}; הריצה הבאה תשלים"); return False
    # הודעת סיום לקבוצה: הסתיים התהליך, אפשר לסמן 👍, ואיך מדייקים את הפורמט
    if not rec.get("done_sent") and not (DRY or no_webhook) and url and wkey and not shabbat_closed(15):
        clean_lecture = re.split(r"\s*\|\s*", item["title"])[0].strip()
        NL = chr(10)
        text = (f"✅ הסתיים תהליך העיבוד והשליחה של {len(good)} הרילסים מתוך השיעור «{clean_lecture}»." + NL + NL
                + "אפשר לסמן 👍 על כל רילס שמתאים לפרסום, והוא יעלה לכל הרשתות של " + SPEAKER_SHORT + "." + NL + NL
                + "רוצים לדייק את הפורמט (בחירת הקטעים, הכותרות, הביו, העריכה)? פתחו סשן חדש בקלוד במחשב העריכה וכתבו לו:" + NL
                + f"*{REFINE_PHRASE}*")
        # מילים שלא היו ברורות בתמלול לא עולות לכתוביות (נשמעות בסרטון); הצוות יודע איפה לבדוק
        hidden_lines = [f"רילס {p}: «{' | '.join(r['hidden'])}»" for p, r in enumerate(good, 1) if r.get("hidden")]
        if hidden_lines:
            text += NL + NL + "🔎 מילים שלא היו ברורות בתמלול והוסתרו מהכתוביות (הן נשמעות בסרטון, כדאי להאזין שם):" + NL + NL.join(hidden_lines)
        try:
            post_webhook(url, wkey, {"kind": "lecture_done", "text": text, "title": item["title"], "reelCount": len(good), "source": "video-dept-reels"})
            rec["done_sent"] = datetime.datetime.now().isoformat(timespec="seconds"); log("  הודעת סיום נשלחה לקבוצה")
        except Exception as e:  # noqa: BLE001
            log(f"  הודעת הסיום נכשלה: {str(e)[:150]}")
    rec["status"] = "done"; rec["finished"] = datetime.datetime.now().isoformat(timespec="seconds"); save_state(st)
    log(f"סיום: «{item['title']}»: {len(good)} רילסים" + ("" if DRY else " נשלחו לקבוצה (ממתינים ל-👍)"))
    csv_row([datetime.datetime.now().isoformat(timespec="seconds"), item["source"], item["title"], "סיום", f"{len(good)} רילסים"])
    return True


# ---------- בקשות מהקבוצה : תיקון כתוביות לרילס, שיעור לפי קישור יוטיוב, הערות ללמידה ----------
# הראוטר בשרת רושם בטבלת בקשות הרילסים תגובה (ריפליי) על רילס שהגיע מהמחשב (type=fix) וקישור יוטיוב (type=lecture).
# כאן מושכים את התור בכל ריצה, כמו תור התיקונים של ההלכה היומית. הכתובת: n8n.webhooks.reels_queue בהגדרות או queue_url בקובץ הסודות המקומי, אותו מפתח.
FEEDBACK_FILE = os.path.join(STATE_DIR, "feedback.jsonl")


def queue_call(suffix="", body=None):
    wl = load_json(WEBHOOK_LOCAL) if os.path.exists(WEBHOOK_LOCAL) else {}
    q, key = cfg("n8n.webhooks.reels_queue", "") or wl.get("queue_url"), wl.get("key")
    if q and not key:
        key = webhook_config()[1]
    if not (q and key):
        return None
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(q + suffix, data=data, method="POST" if data is not None else "GET",
                                 headers={"Content-Type": "application/json; charset=utf-8", WEBHOOK_HEADER: key, "Accept": "application/json",
                                          "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8", "replace") or "{}")


def queue_ack(rid, status, **extra):
    if DRY:
        log(f"  [dry-run] ack {status} לבקשה {rid}"); return True
    try:
        j = queue_call("/ack", dict({"id": int(rid), "status": status}, **{k: v for k, v in extra.items() if v not in (None, "")}))
        ok = bool(j and j.get("ok"))
        log(f"  ack {status} לבקשה {rid}: {'התקבל' if ok else str(j)[:120]}")
        return ok
    except Exception as e:  # noqa: BLE001
        log(f"  ack {status} לבקשה {rid} נכשל: {str(e)[:120]}"); return False


def find_sent_reel(st, file_id):
    """הרילס במחשב לפי מזהה הקובץ בדרייב שנשלח לשרת. מחזיר (key, rec, n) או (None, None, None)."""
    if not file_id:
        return None, None, None
    for key, rec in st.get("items", {}).items():
        for n, s in (rec.get("sent") or {}).items():
            if file_id in str(s.get("drive", "")):
                return key, rec, n
    return None, None, None


def handle_fix_request(st, r, handled):
    rid, text = str(r["id"]), str(r.get("text") or "").strip()
    title = str(r.get("title") or "")
    key, rec, n = find_sent_reel(st, str(r.get("driveFileId") or ""))

    def finish(status, **extra):
        if title.lower().startswith("zz"):
            extra["silent"] = True   # שורת בדיקה: בלי הודעה בקבוצה
        acked = queue_ack(rid, status, type="fix", title=extra.pop("title", title), **extra)
        handled[rid] = {"status": status, "acked": acked, "at": datetime.datetime.now().isoformat(timespec="seconds"), "text": text[:200]}
        save_state(st)

    if not rec or not os.path.isdir(rec.get("work", "")):
        finish("failed", note="הרילס הזה כבר לא נמצא בתיקיית העבודה במחשב"); return
    n_int = int(re.sub(r"\D", "", n) or 0)
    queue_ack(rid, "taken", type="fix", title=title, silent=True)
    handled[rid] = {"status": "taken", "at": datetime.datetime.now().isoformat(timespec="seconds")}; save_state(st)
    log(f"בקשה {rid} מהקבוצה לרילס {n_int} של «{rec.get('title', '')[:50]}»: {text[:100]}")
    args = [PY, "-I", os.path.join(SCRIPTS, "reel_fix.py"), rec["work"], "--reel", str(n_int), "--messages", text]
    if rec.get("format") == "radio":
        args += ["--program", rec.get("program", ""), "--footer-right", RADIO_FOOTER]
    p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    m = re.search(r"^RESULT (\{.*\})\s*$", p.stdout or "", flags=re.M)
    res = json.loads(m.group(1)) if m else {}
    if p.returncode == 2:
        # לא תיקון כתוביות: הערה של הצוות על הרילס. נשמרת ללמידה (סיכום שבועי → highlight-lessons / bio-lessons באישור הצוות).
        with open(FEEDBACK_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": datetime.datetime.now().isoformat(timespec="seconds"), "who": r.get("who", ""), "lecture": rec.get("title", ""),
                                "reel": n_int, "reel_title": title, "text": text, "request": rid}, ensure_ascii=False) + "\n")
        log(f"  לא זוהה תיקון כתוביות: נרשם כהערה ללמידה ({FEEDBACK_FILE})")
        finish("feedback"); return
    if p.returncode != 0 or not res.get("ok"):
        finish("failed", note=("הגרסה המתוקנת לא עברה את בקרת האיכות" if res else "הרינדור נכשל") + ": " + ((p.stdout or "")[-150:] + (p.stderr or "")[-150:]).strip()[:200]); return
    m_date = re.search(r"(\d{4}-\d{2}-\d{2})$", rec["work"])
    sub = f"{rec.get('slug', 'שיעור')}-{m_date.group(1) if m_date else datetime.date.today().isoformat()}"
    link, _ = deliver(res["file"], sub)
    if not link:
        finish("failed", note="הגרסה המתוקנת הופקה אבל הקישור בדרייב עוד לא מוכן"); return
    new_title = res.get("title") or (rec.get("titles") or {}).get(n) or title
    applied = [f for f in res.get("fixes", []) if not f.startswith("@")] + (["כותרת חדשה: " + res["title"]] if res.get("title") else [])
    finish("done", title=new_title, appliedFixes=applied or ["תיקון כתוביות"], oldCore=str(r.get("core") or ""))
    try:
        url, wkey = webhook_config()
        bio = (rec.get("bios") or {}).get(n) or new_title
        post_webhook(url, wkey, {"driveUrl": link, "title": new_title[:80], "caption": bio, "note": "גרסה מתוקנת לפי תיקון מהקבוצה: " + " ; ".join(applied)[:300],
                                 "lecture": rec.get("title", ""), "source": "video-dept-reels"})
        prev = (rec.get("sent") or {}).get(n, {})
        rec["sent"][n] = dict(prev, at=datetime.datetime.now().isoformat(timespec="seconds"), code=200, drive=link, with_bio=True,
                              fixed_from=prev.get("drive"), fixes=(prev.get("fixes") or []) + applied)
        log(f"  גרסה מתוקנת v{res.get('version')} נשלחה לקבוצה: {new_title}")
    except Exception as e:  # noqa: BLE001
        log(f"  הגרסה המתוקנת הופקה אבל השליחה לשרת נכשלה: {str(e)[:150]}")
        alert(f"אפיק הרילסים: גרסה מתוקנת של «{new_title[:60]}» הופקה אבל לא נשלחה לקבוצה ({str(e)[:100]}). הקובץ: {res.get('file')}", key="fix-send:" + rid)
    save_state(st)


def process_group_queue(st):
    """מושך את בקשות הקבוצה. תיקונים מטופלים מיד; קישורי שיעור נכנסים לרשימת requested ומעובדים כמו שיעור חדש. מחזיר פריטי שיעור."""
    try:
        j = queue_call()
    except Exception as e:  # noqa: BLE001
        log(f"תור הבקשות מהקבוצה: לא נקרא ({str(e)[:120]})"); j = None
    handled = st.setdefault("requests", {})
    for r in (j or {}).get("requests", []) if isinstance(j, dict) else []:
        rid = str(r.get("id"))
        if rid in handled and handled[rid].get("status") != "taken":
            if not handled[rid].get("acked", True):   # אישור שלא הגיע לשרת בפעם הקודמת: שולחים שוב, בלי הודעה כפולה לקבוצה
                handled[rid]["acked"] = queue_ack(rid, handled[rid]["status"], type=r.get("type", ""), title=r.get("title", ""), silent=True)
            continue
        try:
            if r.get("type") == "fix":
                handle_fix_request(st, r, handled)
            elif r.get("type") in ("learn_ok", "learn_fix"):
                # סיכום הלמידה השבועי (reels_learn.py): 👍 על הודעת המסקנות = להחיל; תגובה עם תיקון = לעדכן לפי התיקון ולהחיל
                args = [PY, "-I", os.path.join(SCRIPTS, "reels_learn.py"), "--apply", str(r.get("core") or "")]
                if r.get("type") == "learn_fix":
                    args += ["--correction", str(r.get("text") or "")]
                log(f"בקשה {rid} מהקבוצה: {'תיקון למסקנות הלמידה' if r.get('type') == 'learn_fix' else 'אישור מסקנות הלמידה'} ({r.get('core')})")
                p = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200)
                ok_l = p.returncode == 0
                acked = queue_ack(rid, "done" if ok_l else "failed", type=r.get("type"), silent=True, note="" if ok_l else (p.stdout or p.stderr)[-150:])
                handled[rid] = {"status": "done" if ok_l else "failed", "acked": acked, "at": datetime.datetime.now().isoformat(timespec="seconds")}
                if not ok_l:
                    alert(f"אפיק הרילסים: החלת מסקנות הלמידה {r.get('core')} נכשלה: {(p.stdout or p.stderr)[-200:]}", key="learn:" + rid,
                          group_text="⚠️ לא הצלחתי להכניס את מסקנות הלמידה לכללים. התקלה נרשמה לבדיקה.")
            elif r.get("type") == "lecture":
                m = re.search(r"(?:youtu\.be/|[?&]v=|/live/|/shorts/)([A-Za-z0-9_-]{11})", str(r.get("url") or ""))
                vid = m.group(1) if m else ""
                stt, d, title = video_info(vid, simulate=True) if vid else ("", 0, "")
                prev = st["items"].get("yt:" + vid, {})
                if not vid or stt != "ready" or d < MIN_SECONDS:
                    note = "הסרטון קצר מ-10 דקות, או שיוטיוב עוד לא סיים לעבד אותו. אפשר לשלוח את הקישור שוב מאוחר יותר"
                    queue_ack(rid, "rejected", type="lecture", note=note); handled[rid] = {"status": "rejected", "at": datetime.datetime.now().isoformat(timespec="seconds")}
                elif d > MAX_SECONDS:
                    queue_ack(rid, "rejected", type="lecture", note="הסרטון ארוך מ-3 שעות"); handled[rid] = {"status": "rejected"}
                elif prev.get("status") == "done":
                    queue_ack(rid, "rejected", type="lecture", note="מהשיעור הזה כבר נשלחו רילסים לקבוצה"); handled[rid] = {"status": "rejected"}
                else:
                    st["seen_youtube"][vid] = dict(st["seen_youtube"].get(vid, {}), title=title, duration=d, done=False, requested=rid)
                    if vid not in st.setdefault("requested", []):
                        st["requested"].append(vid)
                    queue_ack(rid, "taken", type="lecture", silent=True)
                    handled[rid] = {"status": "taken", "vid": vid, "at": datetime.datetime.now().isoformat(timespec="seconds")}
                    log(f"בקשה {rid} מהקבוצה: שיעור לפי קישור {vid} ({d/60:.0f} דק') נכנס לתור: {title[:60]}")
        except Exception as e:  # noqa: BLE001
            log(f"בקשה {rid} מהקבוצה נכשלה: {str(e)[:300]}")
            queue_ack(rid, "failed", type=r.get("type", ""), title=r.get("title", ""), note=str(e)[:150])
            handled[rid] = {"status": "failed", "at": datetime.datetime.now().isoformat(timespec="seconds")}
        save_state(st)
    items = []
    for vid in list(st.get("requested", [])):
        rec = st["seen_youtube"].get(vid, {})
        if rec.get("done"):
            st["requested"].remove(vid); continue
        items.append({"source": "youtube", "key": "yt:" + vid, "url": f"https://www.youtube.com/watch?v={vid}", "title": rec.get("title") or vid,
                      "duration": float(rec.get("duration") or 0), "name": vid, "request_id": rec.get("requested")})
    return items


def main():
    global DRY, REPRODUCE, REFRESH, ONLY_REEL
    ap = argparse.ArgumentParser(description="אפיק רילסים מתוך שיעור")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--once"); ap.add_argument("--list", action="store_true")
    ap.add_argument("--no-webhook", action="store_true"); ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--reproduce", action="store_true", help="עם --once: להפיק מחדש גם אם reels.json קיים")
    ap.add_argument("--refresh", action="store_true", help="עם --once: לשלוח מחדש עם ביו רילסים שנשלחו בלי ביו (השרת מחליף את ההודעה)")
    ap.add_argument("--reel", type=int, default=0, help="עם --once: רק רילס מספר N")
    a = ap.parse_args()
    DRY = a.dry_run; REPRODUCE = a.reproduce; REFRESH = a.refresh; ONLY_REEL = a.reel
    os.makedirs(STATE_DIR, exist_ok=True)
    if os.path.exists(LOCK_FILE) and time.time() - os.path.getmtime(LOCK_FILE) < 4 * 3600:
        # נעילה של תהליך שכבר לא רץ (המחשב כובה, המשימה נהרגה) משתחררת מיד ולא חוסמת 4 שעות
        try:
            lock_pid = int(open(LOCK_FILE).read().strip() or 0)
        except Exception:  # noqa: BLE001
            lock_pid = 0
        if lock_pid and not pid_alive(lock_pid):
            log(f"נעילה ישנה של תהליך שכבר לא רץ ({lock_pid}): משחרר וממשיך")
        else:
            print("ריצה אחרת פעילה (running.lock), יוצא"); return
    open(LOCK_FILE, "w").write(str(os.getpid()))
    try:
        st = load_state()
        if a.once:
            o = a.once
            if o.startswith("http") or re.fullmatch(r"[A-Za-z0-9_-]{11}", o):
                vid = o.rsplit("=", 1)[-1].rsplit("/", 1)[-1]
                r = subprocess.run(["yt-dlp"] + YTDLP_SSL + ["--skip-download", "--print", "%(duration)s\t%(title)s", f"https://www.youtube.com/watch?v={vid}"],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                dur, title = (r.stdout.strip().split("\t", 1) + [vid])[:2]
                item = {"source": "youtube", "key": "yt:" + vid, "url": f"https://www.youtube.com/watch?v={vid}", "title": title, "duration": float(dur or 0), "name": vid}
            else:
                p = o if os.path.exists(o) else os.path.join(SRC_DIR, o)
                item = {"source": "drive", "key": "drive:" + os.path.basename(p), "path": p, "title": os.path.splitext(os.path.basename(p))[0], "duration": probe(p)["duration"], "name": os.path.basename(p)}
            if process(item, st, a.no_webhook) and not (DRY or a.no_webhook):
                # הרצה ידנית שהסתיימה מסמנת את הפריט כ"טופל", כדי שהסריקה הרגילה לא תעבד אותו שוב
                seen = st["seen_drive"] if item["source"] == "drive" else st["seen_youtube"]
                seen[item["name"]] = dict(seen.get(item["name"], {}), title=item["title"], done=True)
                save_state(st)
            return
        if shabbat_closed(90):
            log("שבת/חג (או פחות מ-90 דקות לפני): לא מתחילים עיבוד; ממשיכים אחרי ההבדלה") if datetime.datetime.now().minute < 10 else None
            return
        req_items = [] if (a.list or a.baseline) else process_group_queue(st)   # בקשות מהקבוצה קודמות לסריקה הרגילה
        drive_items = scan_drive(st)
        yt_items = scan_youtube(st)
        if not st.get("baseline_done") or a.baseline:
            for it in drive_items:
                if it["name"] in st["seen_drive"]:
                    st["seen_drive"][it["name"]]["done"] = True; st["seen_drive"][it["name"]]["skip"] = "baseline"
                if it.get("drive_txt"):
                    st["seen_drive"][it["drive_txt"]]["done"] = True; st["seen_youtube"][it["name"]]["done"] = True
            for it in yt_items:
                st["seen_youtube"][it["name"]]["done"] = True; st["seen_youtube"][it["name"]]["skip"] = "baseline"
            st["baseline_done"] = True; save_state(st)
            log(f"בסיס נרשם: {len(drive_items)} בדרייב, {len(yt_items)} ביוטיוב (לא מעובדים). מכאן והלאה רק חדשים.")
            return
        save_state(st)
        req_keys = {x["key"] for x in req_items}
        todo = req_items + [x for x in drive_items + yt_items if x["key"] not in req_keys]
        if a.list:
            print(json.dumps([{k: v for k, v in it.items() if k != "path"} for it in todo], ensure_ascii=False, indent=1)); return
        if not todo:
            return
        # ההלכה היומית קודמת. אם אפיק ההלכה עורך עכשיו סרטון (נעילה טרייה), לא מתחילים שיעור של חצי שעה על אותו כרטיס מסך;
        # הריצה הבאה (10 דקות) תתחיל אותו. שיעור שכבר רץ לא נעצר, ולאפיק היומי יש ניסיונות חוזרים.
        hal_lock = os.path.join(state_dir("halacha-auto"), "running.lock")
        try:
            if os.path.exists(hal_lock) and time.time() - os.path.getmtime(hal_lock) < 1800 and time.time() - os.path.getmtime(hal_lock) > 20:
                log("אפיק ההלכה היומית עורך עכשיו סרטון; השיעור יתחיל בריצה הבאה"); return
        except OSError:
            pass
        for it in todo[:1]:  # שיעור אחד לריצה (כ-25-40 דקות); השאר בריצה הבאה
            def close_item():
                (st["seen_drive"] if it["source"] == "drive" else st["seen_youtube"])[it["name"]]["done"] = True
                if it.get("drive_txt") and it["drive_txt"] in st["seen_drive"]:
                    st["seen_drive"][it["drive_txt"]]["done"] = True
            def ack_request(status, note=""):
                rid = it.get("request_id")
                if rid:
                    ok_ack = queue_ack(rid, status, type="lecture", note=note, silent=(status == "done"))
                    st.setdefault("requests", {})[str(rid)] = {"status": status, "acked": ok_ack, "at": datetime.datetime.now().isoformat(timespec="seconds")}
            try:
                if process(it, st, a.no_webhook):
                    close_item(); ack_request("done")
            except Exception as e:  # noqa: BLE001
                log(f"שגיאה בשיעור «{it['title']}»: {str(e)[:500]}")
                rec = st["items"].get(it["key"], {}); rec["status"] = "error"; rec["error"] = str(e)[:500]; rec["errors"] = rec.get("errors", 0) + 1
                if rec["errors"] >= 3:
                    close_item(); ack_request("failed", "העיבוד נכשל 3 פעמים")
                    # עד היום פריט נסגר בשקט אחרי 3 כשלונות. עכשיו: התראה, והודעת אמת לקבוצה אם כבר הובטחו לה רילסים.
                    alert(f"אפיק הרילסים: השיעור «{it['title'][:70]}» נכשל 3 פעמים ונסגר. השגיאה האחרונה: {str(e)[:200]}. "
                          f"אחרי בדיקה אפשר להריץ שוב: lecture_auto.py --once {it['name']}", key="failed:" + it["key"],
                          group_text="" if (rec.get("start_sent") or a.no_webhook) else
                          f"⚠️ לא הצלחתי להפיק רילסים מהשיעור «{it['title'].split('|')[0].strip()[:80]}». התקלה נרשמה לבדיקה, והרילסים יישלחו לכאן אחרי שהיא תתוקן.")
                    if rec.get("start_sent") and not rec.get("fail_notified") and not (DRY or a.no_webhook) and not shabbat_closed(15):
                        try:
                            url_f, key_f = webhook_config()
                            clean = re.split(r"\s*\|\s*", it["title"])[0].strip()
                            post_webhook(url_f, key_f, {"kind": "lecture_done", "title": it["title"], "reelCount": 0, "source": "video-dept-reels",
                                                        "text": f"⚠️ עדכון: הרילסים מהשיעור «{clean}» לא יגיעו בינתיים. ההפקה נתקלה בתקלה, והיא כבר נרשמה לבדיקה. "
                                                                "כשהתקלה תתוקן הרילסים יישלחו לכאן."})
                            rec["fail_notified"] = datetime.datetime.now().isoformat(timespec="seconds"); log("  הודעת עיכוב נשלחה לקבוצה")
                        except Exception as e2:  # noqa: BLE001
                            log(f"  הודעת העיכוב לקבוצה נכשלה: {str(e2)[:120]}")
                csv_row([datetime.datetime.now().isoformat(timespec="seconds"), it["source"], it["title"], "שגיאה", str(e)[:200]])
            save_state(st)
    finally:
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass


if __name__ == "__main__":
    main()
