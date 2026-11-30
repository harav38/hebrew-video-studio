# -*- coding: utf-8 -*-
"""עיגון ביטוי לשנייה מדויקת בתמלול (רעיון העיגון מ-claude-skills של hiyabh; הקוד נכתב כאן).
למה: קלוד והמשתמש בוחרים קטע לפי הטקסט ("מהמשפט 'אבא היה אומר' עד 'זה כל הסיפור'"), והזמנים בשניות מועתקים ידנית
עם טעויות. כאן הביטוי נמצא בתמלול ומוחזרים הזמן והמשפט שנאמר שם.
הכללים (מ-timing-and-anchors.md): ביטוי של 2-3 מילים (מילה קצרה נתפסת בתוך מילה ארוכה), להעתיק מהתמלול הגולמי ולא
מהטקסט הערוך, וחיפוש *אחרי* העוגן הקודם (ביטוי שחוזר בשיעור נמצא במופע הנכון).
שימוש:  python anchor.py transcript.json "ביטוי אחד" "ביטוי שני" [--after 300]
        (מודפסים כל המופעים, עד 6, עם המשפט סביבם)
ייבוא:  from anchor import find_phrase, context  -> find_phrase(words, "ביטוי", after=0) = [(start, end, index), ...]"""
import os, sys, re, argparse
sys.path.insert(0, os.path.dirname(__file__))
NIQQUD = re.compile(r"[֑-ׇ]")
PUNCT = re.compile(r"[^\wא-ת ]")


BIDI = re.compile(r"[‎‏‪-‮⁦-⁩]")  # RLE/PDF שנכנסים לפעמים לטקסט התמלול המתוקן


def norm(s):
    return PUNCT.sub("", NIQQUD.sub("", BIDI.sub("", s or ""))).replace("״", "").replace("׳", "").strip()


def merged(words):
    """whisper מפצל מילים עם גרש ("חז" + "'ל"): מדביקים את הזנב חזרה למילה (לחיפוש בלבד)."""
    out = []
    for w in words:
        t = (w.get("text") or "").strip()
        if out and t.startswith(("'", "׳", "׳")):
            out[-1] = dict(out[-1], text=out[-1]["text"] + t, end=w["end"])
        else:
            out.append(dict(w))
    return out


def find_phrase(words, phrase, after=0.0):
    """כל המופעים של הביטוי: רשימת (start, end, index-במערך-המילים-המקורי). התאמה = כל מילת ביטוי היא תת-מחרוזת של
    המילה המתאימה (בלי ניקוד/פיסוק), מילים רצופות, רק אחרי after."""
    ws = [w for w in words if norm(w.get("text"))]
    m = merged(ws)
    toks = [norm(w["text"]) for w in m]
    target = [t for t in norm(phrase).split() if t]
    n = len(target)
    hits = []
    if not n:
        return hits
    for i in range(len(toks) - n + 1):
        if m[i]["start"] < after:
            continue
        if all(target[k] in toks[i + k] for k in range(n)):
            hits.append((m[i]["start"], m[i + n - 1]["end"], i))
    return hits


def context(words, t, before=4, after_n=4):
    """המילים סביב הזמן t: כדי להדפיס 'מה נאמר שם' ולקרוא לפני שחותכים."""
    ws = [w for w in words if norm(w.get("text"))]
    k = next((i for i, w in enumerate(ws) if w["end"] > t), len(ws) - 1)
    return " ".join(w["text"] for w in ws[max(0, k - before):k]) + " ▶" + " ".join(w["text"] for w in ws[k:k + after_n])


if __name__ == "__main__":
    from common import load_json
    ap = argparse.ArgumentParser(); ap.add_argument("transcript"); ap.add_argument("phrases", nargs="+"); ap.add_argument("--after", type=float, default=0.0)
    a = ap.parse_args()
    words = load_json(a.transcript)["words"]
    prev = a.after
    for ph in a.phrases:
        hits = find_phrase(words, ph, prev)
        if not hits:
            print(f"«{ph}»: לא נמצא (אחרי {prev:.1f}s). לנסות 2-3 מילים כפי שהן בתמלול הגולמי.")
            continue
        print(f"«{ph}»: " + ", ".join(f"{s:.2f}" for s, e, i in hits[:6]) + (" ..." if len(hits) > 6 else ""))
        for s, e, i in hits[:3]:
            print(f"   {s:7.2f}  {context(words, s)}")
        prev = hits[0][0]  # הביטוי הבא מחפש אחרי הראשון (מונוטוני)
