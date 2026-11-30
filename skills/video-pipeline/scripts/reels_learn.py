# -*- coding: utf-8 -*-
"""
reels_learn.py - סיכום למידה שבועי של אפיק הרילסים, עם אישור בקבוצה.

הרעיון: משימה מתוזמנת שלומדת את כל התיקונים וההעדפות ושולחת לקבוצה את המסקנות שלה. לייק על הודעת המסקנות =
ביצוע; אם לא, כותבים תיקון בתגובה, והתיקון יחד עם הלמידה עוברים לביצוע.

--propose (המשימה המתוזמנת <task_prefix>-ReelsLearn, פעם בשבוע): אוסף את מה שקרה מאז הסיכום הקודם:
   1. הערות הצוות על רילסים (feedback.jsonl: תגובות בקבוצה שאינן תיקון כתוביות)
   2. תיקוני כתוביות שהצוות ביקש לרילסים (state.json → sent[n].fixes) ותיקוני הלכה יומית מהקבוצה (state-v2.json → groupFix)
   3. מה הצוות אישר ב-👍 ומה לא (רשימת הפריטים מהשרת, ?items=1), עם הסוג והאורך של כל רילס (reels.json)
   4. מה שנכתב בחופשיות בקבוצת ההעלאה (הודעות טקסט של אנשים, קריאה בלבד דרך סשן הקריאה)
 Claude (Opus) מנסח מסקנות ושורות חדשות לקובצי הכללים. ההצעה נשמרת ב-learning\\<id>.json ונשלחת לקבוצה (kind lecture_done + proposalId).
 אין חומר חדש = לא נשלח כלום.
--apply <id> [--correction "..."]: נקרא מ-lecture_auto.py כשהגיע 👍 (learn_ok) או תגובה עם תיקון (learn_fix). עם תיקון: Claude מעדכן את
 ההצעה לפי התיקון. השורות נוספות לקובצי הכללים (גיבוי .bak-<תאריך> לפני), ונשלח אישור לקבוצה.
--dry: עם --propose, להדפיס את ההודעה בלי לשלוח ובלי לרשום שהסיכום נעשה.
"""
import os, sys, re, json, argparse, datetime, subprocess, shutil, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lecture_auto as la  # noqa: E402  (וובהוק, כספת, לוג, שער שבת)
from common import (load_json, save_json, cfg, state_dir, claude_cli, CLAUDE_WORK_DIR, waha_base, secret_name,  # noqa: E402
                    SITE_NAME, SPEAKER_NAME)

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(SCRIPTS)
FILES = {"highlight": os.path.join(SKILL, "highlight-lessons.txt"), "bio": os.path.join(SKILL, "bio-lessons.txt"),
         "transcript": os.path.join(SKILL, "transcript-lessons.txt")}
FILE_HE = {"highlight": "בחירת הקטעים והכותרות", "bio": "הביו (הטקסט שעולה לרשתות)", "transcript": "תיקון התמלול והכתוביות"}
LEARN_DIR = os.path.join(la.STATE_DIR, "learning")
LEARN_STATE = os.path.join(LEARN_DIR, "learning.json")
HAL_STATE = os.path.join(state_dir("halacha-auto"), "state-v2.json")
GROUP = cfg("whatsapp.groups.reels_upload")
READ_SESSION = cfg("whatsapp.session_read", "")
IGNORE_SENDERS = tuple(str(x) for x in cfg("whatsapp.ignore_senders", []))   # מספרים/מזהים של הבוט ושל סשני המערכת בקבוצה
CLAUDE_DIR = CLAUDE_WORK_DIR
CLAUDE_CLI = claude_cli()

