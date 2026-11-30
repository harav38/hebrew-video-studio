# -*- coding: utf-8 -*-
"""
claude_fix.py - תיקון תמלול אוטומטי בקלוד, גם לשיעור ארוך (שודרג).

אותו מנגנון כמו באפיק הסרטון היומי (halacha_auto.fix_transcript_with_claude, מודל Opus),
בלי לגעת בסקריפט החי של ההלכה: כאן הסגמנטים נשלחים ב**מנות** (ברירת מחדל 40 סגמנטים לקריאה, עד 3 קריאות במקביל),
כי שיעור של שעה הוא 500-800 סגמנטים ושליחה אחת לא נכנסת בזמן הקריאה. קובץ הלקחים המשותף (transcript-lessons.txt)
נכנס להוראת המערכת כמו באפיק היומי, כך שכל תיקון שאושר פעם אחת תקף גם כאן.

ארבעה עקרונות (נוספו אחרי רילסים שיצאו עם תקלות בכתוביות):
1. ההגנה מפני שכתוב נמדדת לפי דמיון אותיות ולא לפי אחוז מילים שהוחלפו. עד היום פסוק מעוות ("על יעזבנו ועל יצשינו" →
   "אל יעזבנו ואל יטשנו") נזרק כ"חשד לשכתוב" כי 75% מהמילים השתנו, בדיוק במקום שהתיקון הכי נחוץ.
2. הקשר: כל מנה מקבלת את שם השיעור ו-4 משפטים לפניה ו-3 אחריה (לקריאה בלבד), ולרילס קצר גם תמלול שני של אותו קטע (--alt).
3. "unsure": מילה חסרת פשר שקלוד לא יודע מה נאמר במקומה לא מנוחשת ולא נשארת בשקט: היא מסומנת, ונכתבת ל-<out>.unsure.json.
   הצינור מסתיר אותה מהכתוביות ומדווח לקבוצה (produce_reels.py), ובחירת הקטעים רואה אותה (select_highlights.py).
4. מנה שנכשלה מנוסה פעם שנייה לפני שמוותרים עליה.

שימוש: python claude_fix.py lecture.transcript.json [--out lecture.transcript.fixed.json] [--chunk 40] [--parallel 3]
       [--model opus] [--kind lecture|halacha] [--report תיקוני-תמלול.txt] [--title "שם השיעור"] [--alt second.transcript.json]
יוצא: קובץ JSON מתוקן (זמני המילים נשמרים דרך apply_fixes.py), קובץ .txt עם [mm:ss] לכל משפט, דוח תיקונים, וקובץ unsure.
קוד יציאה 0 גם כשלא היה מה לתקן. כשל של Claude = ממשיכים עם המקור ומדווחים (לא עוצרים את האפיק).
"""
import os, sys, re, json, time, argparse, datetime, subprocess, shutil, difflib
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, save_json, claude_cli, CLAUDE_WORK_DIR, SPEAKER_NAME, CONTENT_DAILY, CONTENT_LONG, CONTENT_LONG_CONTEXT  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
LESSONS_FILE = os.path.join(os.path.dirname(SCRIPTS), "transcript-lessons.txt")
CLAUDE_FIX_DIR = CLAUDE_WORK_DIR  # ספריית עבודה ריקה: בלי CLAUDE.md, בלי הוקים
CLAUDE_CLI = claude_cli()
SEG_MAX_WORD_RATIO = 0.6      # סגמנט שרוב המילים שלו הוחלפו נבדק גם לפי דמיון אותיות (למטה)
SEG_MIN_WORDS_FOR_RATIO = 4
SEG_MIN_CHAR_SIM = 0.55       # מתחת לזה (ורוב המילים הוחלפו) = שכתוב, מדולג; מעל = תיקון של מילים שנשמעות דומה
CONTEXT_BEFORE, CONTEXT_AFTER = 4, 3

