# -*- coding: utf-8 -*-
"""
highlight_candidates.py - איתור קטעים מועמדים לרילס מתוך תמלול של שיעור ארוך (פורמט 3).

הסקריפט לא מחליט מה "טוב". הוא עושה את העבודה המכנית והמדויקת שקלוד לא טוב בה על שעה של טקסט:
בונה חלונות של 40-95 שניות שמתחילים בתחילת משפט ונגמרים בסוף משפט (רצוי לפני הפסקה), ומחשב לכל חלון
סימנים שניתן למדוד: פתיחה בשאלה, סימני סיפור, דמויות (רבנים, אישי ציבור...), מקורות, אקטואליה, רגש,
קצב דיבור, "פתיחה חלשה" (מתחיל באמצע רעיון), ותלות בהקשר. הציון המספרי הוא רק סדר לקריאה.
קלוד קורא את התמלול המלא + הטבלה הזו ובוחר לפי הכללים בסקיל lecture-highlights, והמשתמש מאשר.

שימוש: python highlight_candidates.py lecture.transcript.fixed.json [--min 40] [--max 95] [--top 30]
       [--out-json candidates.json] [--out-md מועמדים.md] [--lessons highlight-lessons.txt]
"""
import os, sys, re, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, save_json, cfg  # noqa: E402

QUESTION_OPENERS = ("למה", "מה", "איך", "מי", "האם", "מתי", "איפה", "כמה", "מדוע", "איזה", "איזו", "אז מה", "למה בעצם", "מה זה", "מה הסוד")
WEAK_OPENERS = ("ו", "אז", "אבל", "כי", "וזה", "זה", "שהוא", "והוא", "ולכן", "אם כן", "ואז", "וגם", "כלומר", "זאת אומרת", "אוקיי", "טוב", "נו", "ואמרנו", "כמו שאמרנו", "אמרנו")
CONTEXT_REFS = ("כמו שאמרנו", "כמו שאמרתי", "אמרנו", "דיברנו", "הזכרנו", "ראינו קודם", "זה מה ש", "אותו דבר", "כנ\"ל", "חזרנו ל")
STORY = ("פעם אחת", "פעם", "סיפור", "אמר לי", "אמרה לי", "בא אליי", "באה אליי", "שאל אותי", "שאלה אותי", "היה מעשה", "מעשה ב",
         "הגיע אליי", "זוכר", "אני זוכר", "כשהייתי", "כשהיינו", "אבא שלי", "אבא", "אמא שלי", "סבא", "הלכתי", "נסעתי", "ישבנו", "קרה",
         "סיפר לי", "סיפרה לי", "באו אליו", "אמר לו", "אמרה לו", "ענה לו", "ענה לה")
# דמויות שהזכרתן מעלה את הציון של קטע (אנשים שהקהל של הדובר מכיר ומעריך): content.figures_extra בהגדרות. אין רשימה קבועה בקוד.
FIGURES = tuple(cfg("content.figures_extra", []))
SOURCES = ("כתוב", "פסוק", "הגמרא", "הגמרא אומרת", "חז\"ל", "המדרש", "הזוהר", "שולחן ערוך", "הרמב\"ם", "ההלכה", "המשנה", "התורה אומרת",
           "נאמר", "אומר הפסוק", "אומרת הגמרא", "רבותינו", "חכמים אמרו", "הנביא")
# מילים שמסמנות נושא אקטואלי (מעלות ציון): content.hot_terms בהגדרות. ברירת המחדל ניטרלית; כל ארגון ממלא את שלו.
ACTUAL = tuple(cfg("content.hot_terms", ["אקטואליה", "חדשות", "השבוע", "בימים האלה", "בחירות", "ממשלה", "כנסת", "תקשורת"]))
EMOTION = ("חייב", "חייבים", "אסור", "בושה", "חוצפה", "נס", "פלא", "בוכה", "בכה", "בכתה", "דמעות", "שמחה", "אהבה", "מוות", "מת", "נהרג",
           "נפל", "קדוש", "קדושה", "גאולה", "משיח", "פחד", "אמונה", "ביטחון", "ניצחון", "ניצחנו", "כוח", "עוצמה", "ברכה", "מיליון", "עצום",
           "מדהים", "לא ייאמן", "לא יאומן", "שקר", "אמת", "צודק", "טועה", "טעות", "סכנה", "חיים", "נשמה", "שכינה")
HUMOR = ("צוחק", "צחוק", "בדיחה", "חחח", "נו באמת", "תגידו", "תשמעו")
PUNCT_END = ".?!"


def mmss(t):
    t = int(round(t)); return f"{t//60:02d}:{t%60:02d}"


def count_any(text, terms):
    return sum(text.count(term) for term in terms)


