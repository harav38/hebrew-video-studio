# -*- coding: utf-8 -*-
"""
transcribe_inbox.py - "שליחה לתמלול" בצינור הדרייב (מחליף את transcribe_group.py).

איך זה עובד עכשיו:
  קבוצת הוואטסאפ → וובהוק של סשן הקריאה → וורקפלואו ב-n8n בשרת (צד השרת, לא חלק מהסקריפט הזה): מזהה בקשה, עונה "קיבלתי",
  מוריד קובץ מצורף ומעלה לדרייב, וכותב אחרון קובץ בקשה <req_id>.json לתיקייה "<drive_root>\\<תיקיית שליחה לתמלול>\\1-נכנס".
  המחשב (כאן): רואה json חדש → transcribe_request.py על הקובץ המקומי או על הקישור → שני קובצי וורד כריפליי לקבוצה מסשן הקריאה + "מוכן".

כללים (המפרט שסוכם עם צד השרת):
  - "קיבלתי" לא נשלח מכאן (השרת שולח). מכאן: "התמלול הסתיים", שני הקבצים, "מוכן", או "התמלול נכשל".
  - בקשה עם "test": true (תיקיית "בדיקה"): מעובדת, לא נשלח כלום לקבוצה.
  - קובץ מצורף: מחכים שהוא קיים ושהגודל שלו זהה בשתי סריקות.
  - אחרי טיפול: ה-json והקובץ עוברים ל-"2-טופל" (כשל: "2-טופל\\נכשל"). לא מוחקים.
  - בשבת ובחג: לא מעבדים ולא שולחים; הבקשות מחכות בתיקייה.
  - שליחה אמיתית רק כשקיים live.flag בתיקיית המצב, ורק לקבוצת התמלול.

שימוש: python -I transcribe_inbox.py [--only <req_id>] [--test-only]
"""
import os, sys, re, json, time, shutil, argparse, datetime, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DRIVE_ROOT, WORK_ROOT, FOLDERS, load_json, state_dir  # noqa: E402
import transcribe_group as tg  # noqa: E402  (שליחה ל-WAHA, מפתח מהכספת, GROUP)

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
BASE = os.path.join(DRIVE_ROOT, FOLDERS["transcribe_inbox"])
INBOX, TESTBOX = os.path.join(BASE, "1-נכנס"), os.path.join(BASE, "בדיקה")
DONE_DIR = os.path.join(BASE, "2-טופל")
FAIL_DIR = os.path.join(DONE_DIR, "נכשל")
STATE_DIR = state_dir("transcribe-inbox")
STATE_FILE = os.path.join(STATE_DIR, "state.json")
LOG_FILE = os.path.join(STATE_DIR, "transcribe-inbox.log")
LOCK_FILE = os.path.join(STATE_DIR, "running.lock")
LIVE_FLAG = os.path.join(STATE_DIR, "live.flag")
MAX_TRIES = 2
MEDIA_WAIT_ALERT = 30 * 60     # json בלי הקובץ המצורף אחרי חצי שעה = כשל


