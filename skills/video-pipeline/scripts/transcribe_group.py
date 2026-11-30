# -*- coding: utf-8 -*-
"""
transcribe_group.py - שכבת הקבוצה של "שליחה לתמלול" : קוראת את הקבוצה מ-WAHA, ולכל בקשה חדשה
(קישור יוטיוב, קישור לקובץ בדרייב, קובץ וידאו או שמע) מריצה את transcribe_request.py ומחזירה לקבוצה שני קובצי וורד.

🔴 ברירת המחדל היא ריצה יבשה: קוראת, מורידה, מתמללת ומפיקה, אבל לא שולחת כלום לקבוצה.
שליחה אמיתית רק כשקיים הקובץ live.flag בתיקיית המצב (יוצרים אותו רק אחרי שמערכת קודמת, אם יש, כובתה
ואחרי אישור המשתמש; שתי מערכות דולקות = שתי תשובות בקבוצה).

עובדים רק עם מה ששמור ב-WAHA (קריאת הודעות עם downloadMedia=false, והורדת המדיה של ההודעה הבודדת), במפתח המוגבל של סשן הקריאה מהכספת.

שימוש: python -I transcribe_group.py [--since-minutes N] [--only <message id>] [--limit 20]
  --since-minutes: בריצה יבשה בלבד, לטפל גם בהודעות מ-N הדקות האחרונות (ברירת מחדל: רק הודעות שהגיעו אחרי הריצה הראשונה).
"""
import os, sys, re, json, base64, time, argparse, datetime, subprocess, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WORK_ROOT, load_json, BWS, BWS_TOKEN_FILE, cfg, waha_base, waha_key_name, state_dir  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
GROUP = cfg("whatsapp.groups.transcribe")      # קבוצת "שליחה לתמלול"
SESSION = cfg("whatsapp.session_read")
WAHA = waha_base()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"
RLM = "‏"
STATE_DIR = state_dir("transcribe-group")
STATE_FILE = os.path.join(STATE_DIR, "state.json")
LOG_FILE = os.path.join(STATE_DIR, "transcribe-group.log")
LOCK_FILE = os.path.join(STATE_DIR, "running.lock")
LIVE_FLAG = os.path.join(STATE_DIR, "live.flag")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
WANTED_URL = re.compile(r"(youtube\.com|youtu\.be|drive\.google\.com|docs\.google\.com)", re.I)
MAX_MEDIA_MB = 2000
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXT_BY_MIME = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/3gpp": ".3gp", "video/webm": ".webm", "audio/ogg": ".ogg", "audio/mpeg": ".mp3",
               "audio/mp4": ".m4a", "audio/aac": ".aac", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/amr": ".amr", "audio/opus": ".opus"}
