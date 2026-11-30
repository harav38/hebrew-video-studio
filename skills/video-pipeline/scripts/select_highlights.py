# -*- coding: utf-8 -*-
"""
select_highlights.py - בחירת קטעי רילס מתוך שיעור, אוטומטית דרך Claude Code (שודרג).

מה זה עושה: אותו שלב שקלוד עשה בסשן (לקרוא את התמלול המלא + טבלת המועמדים, לבחור לפי הכללים ב-highlight-lessons.txt),
אבל בלי אדם: claude -p (Opus) מקבל את הכללים, את התמלול עם תיוג הדוברים ואת המועמדים, ומחזיר JSON של קטעים.
הבדיקות אחרי התשובה: גבולות בתוך השיעור, אורך 45-105 שניות, לא חופפים, לא בתוך קטע של דובר אחר (>15% מילים).

עקרונות שנוספו אחרי סבבים שבהם התוצרים יצאו בינוניים:
1. אורך: בוחרים 60-95 שניות לפני קיצור ההפסקות (ההידוק מוריד 10-30%, ובלי המרווח הזה רילסים יוצאים מתחת ל-45 שניות).
2. הקטעים חוזרים מדורגים מהטוב ביותר; מבקשים --n קטעים + --reserve עתודה. האפיק מפיק את הראשונים ומחליף מהעתודה קטע שנפל.
3. שורה בתמלול עם [?] = מילה לא ברורה שתיקון התמלול סימן (lecture.transcript.fixed.unsure.json): הבחירה נמנעת מקטעים כאלה.
4. בודק שני: קריאה נפרדת לקלוד שעוברת על כל קטע שנבחר (הטקסט המלא שלו + ההקשר שסביבו + הכותרת) מול רשימת בדיקה:
   פתיחה נקייה, סגירה, עומד בפני עצמו, תוכן רגיש (כלל 18), כותרת של 3-6 מילים. פסק: ok / fix (גבולות או כותרת חדשים) / reject.
   כשל של הבודק לא עוצר את האפיק: נשארים עם הבחירה הראשונה ומציינים בקטעים.md.

שימוש: python select_highlights.py <work-dir> [--n 6] [--reserve 2] [--model opus] [--out קטעים.json] [--no-review]
work-dir = תיקיית lecture_prepare (תמלול.txt, מועמדים.md, candidates.json, transcript-in-use.txt).
"""
import os, sys, io, re, json, argparse, subprocess, time, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, save_json, cfg, claude_cli, CLAUDE_WORK_DIR, SITE_NAME, SPEAKER_NAME, SPEAKER_SHORT  # noqa: E402
# המדיניות לגבי תוכן אקטואלי או פוליטי חד היא החלטה של בעל המערכת בכל ארגון: content.sensitive_policy בהגדרות (משפט אחד שנכנס
# להוראה של הבודק השני), או כלל בקובץ highlight-lessons.txt של הארגון. ברירת המחדל לא קובעת עמדה: הקטע מסומן והצוות מחליט.
SENSITIVE_POLICY = cfg("content.sensitive_policy", "תוכן אקטואלי או פוליטי חד: נוהגים לפי הכללים שבקובץ הכללים. אם אין שם הנחיה, לא פוסלים ולא מקצרים בגללו לבד; כותבים זאת ב-note כדי שהצוות יחליט.")

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
LESSONS = os.path.join(os.path.dirname(SCRIPTS), "highlight-lessons.txt")
CLAUDE_DIR = CLAUDE_WORK_DIR
CLAUDE_CLI = claude_cli()
MIN_LEN, MAX_LEN = 45, 105     # לפני הידוק