def log(msg):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def save(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def read_request(path):
    txt = open(path, encoding="utf-8-sig").read()
    try:
        return json.loads(txt)
    except ValueError:
        return json.loads(re.sub(r'\s//[^\n"]*$', "", txt, flags=re.M))   # קובץ עם הערות // בסוף שורה


def archive(req_path, media_path, ok):
    dst = DONE_DIR if ok else FAIL_DIR
    os.makedirs(dst, exist_ok=True)
    for p in (media_path, req_path):      # ה-json אחרון: כל עוד הוא בתיקייה הבקשה נחשבת פתוחה
        if p and os.path.exists(p):
            try:
                shutil.move(p, os.path.join(dst, os.path.basename(p)))
            except Exception as e:  # noqa: BLE001
                log(f"  העברה ל-{os.path.basename(dst)} נכשלה ({os.path.basename(p)}): {str(e)[:100]}")


class Sender:
    """שליחה לקבוצה. test או בלי live.flag = לא נשלח כלום, רק נרשם ביומן."""

    def __init__(self, req, live):
        self.reply = str(req.get("msg_id") or "")
        self.on = bool(live and not req.get("test") and req.get("chat_id") == tg.GROUP and (req.get("session") or tg.SESSION) == tg.SESSION)
        self.key = None

    def _key(self):
        if self.key is None:
            self.key = tg.vault_key()
        return self.key

    def text(self, t):
        if not self.on:
            log("  [לא נשלח] " + t.replace("\n", " / ")[:170]); return
        tg.LIVE = True
        tg.send_text(self._key(), t, self.reply)

    def docx(self, path, caption):
        if not self.on:
            log(f"  [לא נשלח] קובץ {os.path.basename(path)} ({os.path.getsize(path) // 1024}KB) | {caption}"); return
        tg.LIVE = True
        tg.send_docx(self._key(), path, caption, self.reply)


def process(req_path, st, live):
    req = read_request(req_path)
    rid = str(req.get("req_id") or os.path.splitext(os.path.basename(req_path))[0])
    folder = os.path.dirname(req_path)
    rec = st["requests"].setdefault(rid, {"first_seen": int(time.time()), "tries": 0})
    media = os.path.join(folder, req["media_file"]) if req.get("media_file") else ""
    if media:
        if not os.path.exists(media):
            if time.time() - rec["first_seen"] < MEDIA_WAIT_ALERT:
                return                                    # הקובץ המצורף עוד בדרך
            size = -1
        else:
            size = os.path.getsize(media)
            if rec.get("media_size") != size:             # יציב רק כשהגודל זהה בשתי סריקות
                rec["media_size"] = size; save(st); return
    snd = Sender(req, live)
    if rec["tries"] >= MAX_TRIES:
        return
    rec["tries"] += 1; rec["status"] = "taken"; rec["at"] = datetime.datetime.now().isoformat(timespec="seconds"); save(st)
    log(f"בקשה {rid}: {req.get('source')} {req.get('kind')} {'(בדיקה)' if req.get('test') else ''} {'[שולח]' if snd.on else '[בלי שליחה]'} {str(req.get('url') or req.get('media_file'))[:90]}")
    work = os.path.join(WORK_ROOT, "תמלול-" + re.sub(r"[^\w-]+", "", rid)[:40])
    t0 = time.time()
    try:
        if media:
            if size <= 0:
                raise RuntimeError("הקובץ המצורף לא הגיע לדרייב")
            os.makedirs(work, exist_ok=True)
            local = os.path.join(work, "source" + (os.path.splitext(media)[1].lower() or ".mp4"))
            if not os.path.exists(local) or os.path.getsize(local) != size:
                shutil.copy2(media, local)                # G: הוא סטרימינג: מעתיקים לדיסק לפני העבודה
            args = [local]
        elif req.get("url"):
            args = [str(req["url"]).strip()]
        else:
            raise RuntimeError("בקשה בלי קובץ ובלי קישור")
        hint = str(req.get("filename") or req.get("title_hint") or "")
        hint = os.path.splitext(hint)[0] if req.get("filename") else hint
        if re.search(r"[א-ת]", hint) and not re.search(r"מוואטסאפ|WhatsApp", hint):
            args += ["--name", hint]
        p = subprocess.Popen([PY, "-I", os.path.join(SCRIPTS, "transcribe_request.py")] + args + ["--work", work],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        out_lines, told = [], False
        for line in p.stdout:
            out_lines.append(line.rstrip("\n"))
            if not told and line.startswith("> תמלול על כרטיס המסך: בסדר"):
                told = True
                try:
                    snd.text("✍️ התמלול הסתיים. מתקן ומכין את המסמכים - עוד כמה דקות...")
                except Exception as e:  # noqa: BLE001
                    log("  הודעת הביניים לא נשלחה: " + str(e)[:100])
        p.wait(timeout=60)
        res = {}
        for line in out_lines:
            if line.startswith("RESULT "):
                res = json.loads(line[7:])
        if p.returncode != 0 or not res.get("ok"):
            raise RuntimeError(next((l for l in reversed(out_lines) if l.strip()), "תקלה לא מזוהה")[:200])
        title, d = res["title"], int(res["duration"])
        snd.docx(res["transcript_docx"], f"📄 התמלול המלא: {title}")
        if res.get("summary_docx"):
            time.sleep(2)
            snd.docx(res["summary_docx"], f"📝 הסיכום: {title}")
        notes = []
        if res.get("foreign_main"):
            notes.append("ההקלטה לא בעברית: התמלול בשפת המקור, והסיכום בעברית.")
        elif not res.get("claude"):
            notes.append("שימו לב: קלוד לא היה זמין, ולכן נשלח התמלול בלבד, בלי תיקוני קלוד ובלי מסמך הסיכום.")
        elif not res.get("claude_fix"):
            notes.append("שימו לב: התמלול לא עבר תיקון של קלוד (התיקון נכשל הפעם).")
        elif not res.get("summary_docx"):
            notes.append("הסיכום לא הופק הפעם, אפשר לשלוח שוב.")
        if res.get("foreign_removed"):
            notes.append("בהקלטה יש גם דיבור בשפה אחרת (למשל תרגום). התמלול כולל את העברית בלבד.")
        if res.get("speakers", 0) >= 2:
            notes.append(f"זוהו {res['speakers']} דוברים, והם מסומנים במסמך.")
        took = int(time.time() - t0)
        what = "נשלחו התמלול והסיכום של" if res.get("summary_docx") else "נשלח התמלול של"
        snd.text(f"✅ מוכן! {what}: {title} ({d // 60}:{d % 60:02d} דקות הקלטה, עובד ב-{took // 60}:{took % 60:02d})." + "".join("\n" + n for n in notes))
        rec.update(status="done", title=title, seconds=took, duration=d, sent=snd.on, files=[res["transcript_docx"], res.get("summary_docx", "")],
                   claude=res.get("claude"), speakers=res.get("speakers"), languages=res.get("languages"))
        log(f"  הסתיים: {title} | הקלטה {d}s | עיבוד {took}s | {res.get('timings')}")
        save(st)
        archive(req_path, media, True)
    except Exception as e:  # noqa: BLE001
        reason = str(e)[:200]
        rec.update(status="failed", error=reason)
        log(f"  נכשל (ניסיון {rec['tries']}): {reason}")
        save(st)
        if rec["tries"] >= MAX_TRIES:
            try:
                snd.text("❌ התמלול נכשל: " + reason.rstrip(".") + ". אפשר לנסות לשלוח שוב.")
            except Exception as e2:  # noqa: BLE001
                log("  גם הודעת הכשל לא נשלחה: " + str(e2)[:120])
            archive(req_path, media, False)


def main():
    ap = argparse.ArgumentParser(description="שליחה לתמלול: מעקב על תיקיית הבקשות בדרייב")
    ap.add_argument("--only", default=""); ap.add_argument("--test-only", action="store_true")
    a = ap.parse_args()
    os.makedirs(STATE_DIR, exist_ok=True)
    if os.path.exists(LOCK_FILE):
        try:
            pid = int(open(LOCK_FILE).read().strip() or 0)
        except ValueError:
            pid = 0
        if pid and tg.pid_alive(pid):
            return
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
        st = load_json(STATE_FILE) if os.path.exists(STATE_FILE) else {"requests": {}}
        live = os.path.exists(LIVE_FLAG)
        for folder in ([TESTBOX] if a.test_only else [INBOX, TESTBOX]):
            if not os.path.isdir(folder):
                continue
            for fn in sorted(f for f in os.listdir(folder) if f.lower().endswith(".json")):
                rid = os.path.splitext(fn)[0]
                if a.only and rid != a.only:
                    continue
                try:
                    process(os.path.join(folder, fn), st, live)
                except Exception as e:  # noqa: BLE001
                    log(f"בקשה {rid}: שגיאה לא צפויה: {str(e)[:200]}")
    finally:
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass


if __name__ == "__main__":
    main()