SYSTEM = (
    "אתה אחראי על הלמידה של מערכת אוטומטית שמפיקה רילסים מתוך שיעורים של " + SPEAKER_NAME + " ושולחת אותם לצוות בקבוצת וואטסאפ. "
    "הצוות מאשר רילס ב-👍 (ואז הוא עולה לרשתות), כותב תיקוני כתוביות, או מעיר הערות. פעם בשבוע אתה מקבל את כל מה שקרה: מה אושר ומה לא, "
    "ההערות, התיקונים, ומה שנכתב בקבוצה, וגם את קובצי הכללים הנוכחיים של המערכת. המשימה: להסיק מה הצוות מעדיף, ולהציע שורות חדשות "
    "לקובצי הכללים כדי שהשבוע הבא יהיה טוב יותר.\n"
    "כללים למסקנות:\n"
    "- רק מסקנה שיש לה בסיס בנתונים שקיבלת (לצטט בקצרה על מה היא נשענת). לא להמציא העדפות. מעט נתונים = מעט מסקנות, או אפס.\n"
    "- לא לחזור על כלל שכבר קיים בקבצים, ולא לסתור החלטה מפורשת שכתובה בהם (למשל: עדיף פחות רילסים טובים).\n"
    "- רילס שלא קיבל 👍 אינו בהכרח רע (אולי פשוט לא הגיעו אליו); להסיק מדפוס שחוזר, לא מרילס בודד. רילס שאושר = אות חזק למה שעובד.\n"
    "- קובץ highlight = בחירת קטעים וכותרות; bio = הטקסט שעולה לרשתות; transcript = תיקון תמלול. בקובץ transcript מותר להוסיף רק "
    "שורה בצורה - \"שגוי\" => \"נכון\" כשהצד השגוי הוא מילה אחת שאינה מילה תקינה בעברית, או עיקרון כללי; לא ביטוי תלוי הקשר.\n"
    "- כל שורה חדשה מתחילה ב'- ', בעברית פשוטה, כלל אחד בשורה, ניתנת לביצוע על ידי מודל שפה.\n"
    "- summary = ההודעה לצוות בקבוצה: 2-7 מסקנות ממוספרות, כל אחת משפט או שניים, בעברית פשוטה וחמה, בלי מונחים טכניים ובלי שמות קבצים. "
    "לכל מסקנה: מה למדתי, ומה ישתנה מעכשיו. בלי פתיח ובלי סיום (הם מתווספים בנפרד). מקף רגיל בלבד.\n"
    "- אם אין שום דבר חדש ללמוד: nothing=true.\n"
    "החזר JSON בלבד, בלי הסברים ובלי גדרות קוד: "
    '{"nothing": false, "summary": "1. ...\\n2. ...", "changes": [{"file": "highlight|bio|transcript", "lines": ["- ..."]}]}'
)
REVISE_SYSTEM = (
    "לפניך הצעת למידה שבועית של מערכת הרילסים של " + SITE_NAME + " (מסקנות + שורות חדשות לקובצי הכללים), ותיקון שחבר צוות כתב "
    "עליה בקבוצה. עדכן את ההצעה לפי התיקון: מה שהצוות ביטל יורד, מה שתיקן מתוקן, ומה שהוסיף נכנס כמסקנה וכשורת כלל חדשה בקובץ המתאים "
    "(highlight = בחירת קטעים וכותרות; bio = הטקסט לרשתות; transcript = תיקון תמלול). התיקון של הצוות גובר על ההצעה. מה שלא הוזכר בתיקון נשאר. "
    "אותם כללי כתיבה: שורה מתחילה ב'- ', עברית פשוטה, כלל אחד בשורה; summary = המסקנות הסופיות ממוספרות, לצוות. "
    'החזר JSON בלבד: {"nothing": false, "summary": "...", "changes": [{"file": "highlight|bio|transcript", "lines": ["- ..."]}]}'
)


def ask(system, prompt, timeout=600):
    if not CLAUDE_CLI:
        raise RuntimeError("Claude Code לא נמצא")
    os.makedirs(CLAUDE_DIR, exist_ok=True)
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", "opus", "--output-format", "json", "--max-turns", "1", "--tools", "",
                        "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CLAUDE_DIR, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError("claude -p נכשל: " + (r.stderr or r.stdout)[-300:])
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    ans = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(out.get("result", "")).strip(), flags=re.S)
    i = ans.find("{")
    if i < 0:
        raise RuntimeError("התשובה אינה JSON")
    obj, _ = json.JSONDecoder().raw_decode(ans[i:])
    return obj


def clean_changes(changes):
    out = []
    for c in changes or []:
        f = str(c.get("file", "")).strip()
        lines = []
        for l in c.get("lines") or []:
            l = str(l).replace("\u2014", "-").replace("\u2013", "-").strip()
            if not l:
                continue
            if not l.startswith(("- ", "+", "-")):
                l = "- " + l
            lines.append(l)
        if f in FILES and lines:
            out.append({"file": f, "lines": lines})
    return out