LIVE = False


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def vault_key():
    env = dict(os.environ, BWS_ACCESS_TOKEN=open(BWS_TOKEN_FILE, encoding="utf-8").read().strip())
    r = subprocess.run([BWS, "secret", "list", "-o", "json"], capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode != 0:
        raise SystemExit("קריאת הכספת נכשלה (bws)")
    for s in json.loads(r.stdout):
        if s.get("key") == waha_key_name(SESSION):
            return s["value"]
    raise SystemExit("אין מפתח בכספת לסשן " + SESSION)


def waha(path, key, body=None, timeout=120, raw=False):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    url = path if path.startswith("http") else WAHA + path
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",
                                 headers={"X-Api-Key": key, "Content-Type": "application/json; charset=utf-8", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        b = resp.read()
    return b if raw else json.loads(b.decode("utf-8", "replace") or "{}")


def send_text(key, text, reply_to=""):
    if not LIVE:
        log("  [יבש] הודעה שלא נשלחה: " + text.replace("\n", " / ")[:160]); return
    body = {"session": SESSION, "chatId": GROUP, "text": RLM + text}
    if reply_to:
        body["reply_to"] = reply_to
    waha("/api/sendText", key, body)


def send_docx(key, path, caption, reply_to=""):
    if not LIVE:
        log(f"  [יבש] קובץ שלא נשלח: {os.path.basename(path)} ({os.path.getsize(path) // 1024}KB) | {caption}"); return
    body = {"session": SESSION, "chatId": GROUP, "caption": RLM + caption,
            "file": {"mimetype": DOCX_MIME, "filename": os.path.basename(path), "data": base64.b64encode(open(path, "rb").read()).decode("ascii")}}
    if reply_to:
        body["reply_to"] = reply_to
    waha("/api/sendFile", key, body, timeout=300)


def pid_alive(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:  # noqa: BLE001
        return False


AUDIO_EXT = (".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac", ".wma", ".amr")
VIDEO_EXT = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".3gp", ".m4v", ".wmv", ".mpg", ".mpeg")
HINT = ("שולחים לכאן אחד מאלה, ואני מחזיר תמלול מלא וסיכום בשני קובצי וורד 📄\n"
        "• קישור לסרטון יוטיוב (סרטון בודד, לא פלייליסט)\n"
        "• קובץ וידאו או הקלטה ישירות לקבוצה\n"
        "• קישור לקובץ וידאו או שמע בגוגל דרייב (משותף ל\"כל מי שיש לו את הקישור\")")
HINT_FOLDER = ("זה קישור לתיקייה בדרייב, ואני יכול לתמלל רק קובץ בודד. בדרייב: לחיצה ימנית על הקובץ, \"שיתוף\", "
               "\"כל מי שיש לו את הקישור\", ולשלוח לכאן את הקישור של הקובץ עצמו.")
HINT_GAP = 600   # רמז שימוש לכל היותר פעם ב-10 דקות, כדי לא להציף את הקבוצה


def file_name(m):
    media = m.get("media") or {}
    msg = ((m.get("_data") or {}).get("Message") or {})
    doc = msg.get("documentMessage") or (msg.get("documentWithCaptionMessage") or {}).get("message", {}).get("documentMessage") or {}
    return str(media.get("filename") or doc.get("fileName") or doc.get("title") or "")


def classify(m):
    """מחזיר (סוג, ערך): ('media', None) / ('url', קישור) / ('hint', טקסט הרמז) / (None, None) = להתעלם בשקט.
    הכללים נלקחו מהמערכת הקודמת שרצה בשרת."""
    media = m.get("media") or {}
    mt = str(media.get("mimetype") or "").split(";")[0].strip().lower()
    ext = os.path.splitext(file_name(m))[1].lower()
    if m.get("hasMedia"):
        if mt.startswith("video/") or mt.startswith("audio/") or ext in AUDIO_EXT or ext in VIDEO_EXT:
            return "media", None          # כולל הודעה קולית, וקובץ וידאו/שמע שנשלח כמסמך
        if mt.startswith("image/") or "sticker" in mt or mt == "image/webp":
            return None, None             # תמונה או סטיקר: שקט
        return "hint", HINT               # מסמך אחר (PDF וכדומה)
    urls = [u.rstrip(").,") for u in URL_RE.findall(str(m.get("body") or ""))]
    for u in urls:
        if re.search(r"(youtube\.com|youtu\.be)", u, re.I):
            if re.search(r"(watch\?(?:.*&)?v=|youtu\.be/[\w-]{6,}|/shorts/|/live/|/embed/)", u):
                return "url", u
            return "hint", HINT           # פלייליסט או ערוץ בלי סרטון
        if re.search(r"(drive|docs)\.google\.com", u, re.I):
            if "/folders/" in u:
                return "hint", HINT_FOLDER
            if re.search(r"/file/d/[\w-]{20,}|[?&]id=[\w-]{20,}", u):
                return "url", u
            return "hint", HINT
    if urls:
        return "hint", HINT               # קישור אחר
    return None, None                     # טקסט רגיל: אנשים מדברים בקבוצה


def fetch_media(key, m, work):
    mid = m["id"]
    full = waha(f"/api/{SESSION}/chats/{GROUP}/messages/{mid}?downloadMedia=true", key, timeout=600)
    media = full.get("media") or {}
    url = media.get("url")
    if not url:
        raise RuntimeError("WAHA לא החזיר את הקובץ (ייתכן שכבר לא זמין בטלפון)")
    url = re.sub(r"^https?://[^/]+", WAHA, url)
    mt = str(media.get("mimetype") or "").split(";")[0].strip().lower()
    ext = (os.path.splitext(str(media.get("filename") or ""))[1].lower() or os.path.splitext(file_name(m))[1].lower()
           or EXT_BY_MIME.get(mt, ".mp4" if mt.startswith("video/") else ".ogg"))
    try:
        data = waha(url, key, timeout=900, raw=True)
    except urllib.error.HTTPError:
        data = waha(url.replace("/api/files/", "/media/"), key, timeout=900, raw=True)
    if len(data) > MAX_MEDIA_MB * 1048576:
        raise RuntimeError("הקובץ גדול מדי")
    os.makedirs(work, exist_ok=True)
    dst = os.path.join(work, "source" + ext)
    with open(dst, "wb") as f:
        f.write(data)
    name = os.path.splitext(str(media.get("filename") or ""))[0]
    return dst, name


def handle(key, m, st):
    mid = m["id"]
    kind, url = classify(m)
    if kind == "hint":
        st["seen"][mid] = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "kind": "hint", "status": "hint"}
        if time.time() - st.get("last_hint", 0) >= HINT_GAP:
            st["last_hint"] = int(time.time())
            try:
                send_text(key, url, mid)
            except Exception as e:  # noqa: BLE001
                log("  רמז השימוש לא נשלח: " + str(e)[:120])
        save(st)
        return
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    work = os.path.join(WORK_ROOT, "תמלול-" + stamp)
    rec = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "kind": kind, "work": work, "status": "taken", "live": LIVE}
    st["seen"][mid] = rec; save(st)
    t0 = time.time()
    try:
        if kind == "media":
            is_audio = str((m.get("media") or {}).get("mimetype") or "").startswith("audio/") or os.path.splitext(file_name(m))[1].lower() in AUDIO_EXT
            send_text(key, ("📥 קיבלתי את ההקלטה!" if is_audio else "📥 קיבלתי את הסרטון!") + " מתמלל במחשב - אעדכן כאן כשמוכן.", mid)
            src, name = fetch_media(key, m, work)
            args = [src] + (["--name", name] if re.search(r"[א-ת]", name or "") else [])
        else:
            where = "מיוטיוב" if re.search(r"youtu", url, re.I) else "מהדרייב"
            send_text(key, f"📥 קיבלתי את הקישור! מוריד {where} ומתמלל במחשב - אעדכן כאן כשמוכן.", mid)
            args = [url]
        p = subprocess.run([PY, "-I", os.path.join(SCRIPTS, "transcribe_request.py")] + args + ["--work", work],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4 * 3600)
        mres = re.search(r"^RESULT (\{.*\})\s*$", p.stdout or "", flags=re.M)
        res = json.loads(mres.group(1)) if mres else {}
        if p.returncode != 0 or not res.get("ok"):
            reason = ((p.stderr or "").strip().splitlines() or (p.stdout or "").strip().splitlines() or ["תקלה לא מזוהה"])[-1][:200]
            raise RuntimeError(reason)
        title = res["title"]
        d = int(res["duration"])
        send_docx(key, res["transcript_docx"], f"📄 התמלול המלא: {title}", mid)
        if res.get("summary_docx"):
            time.sleep(2)
            send_docx(key, res["summary_docx"], f"📝 הסיכום: {title}", mid)
        took = int(time.time() - t0)
        lang_tail = ""
        if res.get("foreign_main"):
            lang_tail = "\nההקלטה לא בעברית: התמלול בשפת המקור, והסיכום בעברית."
        elif res.get("foreign_removed"):
            lang_tail = "\nבהקלטה יש גם דיבור בשפה אחרת (למשל תרגום). התמלול כולל את העברית בלבד."
        if res.get("foreign_main") and res.get("claude"):
            tail = "" if res.get("summary_docx") else " הסיכום לא הופק הפעם, אפשר לשלוח שוב."
        elif not res.get("claude"):
            tail = "\nשימו לב: קלוד לא היה זמין, ולכן נשלח התמלול בלבד, בלי תיקוני קלוד ובלי מסמך הסיכום. כדי לקבל גרסה מתוקנת וסיכום אפשר לשלוח שוב מאוחר יותר."
        elif not res.get("claude_fix"):
            tail = "\nשימו לב: התמלול לא עבר תיקון של קלוד (התיקון נכשל הפעם)."
        elif not res.get("summary_docx"):
            tail = " הסיכום לא הופק הפעם, אפשר לשלוח שוב."
        else:
            tail = ""
        tail += lang_tail
        if res.get("speakers", 0) >= 2:
            tail += f"\nזוהו {res['speakers']} דוברים, והם מסומנים במסמך."
        what = "נשלחו התמלול והסיכום של" if res.get("summary_docx") else "נשלח התמלול של"
        send_text(key, f"✅ מוכן! {what}: {title} ({d // 60}:{d % 60:02d} דקות הקלטה, עובד ב-{took // 60}:{took % 60:02d}).{tail}", mid)
        rec.update(status="done", title=title, seconds=took, duration=d, files=[res["transcript_docx"], res.get("summary_docx", "")])
        log(f"  הסתיים: {title} | הקלטה {d}s | עיבוד {took}s | {res.get('timings')}")
    except Exception as e:  # noqa: BLE001
        reason = str(e)[:200]
        rec.update(status="failed", error=reason)
        log(f"  נכשל: {reason}")
        try:
            send_text(key, "❌ התמלול נכשל: " + reason.rstrip(".") + ". אפשר לנסות לשלוח שוב.", mid)
        except Exception as e2:  # noqa: BLE001
            log("  גם הודעת הכשל לא נשלחה: " + str(e2)[:120])
    save(st)