SYSTEM = (
    "אתה עורך הווידאו של " + SITE_NAME + ". מקבלים תמלול מלא של שיעור של " + SPEAKER_SHORT + " (עם [mm:ss] בתחילת כל משפט, [SPEAKER_xx] "
    "ליד משפטים של דובר אחר, לרוב תלמיד ששואל או מגיש, ו-[?] ליד משפט שיש בו מילה לא ברורה בתמלול) וטבלת חלונות מועמדים "
    "שנבנו מכנית. המשימה: לבחור {n} קטעים לרילסים שעומדים בפני עצמם, לפי הכללים שלמטה (הם נכתבו מנתוני הערוץ ומהערות הצוות; "
    "לפעול לפיהם בדיוק). להחזיר אותם מדורגים: הקטע הכי חזק ראשון. "
    "אורך: 60-95 שניות בתמלול (אחרי קיצור ההפסקות נשארות 45-90 שניות). קטע קצר מ-55 שניות רק כשהוא נוסח, ברכה או אמירה אחת חדה ושלמה. "
    "תערובת: כ-2 אקטואליים, 2 סיפורים/משלים, 2 נצחיים (רעיון, מקור, רגש), ולא שניים על אותו רעיון. "
    "הגבולות: תחילת משפט שלם (הזמן [mm:ss] של המשפט) עד סוף משפט שלם (הזמן של המשפט הבא פחות שנייה). "
    "הפתיחה לא נשענת על מה שנאמר לפני (לא 'התשובה היא', 'אז', 'לכן', 'כלומר'), 3 השניות הראשונות בלי גמגום, "
    "בלי משפטים של דוברים אחרים בתוך הקטע, ועדיף בלי משפטים עם [?] (מילה לא ברורה תוסתר מהכתוביות). "
    "הסיום: המשפט שסוגר את הרעיון, לא משפט שמתחיל רעיון חדש ולא באמצע מחשבה. "
    "הכותרת: עברית, שאלה אחת או אמירה חדה אחת, 3-6 מילים, בלי נקודתיים ובלי שני משפטים, ומילת מפתח אחת מסומנת *ככה*. "
    "החזר JSON בלבד (בלי הסברים, בלי גדרות קוד): "
    '{"segments": [{"start": "mm:ss", "end": "mm:ss", "title": "...", "why": "משפט אחד למה נבחר", "type": "סיפור|משל|אקטואלי|נצחי|רגש|שימושי", '
    '"opening": "5 המילים הראשונות"}], "skipped": "משפט על מה לא נבחר ולמה"}'
)

REVIEW_SYSTEM = (
    "אתה הבודק השני של רילסים מתוך שיעורים של " + SPEAKER_NAME + ", לפני שהם מופקים ונשלחים לצוות. הצוות דחה רילסים קודמים כי לא "
    "היו מספיק טובים, ולכן אתה מקפיד על המבנה (פתיחה, סיום, עומד בפני עצמו, כותרת), אבל לא מצנזר תוכן חד. לכל קטע מקבלים: מספר, כותרת, סוג, והתמלול עם [mm:ss] לכל משפט; המשפטים של הקטע עצמו "
    "מסומנים ב-▶, ולפניהם ואחריהם משפטי הקשר שאינם בקטע. בדוק כל קטע מול הרשימה:\n"
    "1. פתיחה: המשפט הראשון עוצר גלילה ומובן בלי מה שנאמר לפניו. לא גשר ('התשובה היא', 'אז', 'לכן', 'וזה'), לא גמגום, לא אמצע רשימה.\n"
    "2. סיום: המשפט האחרון סוגר את הרעיון. לא נגמר באמצע מחשבה, ולא כולל משפט שפותח נושא חדש.\n"
    "3. עומד בפני עצמו: צופה שלא שמע את השיעור מבין על מה מדובר ומי אמר מה. רעיון אחד בלבד.\n"
    "4. תוכן שלא עולה לרילס (כלל 18 בכללים): רק תיאור של אלימות מינית, פגיעה בילדים, או גרפיקה של דם ומוות. אלה reject. "
    + SENSITIVE_POLICY + " לא פוסלים 'בספק'.\n"
    "5. כותרת: עברית, שאלה אחת או אמירה אחת, 3-6 מילים, נאמנה למה שנאמר בקטע, בלי נקודתיים ובלי שני משפטים, עם מילת מפתח אחת בין כוכביות.\n"
    "6. משפט עם [?] או עם [SPEAKER_xx] בתוך הקטע: להוציא אותו מהקטע אם אפשר בלי לשבור את הרעיון.\n"
    "הפסק לכל קטע: \"ok\" (מצוין כמו שהוא), \"fix\" (טוב אחרי תיקון: להחזיר start/end חדשים לפי זמני המשפטים שבהקשר, ו/או title חדש; "
    "האורך נשאר 50-100 שניות), או \"reject\" (לא ראוי לרילס). לא לתקן סתם: fix רק כשיש בעיה אמיתית מהרשימה.\n"
    "החזר JSON בלבד: {\"reviews\": [{\"i\": <מספר הקטע>, \"verdict\": \"ok|fix|reject\", \"reason\": \"משפט קצר\", "
    "\"start\": \"mm:ss\", \"end\": \"mm:ss\", \"title\": \"...\"}]} (start/end/title רק ב-fix ורק מה שמשתנה)."
)