def group_chat_since(since_ts):
    """הודעות טקסט של אנשים בקבוצת ההעלאה מאז since_ts (קריאה בלבד, סשן הקריאה, בלי מדיה). כשל = רשימה ריקה."""
    try:
        if not READ_SESSION:
            return []
        env = dict(os.environ, BWS_ACCESS_TOKEN=open(la.BWS_TOKEN_FILE, encoding="utf-8").read().strip())
        r = subprocess.run([la.BWS, "secret", "list", "-o", "json"], capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        key = next((s["value"] for s in json.loads(r.stdout) if s.get("key") == secret_name("waha_api_key_read")), None)
        if not key:
            return []
        req = urllib.request.Request(f"{waha_base()}/api/{READ_SESSION}/chats/{GROUP}/messages?limit=200&downloadMedia=false",
                                     headers={"X-Api-Key": key, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"})
        key = None
        msgs = json.loads(urllib.request.urlopen(req, timeout=90).read().decode("utf-8", "replace"))
        out = []
        for m in sorted(msgs, key=lambda x: x.get("timestamp", 0)):
            who = str(m.get("participant") or "")
            body = str(m.get("body") or "").strip()
            if m.get("fromMe") or not body or m.get("hasMedia") or m.get("timestamp", 0) < since_ts:
                continue
            if any(b in who for b in IGNORE_SENDERS):
                continue   # הבוט והמאזין
            name = str(((m.get("_data") or {}).get("Info") or {}).get("PushName") or "חבר צוות")
            quoted = str((m.get("replyTo") or {}).get("body") or "").strip().replace("\n", " ")[:80]
            out.append({"at": datetime.datetime.fromtimestamp(m["timestamp"]).strftime("%d.%m %H:%M"), "who": name, "text": body[:400],
                        **({"reply_to": quoted} if quoted else {})})
        return out[-80:]
    except Exception as e:  # noqa: BLE001
        la.log(f"למידה: קריאת הקבוצה נכשלה ({str(e)[:100]}); ממשיכים בלעדיה")
        return []


def collect(since_iso):
    since_ts = datetime.datetime.fromisoformat(since_iso).timestamp()
    data = {"feedback": [], "reel_fixes": [], "halacha_fixes": [], "reels": [], "group_chat": []}
    if os.path.exists(la.FEEDBACK_FILE):
        for line in open(la.FEEDBACK_FILE, encoding="utf-8"):
            try:
                j = json.loads(line)
                if j.get("at", "") >= since_iso:
                    data["feedback"].append({k: j.get(k) for k in ("at", "lecture", "reel_title", "text")})
            except Exception:  # noqa: BLE001
                pass
    st = la.load_state()
    published, known = {}, False
    try:
        j = la.queue_call("?items=1")
        for it in (j or {}).get("items") or []:
            published[it.get("driveFileId")] = bool(it.get("published")); known = True
    except Exception as e:  # noqa: BLE001
        la.log(f"למידה: רשימת הפריטים מהשרת לא נקראה ({str(e)[:100]})")
    for key, rec in st.get("items", {}).items():
        meta = {}
        try:
            for r in load_json(os.path.join(rec.get("work", ""), "reels.json")).get("reels", []):
                meta[str(r.get("n"))] = r
        except Exception:  # noqa: BLE001
            pass
        for n, s in (rec.get("sent") or {}).items():
            if s.get("code") != 200 or str(s.get("at", "")) < since_iso:
                continue
            m = re.search(r"/d/([^/]+)/", str(s.get("drive", "")))
            fid = m.group(1) if m else ""
            r = meta.get(re.sub(r"\D", "", n), {})
            data["reels"].append({"lecture": rec.get("title", "").split("|")[0].strip(), "title": r.get("title", ""), "type": r.get("type", ""),
                                  "seconds": r.get("duration"), "format": rec.get("format", "video"),
                                  "approved": published.get(fid) if known else None})
            if s.get("fixes"):
                data["reel_fixes"].append({"reel": r.get("title", ""), "fixes": s["fixes"]})
    try:
        for rec in load_json(HAL_STATE).get("items", {}).values():
            gf = rec.get("groupFix") or {}
            if gf.get("appliedFixes") and str(rec.get("processedAt", "")) >= since_iso:
                data["halacha_fixes"].append({"title": rec.get("title", ""), "fixes": gf.get("appliedFixes"), "messages": gf.get("messages")})
    except Exception:  # noqa: BLE001
        pass
    data["group_chat"] = group_chat_since(since_ts)
    return data


def load_learn():
    return load_json(LEARN_STATE) if os.path.exists(LEARN_STATE) else {"last_run": None, "proposals": {}}


def send_group(text, proposal_id=""):
    url, key = la.webhook_config()
    if not (url and key):
        raise RuntimeError("אין כתובת/מפתח לוובהוק הרילסים")
    body = {"kind": "lecture_done", "text": text, "title": "סיכום למידה", "reelCount": 0, "source": "video-dept-reels"}
    if proposal_id:
        body["proposalId"] = proposal_id
    la.post_webhook(url, key, body)


def propose(dry):
    os.makedirs(LEARN_DIR, exist_ok=True)
    ls = load_learn()
    since = ls.get("last_run") or (datetime.datetime.now() - datetime.timedelta(days=14)).isoformat(timespec="seconds")
    if not dry and la.shabbat_closed(15):
        la.log("למידה: שבת/חג, הסיכום יידחה לריצה הבאה"); return 0
    data = collect(since)
    n_new = len(data["feedback"]) + len(data["reel_fixes"]) + len(data["halacha_fixes"]) + len(data["reels"]) + len(data["group_chat"])
    la.log(f"למידה שבועית: מאז {since[:16]}: {len(data['reels'])} רילסים, {len(data['feedback'])} הערות, {len(data['reel_fixes'])} תיקוני רילס, "
           f"{len(data['halacha_fixes'])} תיקוני הלכה, {len(data['group_chat'])} הודעות בקבוצה")
    if not n_new:
        la.log("למידה: אין חומר חדש, לא נשלח סיכום")
        if not dry:
            ls["last_run"] = datetime.datetime.now().isoformat(timespec="seconds"); save_json(ls, LEARN_STATE)
        return 0
    rules = "\n\n".join(f"===== קובץ הכללים: {k} ({FILE_HE[k]}) =====\n" + (open(p, encoding="utf-8").read() if os.path.exists(p) else "") for k, p in FILES.items())
    prompt = ("מה שקרה מאז הסיכום הקודם (" + since[:10] + "):\n" + json.dumps(data, ensure_ascii=False, indent=1)
              + "\n\nהערה: approved=true רילס שהצוות אישר ב-👍 ופורסם; false לא אושר (עדיין); null לא ידוע.\n\n" + rules)
    res = ask(SYSTEM, prompt)
    changes = clean_changes(res.get("changes"))
    summary = str(res.get("summary") or "").replace("\u2014", "-").replace("\u2013", "-").strip()
    if res.get("nothing") or not changes or not summary:
        la.log("למידה: Claude לא מצא מסקנות חדשות, לא נשלח סיכום")
        if not dry:
            ls["last_run"] = datetime.datetime.now().isoformat(timespec="seconds"); save_json(ls, LEARN_STATE)
        return 0
    pid = "L" + datetime.datetime.now().strftime("%Y%m%d%H%M")
    NL = "\n"
    text = ("🧠 סיכום למידה שבועי של מערכת הרילסים" + NL + NL + "עברתי על הרילסים של השבוע, על מה שאישרתם, על התיקונים ועל ההערות שלכם. אלה המסקנות שלי:" + NL + NL
            + summary + NL + NL + "👍 על ההודעה הזאת = המסקנות נכנסות לכללים של המערכת." + NL
            + "רוצים לשנות, לבטל או להוסיף משהו? כתבו את התיקון בתגובה (ריפליי) להודעה הזאת, והמסקנות ייכנסו יחד עם התיקון שלכם.")
    prop = {"id": pid, "created": datetime.datetime.now().isoformat(timespec="seconds"), "since": since, "status": "dry" if dry else "sent",
            "summary": summary, "changes": changes, "text": text, "counts": {k: len(v) for k, v in data.items()}}
    save_json(prop, os.path.join(LEARN_DIR, pid + ".json"))
    save_json(data, os.path.join(LEARN_DIR, pid + ".data.json"))
    if dry:
        print("----- ההודעה שהייתה נשלחת לקבוצה -----\n" + text + "\n----- השורות שהיו נוספות לכללים אחרי אישור -----")
        for c in changes:
            print(f"[{FILE_HE[c['file']]}]\n" + "\n".join("  " + l for l in c["lines"]))
        return 0
    send_group(text, pid)
    ls["last_run"] = prop["created"]; ls.setdefault("proposals", {})[pid] = {"status": "sent", "at": prop["created"]}
    save_json(ls, LEARN_STATE)
    la.log(f"למידה: הצעה {pid} נשלחה לקבוצה ({sum(len(c['lines']) for c in changes)} שורות כלל מוצעות); ממתינה ל-👍 או לתיקון")
    return 0


def apply(pid, correction):
    p = os.path.join(LEARN_DIR, re.sub(r"[^A-Za-z0-9_-]", "", pid) + ".json")
    if not os.path.exists(p):
        print("RESULT " + json.dumps({"ok": False, "error": "ההצעה לא נמצאה במחשב"}, ensure_ascii=False)); return 1
    prop = load_json(p)
    if prop.get("status") == "applied" and not correction:
        print("RESULT " + json.dumps({"ok": True, "already": True}, ensure_ascii=False)); return 0
    changes, summary = prop["changes"], prop["summary"]
    if correction:
        res = ask(REVISE_SYSTEM, "ההצעה:\n" + json.dumps({"summary": summary, "changes": changes}, ensure_ascii=False, indent=1)
                  + "\n\nהתיקון של הצוות:\n" + correction.strip())
        new_changes = clean_changes(res.get("changes"))
        if prop.get("status") == "applied":
            # ההצעה כבר נכנסה (מישהו סימן 👍 קודם): מהתיקון נכנסות רק שורות שעוד לא קיימות
            have = {l for c in prop.get("applied_changes", changes) for l in c["lines"]}
            new_changes = [{"file": c["file"], "lines": [l for l in c["lines"] if l not in have]} for c in new_changes]
            new_changes = [c for c in new_changes if c["lines"]]
        changes = new_changes
        summary = str(res.get("summary") or summary).replace("\u2014", "-").replace("\u2013", "-").strip()
    today = datetime.date.today()
    added = 0
    for c in changes:
        f = FILES[c["file"]]
        existing = open(f, encoding="utf-8").read() if os.path.exists(f) else ""
        lines = [l for l in c["lines"] if l not in existing]
        if not lines:
            continue
        bak = f + ".bak-" + today.isoformat() + "-learn"
        if os.path.exists(f) and not os.path.exists(bak):
            shutil.copy2(f, bak)
        header = f"#\n# {today:%d.%m.%Y}, סיכום למידה שבועי {prop['id']} (אושר בקבוצת ההעלאה" + (", עם תיקון של הצוות" if correction else "") + "):"
        with open(f, "a", encoding="utf-8", newline="") as fh:
            fh.write(("" if existing.endswith("\n") or not existing else "\n") + header + "\n" + "\n".join(lines) + "\n")
        added += len(lines)
    prop.update({"status": "applied", "applied_at": datetime.datetime.now().isoformat(timespec="seconds"), "applied_changes": changes,
                 "final_summary": summary, **({"correction": correction} if correction else {})})
    save_json(prop, p)
    ls = load_learn(); ls.setdefault("proposals", {})[prop["id"]] = {"status": "applied", "at": prop["applied_at"], "lines": added}
    save_json(ls, LEARN_STATE)
    la.log(f"למידה: הצעה {prop['id']} הוחלה ({added} שורות נוספו לקובצי הכללים" + ("; עם תיקון מהקבוצה" if correction else "") + ")")
    NL = "\n"
    if correction:
        msg = "✅ עדכנתי את המסקנות לפי התיקון שלכם, והן נכנסו לכללים של המערכת:" + NL + NL + summary
    else:
        msg = "✅ המסקנות נכנסו לכללים של המערכת, והן יחולו כבר על הרילסים הבאים."
    try:
        if added or correction:
            send_group(msg)
    except Exception as e:  # noqa: BLE001
        la.log(f"למידה: הודעת האישור לקבוצה לא נשלחה ({str(e)[:100]})")
    print("RESULT " + json.dumps({"ok": True, "added": added}, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser(description="סיכום למידה שבועי של אפיק הרילסים")
    ap.add_argument("--propose", action="store_true"); ap.add_argument("--dry", action="store_true")
    ap.add_argument("--apply"); ap.add_argument("--correction", default="")
    a = ap.parse_args()
    if a.apply:
        return apply(a.apply, a.correction.strip())
    if a.propose:
        return propose(a.dry)
    ap.print_help(); return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        la.log(f"למידה שבועית נכשלה: {str(e)[:300]}")
        sys.exit(1)
