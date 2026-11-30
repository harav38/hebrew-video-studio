# -*- coding: utf-8 -*-
"""
send_to_group.py - שליחת סרטונים מוכנים עם כיתוב לקבוצת הוואטסאפ של הצוות מהמחשב (פורמט 3).

כך הצוות רואה את הרילסים ערוכים בקבוצה ומגיב עליהם, במקום טבלאות בצ'אט. הקבוצה הרגילה היא
קבוצת ההעלאה של הרילסים (whatsapp.groups.reels_upload בהגדרות). הראוטר של הקבוצה בשרת מתעלם מהודעות של סשני המערכת עצמם,
ולכן סרטון שנשלח מכאן הוא טיוטה לתגובה: לא נכנס לתור הפרסום, ולייק עליו לא מעלה כלום לרשתות.
לפרסום אמיתי אדם מהצוות שולח את הסרטון מחדש לקבוצה עם כיתוב.

🔴 כללי הבית: שליחה לקבוצה רק אחרי אישור מפורש של המשתמש בצ'אט (הסקריפט לא מחליט לבד, ולכן אין לו מצב אוטומטי).
המפתח של הסשן נקרא מהכספת בזמן ריצה ולא מודפס.

קלט: קובץ תוכנית (JSON או טקסט) שמפרט מה לשלוח:
  JSON: {"opening": "...", "closing": "...", "items": [{"file": "<נתיב mp4>", "caption": "..."}, ...]}
  טקסט (פשוט לכתיבה ידנית): בלוקים מופרדים בשורה ריקה; בלוק שמתחיל ב-"קובץ:" ואחריו שורות הכיתוב;
        בלוק "פתיחה:" / "סיום:" להודעות טקסט. כל כיתוב מקבל RLM בתחילתו (עברית לא מתהפכת).

שימוש: python send_to_group.py plan.txt [--group <chatId>] [--session <שם הסשן>] [--gap 60] [--dry-run] [--only N]
--dry-run: בונה תצוגות ומדפיס מה היה נשלח, בלי לשלוח. המצב נשמר ב-<plan>.state.json כדי שהרצה חוזרת לא תשלח כפול.
"""
import os, sys, io, json, base64, subprocess, argparse, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FFMPEG, BWS, BWS_TOKEN_FILE, cfg, waha_base, waha_key_name  # noqa: E402

DEFAULT_GROUP = cfg("whatsapp.groups.reels_upload")   # קבוצת ההעלאה של הרילסים
DEFAULT_SESSION = cfg("whatsapp.session_send")
WAHA = waha_base()
PREVIEW_MAX_MB = 15.5
RLM = "‏"
# קבוצות שאסור לשלוח אליהן מכאן (למשל קבוצה שכל מה שנשלח אליה מופץ הלאה): whatsapp.forbidden_groups = {"<chatId>": "<למה>"}
FORBIDDEN = cfg("whatsapp.forbidden_groups", {})