def save(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def main():
    global LIVE
    ap = argparse.ArgumentParser(description="קבוצת שליחה לתמלול: בקשות חדשות → שני קובצי וורד")
    ap.add_argument("--since-minutes", type=int, default=0); ap.add_argument("--only", default=""); ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args()
    os.makedirs(STATE_DIR, exist_ok=True)
    LIVE = os.path.exists(LIVE_FLAG)
    if os.path.exists(LOCK_FILE):
        try:
            pid = int(open(LOCK_FILE).read().strip() or 0)
        except ValueError:
            pid = 0
        if pid and pid_alive(pid):
            return   # ריצה קודמת עדיין עובדת (תמלול ארוך)
    open(LOCK_FILE, "w").write(str(os.getpid()))
    try:
        try:
            from lecture_auto import shabbat_closed
            if shabbat_closed(0):
                return
        except SystemExit:
            raise
        except Exception:  # noqa: BLE001
            pass
        st = load_json(STATE_FILE) if os.path.exists(STATE_FILE) else {"baseline": int(time.time()), "seen": {}}
        if not os.path.exists(STATE_FILE):
            save(st); log(f"ריצה ראשונה: נקודת ההתחלה נרשמה. מצב: {'חי' if LIVE else 'יבש (בלי שליחה)'}")
        key = vault_key()
        try:
            msgs = waha(f"/api/{SESSION}/chats/{GROUP}/messages?limit={a.limit}&downloadMedia=false", key)
            floor = st["baseline"]
            if a.since_minutes and not LIVE:
                floor = min(floor, int(time.time()) - a.since_minutes * 60)
            todo = []
            for m in sorted(msgs, key=lambda x: x.get("timestamp", 0)):
                mid = m.get("id")
                if not mid or m.get("fromMe"):
                    continue
                if a.only:
                    if mid != a.only:
                        continue
                elif mid in st["seen"] or int(m.get("timestamp", 0)) <= floor:
                    continue
                if classify(m)[0]:
                    todo.append(m)
            if todo:
                log(f"{len(todo)} בקשות חדשות ({'חי' if LIVE else 'יבש'})")
            for m in todo:
                log(f"בקשה {m['id'][-24:]}: {classify(m)[0]} {str(m.get('body') or '')[:80]}")
                handle(key, m, st)
        finally:
            key = None
    finally:
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass


if __name__ == "__main__":
    main()