def first_words(text, n):
    return " ".join(text.split()[:n])


def starts_with_any(text, terms):
    tx = text.strip()
    return any(tx == t or tx.startswith(t + " ") or tx.startswith(t + ",") for t in terms)


def load_lessons(path):
    """קובץ לקחים לבחירת קטעים (highlight-lessons.txt): שורות '+מילה' (מחזק) / '-מילה' (מחליש). אופציונלי."""
    plus, minus = [], []
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line.startswith("+") and len(line) > 1:
                plus.append(line[1:].strip())
            elif line.startswith("-") and len(line) > 1 and not line.startswith("--"):
                minus.append(line[1:].strip())
    return plus, minus


def build(tr, min_len, max_len, plus_terms, minus_terms):
    segs = [s for s in tr["segments"] if s["text"].strip()]
    main_spk = tr.get("main_speaker")  # קיים רק אחרי diarize.py --transcript
    words = tr.get("words", [])
    total = tr.get("duration") or (segs[-1]["end"] if segs else 0)
    # הפסקה אחרי כל סגמנט (רווח עד הסגמנט הבא)
    gaps = [max(0.0, segs[i + 1]["start"] - segs[i]["end"]) if i + 1 < len(segs) else 2.0 for i in range(len(segs))]
    cands = []
    for i, s in enumerate(segs):
        prev_closed = (i == 0) or segs[i - 1]["text"].strip()[-1:] in PUNCT_END or (segs[i]["start"] - segs[i - 1]["end"]) > 0.9
        best = None
        j = i
        while j < len(segs) and segs[j]["end"] - s["start"] <= max_len:
            dur = segs[j]["end"] - s["start"]
            closed = segs[j]["text"].strip()[-1:] in PUNCT_END
            if dur >= min_len and (closed or gaps[j] > 1.0):
                # ניקוד סיום: הפסקה אחרי המשפט עדיפה; קרוב ל-60-75 שניות עדיף
                end_score = (2 if gaps[j] > 1.0 else 0) + (1 if closed else 0) - abs(dur - 68) / 40
                if best is None or end_score > best[0]:
                    best = (end_score, j)
            j += 1
        if best is None:
            continue
        j = best[1]
        start, end = s["start"], segs[j]["end"]
        text = " ".join(x["text"].strip() for x in segs[i:j + 1])
        dur = end - start
        ws = [w for w in words if w["start"] >= start - 0.01 and w["end"] <= end + 0.01]
        nwords = len(ws) or len(text.split())
        # הפסקות בתוך החלון (פוטנציאל הידוק)
        long_gaps = 0.0
        for k in range(1, len(ws)):
            g = ws[k]["start"] - ws[k - 1]["end"]
            if g > 0.7:
                long_gaps += g - 0.25
        opener = first_words(text, 14)
        first_seg = segs[i]["text"].strip()
        f = {
            "hook_question": int("?" in first_seg or starts_with_any(first_seg, QUESTION_OPENERS)),
            "questions": text.count("?"),
            "story": count_any(text, STORY),
            "figures": count_any(text, FIGURES),
            "sources": count_any(text, SOURCES),
            "actual": count_any(text, ACTUAL),
            "emotion": count_any(text, EMOTION),
            "humor": count_any(text, HUMOR),
            "exclaim": text.count("!"),
            "wps": round(nwords / dur, 2) if dur else 0,
            "tighten_sec": round(long_gaps, 1),
            "weak_start": int(starts_with_any(first_seg, WEAK_OPENERS) or not prev_closed),
            "context_ref": int(any(r in first_words(text, 25) for r in CONTEXT_REFS)),
            "other_speaker": round(sum(1 for w in ws if w.get("speaker") not in (main_spk, None)) / max(1, len(ws)), 2) if main_spk else 0,
            "plus": count_any(text, plus_terms) if plus_terms else 0,
            "minus": count_any(text, minus_terms) if minus_terms else 0,
        }
        score = (12 * f["hook_question"] + 2 * min(f["questions"], 4) + 4 * min(f["story"], 3) + 4 * min(f["figures"], 3)
                 + 2 * min(f["sources"], 2) + 2 * min(f["actual"], 3) + 1 * min(f["emotion"], 5) + 3 * min(f["humor"], 2)
                 + 1 * min(f["exclaim"], 3) - 14 * f["weak_start"] - 10 * f["context_ref"] + 5 * min(f["plus"], 3) - 8 * min(f["minus"], 3))
        if f["wps"] and f["wps"] < 1.5:
            score -= 6   # איטי מאוד: לרוב קריאה מהספר או הפסקות ארוכות
        if f["other_speaker"] > 0.15:
            score -= 25  # יותר מ-15% מהמילים של דובר אחר (שאלה מהקהל, דיבור הדדי): כמעט אף פעם לא רילס
        elif f["other_speaker"] > 0.05:
            score -= 8
        if 55 <= dur <= 80:
            score += 3   # האורך הנוח ביותר לרילס
        score = max(0, min(100, 35 + score))
        cands.append({"idx": len(cands), "start": round(start, 2), "end": round(end, 2), "dur": round(dur, 1), "seg_from": i, "seg_to": j,
                      "words": nwords, "opener": opener, "closer": " ".join(text.split()[-10:]), "features": f, "score": score, "text": text})
    # דילול: מועמדים שמתחילים בתוך 12 שניות זה מזה - נשאר הגבוה
    cands.sort(key=lambda c: c["start"])
    thinned = []
    for c in cands:
        if thinned and c["start"] - thinned[-1]["start"] < 12:
            if c["score"] > thinned[-1]["score"]:
                thinned[-1] = c
        else:
            thinned.append(c)
    for n, c in enumerate(thinned):
        c["idx"] = n
    return thinned, total