SYSTEM = {
    "halacha": (
        "זה תמלול אוטומטי של " + CONTENT_DAILY + " בעברית של " + SPEAKER_NAME + ", מחולק לסגמנטים של כתוביות. "),
    "lecture": (
        "זה חלק מתמלול אוטומטי של " + CONTENT_LONG + " בעברית של " + SPEAKER_NAME + " (" + CONTENT_LONG_CONTEXT + "), "
        "מחולק לסגמנטים של כתוביות. "),
}
SYSTEM_BODY = (
    "תקן רק שגיאות תמלול ברורות: מילים שנשמעות דומה ויצאו שגויות (למשל \"תמל\" במקום \"אמה\", \"ארס\" במקום \"הרס\", "
    "\"עורבות\" במקום \"אורוות\"), מילים שבורות, שמות ומונחים תורניים (ש\"ס, פוסקים, שמות ספרים, שמות רבנים, שמות מקומות), "
    "ראשי תיבות ופסוקים, וגם שגיאות כתיב של מנוע התמלול (אות כפולה: \"ייראת\" => \"יראת\"; \"עליו בשלום\" => \"עליו השלום\"; "
    "\"מתאמצעים\" => \"מתאמצים\"; \"מדרבל\" => \"מדרבן\"). כל שגיאה כזו חייבת להיות מתוקנת, גם אם יש הרבה כאלה. "
    "פסוק, מאמר חז\"ל או ביטוי בארמית שהתמלול עיוות מתוקן לנוסח המדויק שלו גם כשרוב מילות הסגמנט משתנות, כל עוד הצליל דומה "
    "למה שכתוב (\"על יעזבנו ועל יצשינו\" => \"אל יעזבנו ואל יטשנו\"). "
    "אל תשנה ניסוח, סדר מילים, דקדוק, סגנון דיבור או תוכן. אל תוסיף ואל תמחק משפטים. "
    "שמור על מספר הסגמנטים ועל המזהים בדיוק. תעתיק של ביטוי לועזי נשאר באותיות עבריות כפי שנאמר, אלא אם זה ביטוי מוכר, ואז בכתיב המקובל. "
    "לפני הסגמנטים מופיעים נושא השיעור והקשר (משפטים לפני ואחרי, ולפעמים תמלול שני של אותו קטע): הם לקריאה בלבד, כדי להכריע "
    "מה נאמר; לא לתקן אותם ולא להחזיר אותם. כשהתמלול השני שונה מהסגמנט, לבחור את מה שהגיוני בהקשר ונשמע דומה. "
    "מילה או צירוף חסרי פשר שאינך יודע מה נאמר במקומם (ג'יבריש, מילה שלא קיימת, מילה תלושה בסוף הקטע): לא לנחש. להשאיר את "
    "הטקסט כמו שהוא ולהוסיף לאובייקט של אותו סגמנט שדה \"unsure\" עם המילים האלה בדיוק כפי שהן כתובות. "
    "אם אינך בטוח בתיקון, השאר כמו שהוא. החזר JSON בלבד: מערך של אובייקטים {\"id\": <מספר>, \"text\": \"<הטקסט המתוקן או המקורי>\"} "
    "(ועם \"unsure\": \"<המילים>\" רק כשצריך), בלי הסברים ובלי גדרות קוד."
)
_STRIP_RE = re.compile(r"[^\u05d0-\u05eaA-Za-z0-9 ]+")


def build_system(kind):
    system = SYSTEM.get(kind, SYSTEM["lecture"]) + SYSTEM_BODY
    if os.path.exists(LESSONS_FILE):
        lessons = [l.strip() for l in open(LESSONS_FILE, encoding="utf-8") if l.strip() and not l.startswith("#")]
        if lessons:
            system += "\n\nלקחים מתיקונים קודמים של הצוות (לפעול לפיהם):\n" + "\n".join(lessons)
    return system


def rewrite_suspect(old, new):
    """האם התיקון נראה כמו שכתוב ולא כמו תיקון תמלול? מחזיר (חשוד, אחוז מילים שהוחלפו, דמיון אותיות)."""
    ot, nt = old.split(), new.split()
    word_ratio = 1 - difflib.SequenceMatcher(a=ot, b=nt, autojunk=False).ratio()
    char_sim = difflib.SequenceMatcher(a=_STRIP_RE.sub("", old), b=_STRIP_RE.sub("", new), autojunk=False).ratio()
    if len(ot) < SEG_MIN_WORDS_FOR_RATIO or word_ratio <= SEG_MAX_WORD_RATIO:
        return False, word_ratio, char_sim
    too_different_len = abs(len(nt) - len(ot)) > max(2, round(0.34 * len(ot)))
    return (char_sim < SEG_MIN_CHAR_SIM or too_different_len), word_ratio, char_sim


