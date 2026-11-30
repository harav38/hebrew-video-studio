# -*- coding: utf-8 -*-
"""asr_common.py - משותף לשני סקריפטי התמלול (transcribe.py, transcribe_stable.py).
1. vocabulary_prompt: משפט הפתיחה + אוצר המילים מקובץ הלקחים (היה משוכפל בשני הסקריפטים; הקוד זהה).
2. (נוסו ונפסלו, בבדיקה מול תמלול מתוקן של הקלטה ארוכה) שתי דרכים להחיל את אוצר המילים על כל
   חלון של 30 שניות ולא רק על הראשון: (א) hotwords של faster-whisper - הרסו את התמלול העברי (קטע של 55 שניות: 63 מילים
   במקום 115, לולאות ו-30 שניות ריקות); (ב) חלוקה למקטעים של עד 28 שניות בהפסקות עם initial_prompt לכל מקטע - על 55 שניות
   אותו דבר (25 הבדלים מול 24), על 5 דקות גרוע יותר (112 מול 86). המסקנה: המודל העברי (ivrit-ai) נעזר ב-prompt בעיקר
   בחלון הראשון, והחלוקה פוגעת בהקשר. נשארים עם קריאה אחת + תיקון קלוד + לקחים.
3. שומרים (guards) אחרי התמלול, לפי transcribe.py של editonny, מותאמים לעברית:
   silence_guard  מילה שכולה בתוך שקט נמדד של שנייה ומעלה נזרקת (הזיה).
   loop_guard     רצף חוזר (5+ עותקים של מילה, 4+ של 2-3 מילים, 3+ של ארוכים) - העותקים נזרקים רק אם נראים מומצאים
                  (הסתברות < 0.6, או משך < 0.08, או יותר מחצי מהם על שקט). הכלל: חזרה 3-4 פעמים = רעש של המודל.
   phrase_guard   משפטי-קרדיט שהמודל ממציא בשקט ("תודה שצפיתם", "כתוביות", "הירשמו לערוץ") נזרקים רק כשהם על שקט.
   prompt_echo    אזהרה כשהמודל "החזיר את ה-prompt": פחות ממילה לשנייה של דיבור ורוב המילים מתוך אוצר המילים.
כל השומרים מופעלים רק עם --guards; בלי הדגל הפלט זהה לקודם (האפיק החי של ההלכה לא מושפע)."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import cfg, SPEAKER_NAME  # noqa: E402

# הרמז למנוע התמלול: משפט קצר שמתאר מי מדבר ועל מה (asr.base_prompt), ומילים וצירופים שחוזרים אצל הדובר (asr.vocab_extra)
BASE_PROMPT = cfg("asr.base_prompt", "דברים של " + SPEAKER_NAME + ".")
FIXED_VOCAB = list(cfg("asr.vocab_extra", []))   # אין אוצר מילים קבוע בקוד: המילים של התחום ושל הדובר באות מההגדרות ומקובץ הלקחים
LESSONS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "transcript-lessons.txt")
# משפטים שמודלי whisper ממציאים בקטעי שקט (מסרטוני יוטיוב עם כתוביות). נזרקים רק כשהם יושבים על שקט נמדד.
HALLUCINATION_PHRASES = ["תודה שצפיתם", "תודה על הצפייה", "כתוביות", "תרגום וכתוביות", "הירשמו לערוץ", "תודה רבה לכם",
                         "לייק ותגובה", "נתראה בסרטון הבא", "כתוביות על ידי"]


def vocabulary_terms(max_words):
    terms = []
    seen = set()

    def add(t):
        t = re.sub(r"[\s,.;:!?]+$", "", t.strip().strip('"').strip())  # בלי פיסוק בסוף ("מתאמצים," → "מתאמצים")
        if not t or t in seen or t.startswith("<") or len(t.split()) > 5:
            return
        if t.count('"') % 2 == 1 or len(t) < 3:  # גרשיים לא מאוזנים (ש"ס שנחתך) או קצר מדי
            return
        seen.add(t); terms.append(t)
    for t in FIXED_VOCAB:
        add(t)
    if max_words and os.path.exists(LESSONS_FILE):
        try:
            for line in open(LESSONS_FILE, encoding="utf-8"):
                if line.startswith("#") or "=>" not in line or line.lstrip("- ").startswith("ספק"):
                    continue
                for m in re.finditer(r'=>\s*"([^"\n]+)"', line):
                    add(m.group(1))
        except Exception:
            pass
    words, out = 0, []
    for t in terms:
        n = len(t.split())
        if words + n > max_words:
            break
        out.append(t); words += n
    return out


def vocabulary_prompt(max_words):
    """משפט הפתיחה + הצורות הנכונות מקובץ הלקחים (הצד הימני של כל "=> נכון") + מילות מפתח קבועות, מופרדות בפסיקים.
    זה מכוון את מנוע התמלול בשורש, לפני תיקון Claude . initial_prompt ארוך מדי עלול לגרום להזיות, ולכן תקרה."""
    out = vocabulary_terms(max_words)
    return BASE_PROMPT + " " + ", ".join(out) + "." if out else BASE_PROMPT


# ---------------- שומרים ----------------
def _norm(t):
    return re.sub(r"[^א-ת\w]+", "", t or "")


def _frac_silent(db, thr, s, e, hop):
    i0, i1 = int(s / hop), max(int(s / hop) + 1, int(e / hop))
    seg = db[i0:i1]
    return float((seg < thr).mean()) if len(seg) else 0.0


def apply_guards(words, db, th, hop=0.010, prompt_terms=()):
    """מקבל רשימת מילים [{text,start,end,prob?}] ומעטפת. מחזיר (מילים שנשארו, דוח dict)."""
    thr = th["thr"]
    report = {"silence": [], "loop": [], "phrase": [], "prompt_echo": None}
    keep = []
    # 1. מילה שכולה בתוך שקט של שנייה ומעלה
    for w in words:
        s, e = w["start"], w["end"]
        # whisper מקדים מילים (עד חצי שנייה לפני הדיבור עצמו), לכן החלון כולל 0.25 שניות אחרי
        i0, i1 = max(0, int((s - 0.05) / hop)), max(int(s / hop) + 1, int((e + 0.25) / hop) + 1)
        if i1 <= len(db) and (db[i0:i1] < thr).all():
            # כמה שקט רצוף סביב המילה?
            a_, b_ = i0, i1
            while a_ > 0 and db[a_ - 1] < thr:
                a_ -= 1
            while b_ < len(db) and db[b_] < thr:
                b_ += 1
            if (b_ - a_) * hop >= 1.0:
                report["silence"].append((w["text"], s)); continue
        keep.append(w)
    words = keep
    # 2. משפטי-קרדיט על שקט
    texts = [_norm(w["text"]) for w in words]
    drop = set()
    for ph in HALLUCINATION_PHRASES:
        toks = [_norm(x) for x in ph.split()]
        n = len(toks)
        for i in range(len(texts) - n + 1):
            if texts[i:i + n] == toks and _frac_silent(db, thr, words[i]["start"], words[i + n - 1]["end"], hop) > 0.5:
                drop.update(range(i, i + n)); report["phrase"].append((ph, words[i]["start"]))
    words = [w for i, w in enumerate(words) if i not in drop]
    # 3. לולאות
    texts = [_norm(w["text"]) for w in words]
    drop = set(); i = 0
    while i < len(words):
        found = False
        for n in (1, 2, 3, 4, 5, 6):
            if i + n > len(texts):
                break
            unit = texts[i:i + n]
            if not any(unit):
                continue
            reps = 1
            while i + (reps + 1) * n <= len(texts) and texts[i + reps * n:i + (reps + 1) * n] == unit:
                reps += 1
            need = 5 if n == 1 else (4 if n <= 3 else 3)
            if reps >= need:
                # העותקים אחרי הראשון נזרקים רק אם נראים מומצאים
                for r_ in range(1, reps):
                    ws = words[i + r_ * n:i + (r_ + 1) * n]
                    invented = any(w.get("prob", 1.0) < 0.6 or (w["end"] - w["start"]) < 0.08 for w in ws) or \
                        _frac_silent(db, thr, ws[0]["start"], ws[-1]["end"], hop) > 0.5
                    if invented:
                        drop.update(range(i + r_ * n, i + (r_ + 1) * n))
                if any(k in drop for k in range(i + n, i + reps * n)):
                    report["loop"].append((" ".join(w["text"] for w in words[i:i + n]), reps, words[i]["start"]))
                i += reps * n; found = True; break
        if not found:
            i += 1
    words = [w for i, w in enumerate(words) if i not in drop]
    # 4. הד של ה-prompt
    if words and prompt_terms:
        speech_s = float((db >= thr).sum()) * hop
        pt = set(_norm(x) for t in prompt_terms for x in t.split())
        inprompt = sum(1 for w in words if _norm(w["text"]) in pt)
        if speech_s > 5 and len(words) / speech_s < 1.0 and inprompt / len(words) > 0.5:
            report["prompt_echo"] = f"{len(words)} מילים ב-{speech_s:.0f} שניות דיבור, {inprompt} מתוכן מאוצר המילים: כנראה המודל החזיר את ה-prompt. לתמלל שוב עם --vocab-words 0"
    return words, report


def guards_summary(report):
    parts = []
    if report["silence"]:
        parts.append(f"{len(report['silence'])} מילים בתוך שקט")
    if report["loop"]:
        parts.append(f"{len(report['loop'])} לולאות (" + ", ".join(f"«{t}»×{r}" for t, r, s in report["loop"][:4]) + ")")
    if report["phrase"]:
        parts.append(f"{len(report['phrase'])} משפטי-קרדיט על שקט")
    if report["prompt_echo"]:
        parts.append("אזהרה: " + report["prompt_echo"])
    return "שומרים: " + ("; ".join(parts) if parts else "לא הוסר כלום")


def rebuild_segments(segments, words):
    """אחרי הסרת מילים: הטקסט של כל סגמנט נבנה מחדש מהמילים שנשארו בטווח שלו; סגמנט ריק נזרק."""
    out = []
    for s in segments:
        ws = [w["text"] for w in words if w["start"] >= s["start"] - 0.01 and w["end"] <= s["end"] + 0.01]
        if ws:
            out.append(dict(s, text=" ".join(ws)))
    return out