def mmss_to_sec(s):
    p = str(s).strip().split(":")
    return int(p[0]) * 60 + float(p[1]) if len(p) == 2 else int(p[0]) * 3600 + int(p[1]) * 60 + float(p[2])


def mmss(x):
    return f"{int(x)//60:02d}:{int(x)%60:02d}"


def ask(system, prompt, model, timeout):
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", model, "--output-format", "json", "--max-turns", "1", "--tools", "",
                        "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CLAUDE_DIR, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError("claude -p נכשל: " + (r.stderr or r.stdout)[-300:])
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    ans = str(out.get("result", "")).strip()
    ans = re.sub(r"^```(?:json)?\s*|\s*```$", "", ans, flags=re.S)
    # האובייקט הראשון בתשובה בלבד: המודל מוסיף לפעמים אובייקט או הסבר אחרי ה-JSON ("Extra data", נצפה בבודק השני)
    i = ans.find("{")
    if i < 0:
        raise RuntimeError("התשובה אינה JSON: " + ans[:120])
    obj, _ = json.JSONDecoder().raw_decode(ans[i:])
    return obj


def title_problem(title):
    t = title.replace("*", "").strip()
    n = len(t.split())
    if not (2 <= n <= 7):
        return f"כותרת של {n} מילים"
    if ":" in t or len(re.findall(r"[?!.]", t.rstrip("?!."))) > 0:
        return "כותרת עם שני חלקים"
    return ""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--reserve", type=int, default=2, help="קטעי עתודה מעבר ל-n (מדורגים אחרונים)")
    ap.add_argument("--model", default="opus"); ap.add_argument("--out"); ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--no-review", action="store_true", help="בלי הבודק השני")
    a = ap.parse_args()
    w = a.work
    tr_used = open(os.path.join(w, "transcript-in-use.txt"), encoding="utf-8").read().strip()
    tr = load_json(tr_used)
    main_spk = tr.get("main_speaker")
    unsure_starts = []
    up = os.path.join(w, "lecture.transcript.fixed.unsure.json")
    if os.path.exists(up):
        try:
            unsure_starts = [u["start"] for u in load_json(up).get("unsure", [])]
        except Exception:  # noqa: BLE001
            unsure_starts = []
    segs_tr = tr["segments"]

    def line_of(sg, mark=""):
        tag = "" if (not main_spk or sg.get("speaker") in (main_spk, None)) else f" [{sg.get('speaker')}]"
        q = " [?]" if any(abs(sg["start"] - u) < 0.6 for u in unsure_starts) else ""
        return f"{mark}[{mmss(sg['start'])}]{tag}{q} {sg['text']}"

    transcript = "\n".join(line_of(sg) for sg in segs_tr)
    cands = open(os.path.join(w, "מועמדים.md"), encoding="utf-8").read()
    lessons = open(LESSONS, encoding="utf-8").read() if os.path.exists(LESSONS) else ""
    n_ask = a.n + max(0, a.reserve)
    system = SYSTEM.replace("{n}", str(n_ask)) + "\n\nהכללים (highlight-lessons.txt):\n" + lessons
    prompt = "התמלול המלא:\n" + transcript + "\n\nטבלת המועמדים (סדר קריאה בלבד):\n" + cands[:12000]
    if not CLAUDE_CLI:
        raise SystemExit("Claude Code לא נמצא")
    os.makedirs(CLAUDE_DIR, exist_ok=True)
    t0 = time.time()
    try:
        data = ask(system, prompt, a.model, a.timeout)
    except Exception as e:  # noqa: BLE001
        raise SystemExit(str(e))
    dur = tr.get("duration") or segs_tr[-1]["end"]
    words = tr.get("words", [])

    def validate(st, en, title, others):
        if not (0 <= st < en <= dur + 1):
            return f"מחוץ לשיעור: {mmss(st)}-{mmss(en)}"
        if not (MIN_LEN <= en - st <= MAX_LEN):
            return f"אורך {en-st:.0f}s לא בטווח {MIN_LEN}-{MAX_LEN}: {title}"
        if main_spk:
            ws = [x for x in words if st - 0.01 <= x["start"] <= en]
            other = sum(1 for x in ws if x.get("speaker") not in (main_spk, None))
            if ws and other / len(ws) > 0.15:
                return f"דובר אחר {int(100*other/len(ws))}%: {title}"
        if any(not (en <= o["start"] or st >= o["end"]) for o in others):
            return f"חופף לקטע אחר: {title}"
        return ""

    problems, rejected_ranges, notes = [], [], []

    def collect(d, existing):
        """קטעים שעברו את הבדיקות המכניות מתוך תשובת הבחירה (לא חופפים ל-existing)."""
        got = []
        for s in d.get("segments", []):
            try:
                st, en = mmss_to_sec(s["start"]), mmss_to_sec(s["end"])
            except Exception:
                problems.append(f"זמן לא תקין: {s}"); continue
            p = validate(st, en, s.get("title", ""), existing + got)
            if p:
                problems.append(p); rejected_ranges.append((st, en, p)); continue
            got.append({"start": round(st, 2), "end": round(en, 2), "title": s.get("title", "").strip(), "why": s.get("why", ""),
                        "type": s.get("type", ""), "opening": s.get("opening", "")})
        return got

    def review(cands_in, existing):
        """הבודק השני על רשימת קטעים. מחזיר את אלה שעברו (אחרי תיקון). כשל = מחזיר את כולם כמו שהם."""
        if not cands_in or a.no_review:
            return cands_in
        blocks = []
        for i, s in enumerate(cands_in, 1):
            ctx = [sg for sg in segs_tr if s["start"] - 30 <= sg["start"] <= s["end"] + 25]
            lines = [line_of(sg, "▶ " if s["start"] - 0.5 <= sg["start"] < s["end"] else "  ") for sg in ctx]
            blocks.append(f"### קטע {i} | כותרת: {s['title']} | סוג: {s['type']} | {mmss(s['start'])}-{mmss(s['end'])}\n" + "\n".join(lines))
        rv, err = None, ""
        for _ in range(2):   # ניסיון שני לפני שמוותרים על הבדיקה
            try:
                rv = ask(REVIEW_SYSTEM + "\n\nהכללים (highlight-lessons.txt):\n" + lessons, "\n\n".join(blocks), a.model, a.timeout); break
            except Exception as e:  # noqa: BLE001
                err = str(e)[:120]
        if rv is None:
            notes.append("הבודק השני לא רץ (" + err + "); נשארה הבחירה כמו שהיא"); return cands_in
        reviewed, n_fix, n_rej = [], 0, 0
        by_i = {int(r.get("i", 0)): r for r in rv.get("reviews", [])}
        for i, s in enumerate(cands_in, 1):
            r = by_i.get(i, {})
            verdict = str(r.get("verdict", "ok")).strip().lower()
            s["review"] = {"verdict": verdict, "reason": str(r.get("reason", ""))[:200]}
            if verdict == "reject":
                n_rej += 1; problems.append(f"הבודק השני פסל: {s['title']} ({s['review']['reason']})")
                rejected_ranges.append((s["start"], s["end"], s["review"]["reason"])); continue
            if verdict == "fix":
                new = dict(s)
                try:
                    if r.get("start"):
                        new["start"] = round(mmss_to_sec(r["start"]), 2)
                    if r.get("end"):
                        new["end"] = round(mmss_to_sec(r["end"]), 2)
                except Exception:  # noqa: BLE001
                    pass
                if str(r.get("title") or "").strip():
                    new["title"] = str(r["title"]).strip()
                p = validate(new["start"], new["end"], new["title"], existing + reviewed + cands_in[i:])
                if p:
                    s["review"]["reason"] += f" (התיקון לא הוחל: {p})"
                else:
                    if (new["start"], new["end"], new["title"]) != (s["start"], s["end"], s["title"]):
                        n_fix += 1
                    s = new
            reviewed.append(s)
        notes.append(f"הבודק השני: {n_fix} תוקנו, {n_rej} נפסלו")
        return reviewed

    segs_out = review(collect(data, []), [])
    # סבב השלמה : כשהבודק או הבדיקות המכניות השאירו פחות מ-n, מבקשים קטעים אחרים במקום אלה שנפלו, עם הסיבות.
    if len(segs_out) < a.n:
        need = a.n - len(segs_out) + 1
        taken = "\n".join(f"- {mmss(s['start'])}-{mmss(s['end'])} {s['title']}" for s in segs_out) or "(אין)"
        fell = "\n".join(f"- {mmss(st)}-{mmss(en)}: {why}" for st, en, why in rejected_ranges) or "(אין)"
        extra = (f"\n\nסבב השלמה. כבר נבחרו ואושרו (לא לחזור עליהם ולא לחפוף להם):\n{taken}\n\nקטעים שנפלו בבדיקה, עם הסיבה (לא להציע אותם שוב; "
                 f"ללמוד מהסיבות):\n{fell}\n\nלבחור עוד {need} קטעים אחרים מהשיעור שעומדים בכל הכללים, באורך 60-95 שניות. אם אין עוד קטעים "
                 "ראויים, להחזיר פחות. עדיף פחות קטעים טובים מקטע חלש.")
        try:
            more = review(collect(ask(SYSTEM.replace("{n}", str(need)) + "\n\nהכללים (highlight-lessons.txt):\n" + lessons, prompt + extra, a.model, a.timeout), segs_out), segs_out)
            notes.append(f"סבב השלמה: נוספו {len(more)}")
            segs_out += more
        except Exception as e:  # noqa: BLE001
            notes.append("סבב ההשלמה נכשל: " + str(e)[:120])
    review_note = " · ".join(notes)
    for s in segs_out:
        tp = title_problem(s["title"])
        if tp:
            s["title_warning"] = tp

    res = {"work": w, "model": a.model, "seconds": round(time.time() - t0), "n": a.n, "reserve": max(0, len(segs_out) - a.n),
           "segments": segs_out, "skipped": data.get("skipped", ""), "problems": problems, "review": review_note}
    outp = a.out or os.path.join(w, "קטעים.json")
    save_json(res, outp)
    md = ["# קטעים שנבחרו אוטומטית (" + f"{len(segs_out)}" + f", מתוכם {max(0, len(segs_out) - a.n)} עתודה)", "", "| # | זמן | כותרת | למה | סוג | בודק שני |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(segs_out, 1):
        rv_txt = (s.get("review", {}).get("verdict", "") + " " + s.get("review", {}).get("reason", "")).strip()
        md.append(f"| {i}{' (עתודה)' if i > a.n else ''} | {mmss(s['start'])}-{mmss(s['end'])} | {s['title']} | {s['why']} | {s['type']} | {rv_txt} |")
    if res["skipped"]:
        md += ["", "לא נבחר: " + res["skipped"]]
    if review_note:
        md += ["", review_note]
    if problems:
        md += ["", "נפסלו בבדיקה: " + " · ".join(problems)]
    open(os.path.splitext(outp)[0] + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"נבחרו {len(segs_out)} קטעים ב-{res['seconds']} שניות" + (f"; נפסלו {len(problems)}" if problems else "") + (f"; {review_note}" if review_note else "") + f" → {outp}")
    for s in segs_out:
        print(f"  {mmss(s['start'])}-{mmss(s['end'])} {s['title']} ({s['type']})")
    if len(segs_out) < a.n:   # פחות מהמבוקש: האפיק מחליט (עדיף פחות רילסים טובים; הרצפה ב-lecture_auto.MIN_REELS)
        sys.exit(2)


if __name__ == "__main__":
    main()