def ask_claude(system, items, model, timeout, header=""):
    """קריאה אחת ל-claude -p על מנה של סגמנטים. מחזיר ({id: text}, {id: unsure}) או זורק."""
    prompt = header + "הסגמנטים לתיקון:\n" + json.dumps(items, ensure_ascii=False)
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", model, "--output-format", "json", "--max-turns", "1",
                        "--tools", "", "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=CLAUDE_FIX_DIR, timeout=timeout, shell=CLAUDE_CLI.lower().endswith(".cmd"))
    if r.returncode != 0:
        raise RuntimeError(f"claude -p נכשל (קוד {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    answer = str(out.get("result", "")).strip()
    answer = re.sub(r"^```(?:json)?\s*|\s*```$", "", answer, flags=re.S).strip()
    m = re.search(r"\[.*\]", answer, flags=re.S)
    if m:
        answer = m.group(0)
    fixed = json.loads(answer)
    ids = [x["id"] for x in items]
    by_id = {int(x["id"]): str(x["text"]).strip() for x in fixed}
    if sorted(by_id) != sorted(ids):
        raise RuntimeError(f"מזהים לא תואמים (נשלחו {len(ids)}, חזרו {len(by_id)})")
    unsure = {int(x["id"]): str(x["unsure"]).strip() for x in fixed if str(x.get("unsure") or "").strip()}
    return by_id, unsure


def _segment_words(words, seg):
    return [w for w in words if w["start"] >= seg["start"] - 0.01 and w["end"] <= seg["end"] + 0.01]


def _word_fixes(old_tokens, new_tokens):
    """הבדל בין שני רצפי מילים → שורות 'שגוי => נכון' עם עוגן של מילת הקשר מכל צד (כמו באפיק היומי)."""
    out = []
    if not old_tokens:
        return out
    sm = difflib.SequenceMatcher(a=old_tokens, b=new_tokens, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        li, ri = max(i1 - 1, 0), min(i2 + 1, len(old_tokens))
        left = old_tokens[li:ri]
        right = old_tokens[li:i1] + new_tokens[j1:j2] + old_tokens[i2:ri]
        if left and right and left != right:
            out.append((" ".join(left), " ".join(right)))
    return out


def write_txt(tr_json_path, txt_path):
    t = load_json(tr_json_path)
    with open(txt_path, "w", encoding="utf-8") as f:
        for s in t["segments"]:
            f.write(f"[{int(s['start'])//60:02d}:{int(s['start'])%60:02d}] {s['text']}\n")


def unsure_path(out_json):
    return os.path.splitext(out_json)[0] + ".unsure.json"


def fix_transcript(tr_json, out_json, kind="lecture", model="opus", chunk=40, parallel=3, timeout=240, log=print, title="", alt=None):
    """מחזיר (נתיב json לשימוש, דוח, מספר תיקוני מילים). כשל = (המקור, דוח עם הסיבה, 0).
    תוצר לוואי: <out>.unsure.json = רשימת {id, start, end, text, unsure} (ריקה כשאין)."""
    t = load_json(tr_json)
    segs = t["segments"]
    if not CLAUDE_CLI:
        return tr_json, "תיקון לא בוצע: Claude Code (claude) לא נמצא במחשב", 0
    os.makedirs(CLAUDE_FIX_DIR, exist_ok=True)
    system = build_system(kind)
    items = [{"id": i, "start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"]} for i, s in enumerate(segs)]
    chunks = [items[i:i + chunk] for i in range(0, len(items), chunk)]
    alt_words = []
    if alt and os.path.exists(alt):
        try:
            alt_words = load_json(alt).get("words", [])
        except Exception:  # noqa: BLE001
            alt_words = []
    t0 = time.time()
    results, unsure_all, errors = {}, {}, []

    def header_for(ci):
        first, last = chunks[ci][0]["id"], chunks[ci][-1]["id"]
        h = []
        if title:
            h.append("נושא השיעור: " + title)
        before = [segs[i]["text"] for i in range(max(0, first - CONTEXT_BEFORE), first)]
        after = [segs[i]["text"] for i in range(last + 1, min(len(segs), last + 1 + CONTEXT_AFTER))]
        if before:
            h.append("הקשר לפני (לקריאה בלבד):\n" + "\n".join(before))
        if after:
            h.append("הקשר אחרי (לקריאה בלבד):\n" + "\n".join(after))
        if alt_words:
            s0, e0 = segs[first]["start"] - 1.0, segs[last]["end"] + 1.0
            alt_txt = " ".join(w["text"] for w in alt_words if s0 <= w["start"] <= e0)
            if alt_txt.strip():
                h.append("תמלול שני של אותו קטע (לקריאה בלבד, גם הוא טועה לפעמים):\n" + alt_txt)
        return ("\n\n".join(h) + "\n\n") if h else ""

    def job(ci):
        err = None
        for attempt in range(2):   # מנה שנכשלה מנוסה פעם שנייה 
            try:
                by_id, uns = ask_claude(system, chunks[ci], model, timeout, header_for(ci))
                return ci, by_id, uns, None
            except Exception as e:  # noqa: BLE001
                err = f"מנה {ci+1}/{len(chunks)}: {str(e)[:160]}"
        return ci, {}, {}, err

    with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
        for ci, by_id, uns, err in ex.map(job, range(len(chunks))):
            if err:
                errors.append(err); log("  " + err)
            results.update(by_id); unsure_all.update(uns)
    elapsed = round(time.time() - t0, 1)
    report = [f"תיקון תמלול אוטומטי (Claude Code, מודל {model}, {len(chunks)} מנות של עד {chunk} סגמנטים), {datetime.datetime.now():%d.%m.%Y %H:%M}",
              f"סגמנטים: {len(segs)} | זמן: {elapsed} שניות" + (f" | מנות שנכשלו (נשארו כמקור): {len(errors)}" if errors else "")]
    report += ["  " + e for e in errors]
    changed = [(i, segs[i]["text"].strip(), results[i]) for i in range(len(segs)) if i in results and results[i] != segs[i]["text"].strip()]
    kept = []
    for i, o, n in changed:
        suspect, word_ratio, char_sim = rewrite_suspect(o, n)
        if suspect:
            report.append(f"  [{i}] דולג (חשד לשכתוב, {int(word_ratio*100)}% מהמילים הוחלפו, דמיון אותיות {int(char_sim*100)}%): {o}\n      → {n}")
        else:
            kept.append((i, o, n))
    fixes = []
    for i, o, n in kept:
        old_tokens = [w["text"] for w in _segment_words(t["words"], segs[i])] or o.split()
        fixes += _word_fixes(old_tokens, n.split())
    seen, uniq = set(), []
    for l, r in fixes:
        if (l, r) not in seen and l != r:
            seen.add((l, r)); uniq.append((l, r))
    report.append(f"סגמנטים שתוקנו: {len(kept)} | תיקוני מילים: {len(uniq)}")
    report += [f"  {l}  →  {r}" for l, r in uniq]
    unsure_list = [{"id": i, "start": round(segs[i]["start"], 2), "end": round(segs[i]["end"], 2), "text": results.get(i, segs[i]["text"]), "unsure": u}
                   for i, u in sorted(unsure_all.items()) if 0 <= i < len(segs)]
    if unsure_list:
        report.append(f"מילים לא ברורות (לא נוחשו, מסומנות): {len(unsure_list)}")
        report += [f"  [{u['id']}] {int(u['start'])//60:02d}:{int(u['start'])%60:02d} «{u['unsure']}» בתוך: {u['text']}" for u in unsure_list]
    try:
        save_json({"source": tr_json, "failed_chunks": len(errors), "unsure": unsure_list}, unsure_path(out_json))
    except Exception:  # noqa: BLE001
        pass
    log(f"  תיקון תמלול (Claude): {len(kept)} סגמנטים, {len(uniq)} תיקוני מילים, {len(unsure_list)} לא ברורות ב-{elapsed} שניות")
    if not uniq:
        return tr_json, "\n".join(report), 0
    work = os.path.dirname(os.path.abspath(out_json))
    fixes_path = os.path.join(work, os.path.splitext(os.path.basename(out_json))[0] + ".fixes-auto.txt")
    open(fixes_path, "w", encoding="utf-8").write("\n".join(f"{l} => {r}" for l, r in uniq) + "\n")
    r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "apply_fixes.py"), tr_json, fixes_path, "--out", out_json],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in (0, 2) or not os.path.exists(out_json):
        report.append("החלת התיקונים נכשלה: " + (r.stderr or r.stdout)[-300:])
        return tr_json, "\n".join(report), 0
    missed = [l for l in (r.stdout or "").splitlines() if l.startswith("לא נמצא בתמלול")]
    if missed:
        report.append(f"תיקונים שלא נתפסו בהחלה ({len(missed)}):")
        report += ["  " + l for l in missed[:20]]
    write_txt(out_json, out_json.replace(".json", ".txt"))
    return out_json, "\n".join(report), len(uniq)