def vault_key(session):
    env = dict(os.environ, BWS_ACCESS_TOKEN=open(BWS_TOKEN_FILE, encoding="utf-8").read().strip())
    r = subprocess.run([BWS, "secret", "list", "-o", "json"], capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode != 0:
        raise SystemExit("קריאת הכספת נכשלה (bws)")
    for s in json.loads(r.stdout):
        if s.get("key") == waha_key_name(session):
            return s["value"]
    raise SystemExit("אין מפתח בכספת לסשן " + session)


def load_plan(path):
    txt = open(path, encoding="utf-8-sig").read()
    if path.lower().endswith(".json"):
        return json.loads(txt)
    plan = {"opening": "", "closing": "", "items": []}
    for block in [b.strip() for b in txt.replace("\r\n", "\n").split("\n\n") if b.strip()]:
        lines = block.split("\n")
        head = lines[0].strip()
        if head.startswith("פתיחה:"):
            plan["opening"] = (head[len("פתיחה:"):].strip() + "\n" + "\n".join(lines[1:])).strip()
        elif head.startswith("סיום:"):
            plan["closing"] = (head[len("סיום:"):].strip() + "\n" + "\n".join(lines[1:])).strip()
        elif head.startswith("קובץ:"):
            plan["items"].append({"file": head[len("קובץ:"):].strip(), "caption": "\n".join(lines[1:]).strip()})
    return plan


def preview(src):
    """תצוגה לוואטסאפ: 720 ברוחב (אנכי 720x1280), H.264, ≤15.5MB. נשמרת ליד המקור בשם preview-<שם>."""
    dst = os.path.join(os.path.dirname(src), "preview-" + os.path.basename(src))
    if os.path.exists(dst) and os.path.getsize(dst) < PREVIEW_MAX_MB * 1048576 and os.path.getmtime(dst) >= os.path.getmtime(src):
        return dst
    for br in ("2200k", "1600k", "1200k", "900k"):
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", src, "-vf", "scale='if(gt(iw,ih),1280,720)':-2", "-c:v", "h264_nvenc", "-preset", "p5",
                        "-b:v", br, "-maxrate", br, "-bufsize", "4M", "-pix_fmt", "yuv420p", "-profile:v", "main",
                        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", dst], check=True)
        if os.path.getsize(dst) < PREVIEW_MAX_MB * 1048576:
            return dst
    raise SystemExit("התצוגה נשארה גדולה מדי: " + dst)


def post(path, body, key):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(WAHA + path, data=data, method="POST",
                                 headers={"X-Api-Key": key, "Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"})
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        body_txt = e.read().decode("utf-8", "replace")[:300]
        hint = {401: "המפתח לא נקלט", 403: "המפתח לא של הסשן הזה או פעולה לא מורשית", 422: "הסשן לא WORKING (לפנות למתפעל)", 500: "הסשן לא חבר בקבוצה?"}.get(e.code, "")
        raise SystemExit(f"WAHA {e.code} {hint}: {body_txt}")


def msg_id(j):
    return j.get("id") or (j.get("key") or {}).get("id") or str(j)[:80]


def main():
    ap = argparse.ArgumentParser(description="שליחת סרטונים עם כיתוב לקבוצה (אחרי אישור המשתמש)")
    ap.add_argument("plan"); ap.add_argument("--group", default=DEFAULT_GROUP); ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--gap", type=int, default=60, help="שניות בין סרטונים (ברירת המחדל: אחד לדקה)")
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--only", type=int, default=0, help="לשלוח רק פריט מספר N (1-based)")
    a = ap.parse_args()
    if a.group in FORBIDDEN:
        raise SystemExit("אסור: " + FORBIDDEN[a.group])
    plan = load_plan(a.plan)
    items = plan.get("items", [])
    if not items:
        raise SystemExit("אין פריטים בתוכנית")
    for it in items:
        if not os.path.exists(it["file"]):
            raise SystemExit("קובץ חסר: " + it["file"])
    previews = [preview(it["file"]) if it["file"].lower().endswith((".mp4", ".mov", ".mkv")) else it["file"] for it in items]
    for i, (it, pv) in enumerate(zip(items, previews), 1):
        print(f"{i}. {os.path.basename(it['file'])}: תצוגה {os.path.getsize(pv)/1048576:.1f}MB | {it['caption'].splitlines()[0][:60] if it['caption'] else '(בלי כיתוב)'}")
    if a.dry_run:
        print(f"\n[dry-run] לא נשלח. קבוצה {a.group}, סשן {a.session}, פתיחה={'כן' if plan.get('opening') else 'לא'}, סיום={'כן' if plan.get('closing') else 'לא'}")
        return
    state_path = a.plan + ".state.json"
    state = json.load(open(state_path, encoding="utf-8")) if os.path.exists(state_path) else {}

    def save():
        json.dump(state, open(state_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    key = vault_key(a.session)
    try:
        if plan.get("opening") and "opening" not in state and not a.only:
            st, j = post("/api/sendText", {"session": a.session, "chatId": a.group, "text": RLM + plan["opening"]}, key)
            state["opening"] = msg_id(j); save(); print(f"פתיחה נשלחה ({st})"); time.sleep(3)
        for i, (it, pv) in enumerate(zip(items, previews), 1):
            if a.only and i != a.only:
                continue
            if str(i) in state:
                print(f"{i}. כבר נשלח, מדלג"); continue
            b64 = base64.b64encode(open(pv, "rb").read()).decode("ascii")
            ext = os.path.splitext(it["file"])[1].lower()
            if ext in (".m4a", ".mp3", ".ogg", ".wav"):
                # קובץ שמע (למשל דגימות להשוואה): נשלח כקובץ עם כיתוב 
                mt = {".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav"}[ext]
                st, j = post("/api/sendFile", {"session": a.session, "chatId": a.group, "caption": RLM + it["caption"],
                                               "file": {"mimetype": mt, "filename": os.path.basename(it["file"]), "data": b64}}, key)
            else:
                st, j = post("/api/sendVideo", {"session": a.session, "chatId": a.group, "caption": RLM + it["caption"],
                                                "file": {"mimetype": "video/mp4", "filename": os.path.basename(it["file"]), "data": b64}, "convert": False}, key)
            state[str(i)] = msg_id(j); save(); print(f"{i}. נשלח ({st}) {str(state[str(i)])[:50]}")
            if i < len(items):
                time.sleep(a.gap)
        if plan.get("closing") and "closing" not in state and not a.only:
            st, j = post("/api/sendText", {"session": a.session, "chatId": a.group, "text": RLM + plan["closing"]}, key)
            state["closing"] = msg_id(j); save(); print(f"סיום נשלח ({st})")
    finally:
        key = None
    print("מצב השליחה: " + state_path)


if __name__ == "__main__":
    main()