def write_md(cands, total, path, top, src_name):
    ranked = sorted(cands, key=lambda c: -c["score"])[:top]
    lines = [f"# קטעים מועמדים לרילס: {src_name}", "",
             f"אורך השיעור: {mmss(total)} · חלונות שנבנו: {len(cands)} · מוצגים {len(ranked)} הגבוהים לפי הסימנים המכניים.",
             "הציון הוא סדר קריאה בלבד. קלוד בוחר לפי הכללים בסקיל lecture-highlights, המשתמש מאשר.", "",
             "| # | זמן | אורך | ציון | סימנים | פתיחה | סיום |", "|---|---|---|---|---|---|---|"]
    for c in ranked:
        f = c["features"]; tags = []
        if f["hook_question"]: tags.append("פתיחה בשאלה")
        if f["questions"] > 1: tags.append(f"שאלות {f['questions']}")
        if f["story"]: tags.append(f"סיפור {f['story']}")
        if f["figures"]: tags.append(f"דמויות {f['figures']}")
        if f["sources"]: tags.append(f"מקורות {f['sources']}")
        if f["actual"]: tags.append(f"אקטואליה {f['actual']}")
        if f["emotion"] >= 3: tags.append(f"רגש {f['emotion']}")
        if f["humor"]: tags.append("הומור?")
        if f["weak_start"]: tags.append("⚠ פתיחה חלשה")
        if f["context_ref"]: tags.append("⚠ תלוי בהקשר")
        if f["other_speaker"] > 0.05: tags.append(f"⚠ דובר נוסף {int(f['other_speaker']*100)}%")
        if f["tighten_sec"] >= 4: tags.append(f"הידוק -{f['tighten_sec']}s")
        if f["wps"] < 1.5: tags.append("איטי")
        lines.append(f"| {c['idx']} | {mmss(c['start'])}-{mmss(c['end'])} | {c['dur']:.0f}s | {c['score']} | {', '.join(tags) or '-'} | {c['opener']}… | …{c['closer']} |")
    lines += ["", "## כל המועמדים לפי סדר השיעור (ציון בסוגריים)", ""]
    lines += [f"- {c['idx']} · {mmss(c['start'])}-{mmss(c['end'])} ({c['dur']:.0f}s, {c['score']}): {c['opener']}…" for c in cands]
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description="קטעים מועמדים לרילס מתמלול של שיעור")
    ap.add_argument("transcript"); ap.add_argument("--min", type=float, default=40); ap.add_argument("--max", type=float, default=95)
    ap.add_argument("--top", type=int, default=30); ap.add_argument("--out-json"); ap.add_argument("--out-md")
    ap.add_argument("--lessons", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "highlight-lessons.txt"))
    a = ap.parse_args()
    tr = load_json(a.transcript)
    plus, minus = load_lessons(a.lessons)
    cands, total = build(tr, a.min, a.max, plus, minus)
    base = os.path.dirname(os.path.abspath(a.transcript))
    out_json = a.out_json or os.path.join(base, "candidates.json")
    out_md = a.out_md or os.path.join(base, "מועמדים.md")
    save_json({"source": a.transcript, "duration": total, "min": a.min, "max": a.max, "candidates": cands}, out_json)
    write_md(cands, total, out_md, a.top, os.path.basename(tr.get("source", a.transcript)))
    print(f"מועמדים: {len(cands)} חלונות של {a.min:.0f}-{a.max:.0f} שניות מתוך {mmss(total)} → {out_md}")
    for c in sorted(cands, key=lambda c: -c["score"])[:8]:
        print(f"  {c['idx']:>3} {mmss(c['start'])}-{mmss(c['end'])} ({c['dur']:.0f}s) ציון {c['score']}: {c['opener']}…")


if __name__ == "__main__":
    main()