def main():
    ap = argparse.ArgumentParser(description="תיקון תמלול בקלוד במנות (שיעור ארוך)")
    ap.add_argument("transcript"); ap.add_argument("--out"); ap.add_argument("--kind", choices=["lecture", "halacha"], default="lecture")
    ap.add_argument("--model", default="opus"); ap.add_argument("--chunk", type=int, default=40); ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=240); ap.add_argument("--report")
    ap.add_argument("--title", default="", help="שם השיעור, כהקשר לתיקון"); ap.add_argument("--alt", help="תמלול שני של אותו קטע (json), כהקשר")
    a = ap.parse_args()
    out = a.out or a.transcript.replace(".json", ".fixed.json")
    used, report, n = fix_transcript(a.transcript, out, a.kind, a.model, a.chunk, a.parallel, a.timeout, title=a.title, alt=a.alt)
    rep_path = a.report or os.path.join(os.path.dirname(os.path.abspath(out)), "תיקוני-תמלול.txt")
    open(rep_path, "w", encoding="utf-8").write(report + "\n")
    n_unsure = 0
    try:
        n_unsure = len(load_json(unsure_path(out)).get("unsure", []))
    except Exception:  # noqa: BLE001
        pass
    print(report.splitlines()[0]); print(f"תיקוני מילים: {n} | לא ברורות: {n_unsure} | תמלול לשימוש: {used} | דוח: {rep_path}")


if __name__ == "__main__":
    main()
