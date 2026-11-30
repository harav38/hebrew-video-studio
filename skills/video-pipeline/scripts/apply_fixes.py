# -*- coding: utf-8 -*-
"""תיקוני תמלול: קובץ fixes.txt עם שורות 'שגוי => נכון' (גם כמה מילים), מוחלים על רצף המילים בלי לפגוע בזמנים.
שימוש: python apply_fixes.py transcript.json fixes.txt [--out transcript.fixed.json]
שורות מיוחדות ב-fixes.txt: "@skip 62.0-92.5" (מחיקת טווח), "@add 62.3-67.6 טקסט" (הוספת כתובית),
"@block דנה" (שם פרטי לא עולה לכתוביות, גם עם תחילית), "@stem תורג" (כל מילה שמתחילה כך), "@drop 62.0-64.5 לוויה" (מילה בטווח)."""
import os, sys, argparse, re
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("transcript"); ap.add_argument("fixes"); ap.add_argument("--out"); a = ap.parse_args()
t = load_json(a.transcript); words = t["words"]
fixes, skips, adds = [], [], []
blocked, stems, drops = set(), [], []
PREFIXES = set("ולהבמשכ")  # תחיליות: "ולרחל" נחסם אם "רחל" חסומה
for line in open(a.fixes, encoding="utf-8"):
    line = line.strip()
    if line.startswith("@block"):
        # "@block דנה": שם פרטי שלא עולה למסך; נחסם גם עם תחילית ו/ל/ה/ב/מ/ש/כ.
        # חוסם רק את הכתוביות, לא את השמע: לציין למשתמש בכרטיס המסירה מה נשאר בשמע.
        blocked.update(x.strip('",.') for x in line[6:].split())
    elif line.startswith("@stem"):
        # "@stem תורג": כל מילה שמתחילה כך נחסמת (וריאציות איות של שם: תורג'מן / תורגמן)
        stems.extend(x.strip('",.') for x in line[5:].split())
    elif line.startswith("@drop"):
        # "@drop 62.0-64.5 לוויה": מילה מסוימת בטווח זמן נמחקת (שם שהתמלול הפך למילה אמיתית, "דנה לוי" → "דנה לוויה")
        m = re.match(r"@drop\s+([\d.]+)\s*-\s*([\d.]+)\s+(\S+)", line)
        if m:
            drops.append((float(m.group(1)), float(m.group(2)), m.group(3).strip('",.')))
    elif line.startswith("@add"):
        # "@add 62.3-67.6 טקסט בעברית": הוספת כתובית (למשל תרגום של קטע בשפה זרה) בטווח שניות; המילים נפרסות שווה בטווח 
        m = re.match(r"@add\s+([\d.]+)\s*-\s*([\d.]+)\s+(.+)$", line)
        if m:
            adds.append((float(m.group(1)), float(m.group(2)), m.group(3).strip()))
    elif line.startswith("@skip"):
        # "@skip 62.0-92.5": מחיקת כל המילים והמשפטים בטווח השניות (למשל קטע בשפה זרה שהתמלול העברי הפך לג'יבריש)
        m = re.findall(r"[\d.]+", line[5:])
        if len(m) >= 2:
            skips.append((float(m[0]), float(m[1])))
    elif "=>" in line:
        l, r = line.split("=>", 1)
        if l.strip() and r.strip():
            fixes.append((l.strip().split(), r.strip().split()))
applied = 0
for s0, e0 in skips:
    before = len(words)
    words = [w for w in words if not (w["start"] >= s0 - 0.01 and w["end"] <= e0 + 0.01)]
    t["segments"] = [sg for sg in t["segments"] if not (sg["start"] >= s0 - 0.01 and sg["end"] <= e0 + 0.01)]
    print(f"הושמטו {before - len(words)} מילים בטווח {s0}-{e0} שניות"); applied += 1
for s0, e0, txt in adds:
    toks = txt.split(); step = (e0 - s0) / max(1, len(toks))
    words.extend({"id": f"add{s0}-{k}", "text": toks[k], "start": round(s0 + k*step, 2), "end": round(s0 + (k+1)*step, 2)} for k in range(len(toks)))
    t["segments"].append({"start": s0, "end": e0, "text": txt})
    print(f"נוספה כתובית בטווח {s0}-{e0} שניות ({len(toks)} מילים)"); applied += 1
if adds:
    words.sort(key=lambda w: w["start"]); t["segments"].sort(key=lambda sg: sg["start"])
# ההתאמה מתעלמת מסימני פיסוק בקצות המילים ("עמו," == "עמו"); הפיסוק של התמלול נשמר על המילה החדשה האחרונה/הראשונה.
# בלי זה תיקון של ביטוי שמסתיים במילה "עמו" לא נתפס כשבתמלול כתוב "עמו," עם פסיק, והסרטון יוצא בלי התיקון.
# גם תווי כיווניות בלתי נראים (RLE/PDF/LRM/RLM...) נספרים כ"פיסוק" בקצה המילה: מנוע התמלול מוסיף לפעמים U+202B
# למילה הראשונה בשורה, ואז תיקון שמתחיל במילה הזאת לא נתפס. התו נשמר על המילה החדשה.
BIDI = "‎‏‪‫‬‭‮⁦⁧⁨⁩"
PUNCT = ',.;:!?()[]' + '"' + "'" + '«»־-' + BIDI
def _core(tok):
    return tok.strip(PUNCT)
def _lead(tok):
    return tok[:len(tok) - len(tok.lstrip(PUNCT))]
def _trail(tok):
    return tok[len(tok.rstrip(PUNCT)):]
unmatched = []
for wrong, right in fixes:
    wrong_core = [_core(x) for x in wrong]
    i = 0; hits = 0
    while i <= len(words) - len(wrong):
        if [_core(w["text"]) for w in words[i:i+len(wrong)]] == wrong_core:
            span = words[i:i+len(wrong)]; s, e = span[0]["start"], span[-1]["end"]
            n = len(right); step = (e - s) / n
            right2 = list(right)
            if _core(right2[0]) == right2[0]:
                right2[0] = _lead(span[0]["text"]) + right2[0]
            if _core(right2[-1]) == right2[-1]:
                right2[-1] = right2[-1] + _trail(span[-1]["text"])
            new = [{"id": span[0]["id"] + (f"-{k}" if k else ""), "text": right2[k], "start": round(s + k*step, 2), "end": round(s + (k+1)*step, 2)} for k in range(n)]
            words[i:i+len(wrong)] = new; applied += 1; hits += 1; i += n
        else:
            i += 1
    if not hits:
        unmatched.append(" ".join(wrong) + " => " + " ".join(right))
if blocked or stems or drops:
    def _is_blocked(w):
        c = _core(w["text"]).lstrip("‫").rstrip("‬")
        if c in blocked or (c[:1] in PREFIXES and c[1:] in blocked):
            return True
        if any(c.startswith(s) for s in stems) or any(c[1:].startswith(s) for s in stems if c[:1] in PREFIXES):
            return True
        return any(t0 - 0.01 <= w["start"] <= t1 + 0.01 and c == tok for t0, t1, tok in drops)
    kept, removed = [], []
    prev_blocked = False
    for w in words:
        if _is_blocked(w) or (prev_blocked and w["text"].strip().startswith(("'", "׳"))):  # גם זנב הגרש אחרי שם חסום
            removed.append(w); prev_blocked = True
        else:
            kept.append(w); prev_blocked = False
    words = kept
    if removed:
        applied += 1
        print(f"נחסמו {len(removed)} מילים (שמות פרטיים) מהכתוביות: " + ", ".join(f"{w['text']} {w['start']:.1f}" for w in removed[:12]) + (" ..." if len(removed) > 12 else "")
              + "\n  שים לב: השמות נשארים בשמע; לציין בכרטיס המסירה.")
    else:
        print("@block/@stem/@drop: לא נמצאה אף מילה לחסימה")
t["words"] = words
for u in unmatched:
    print(f"לא נמצא בתמלול: {u}")
# עדכון טקסט המשפטים מהמילים המתוקנות
for seg in t["segments"]:
    seg["text"] = " ".join(w["text"] for w in words if w["start"] >= seg["start"] - 0.01 and w["end"] <= seg["end"] + 0.01) or seg["text"]
out = a.out or a.transcript.replace(".json", ".fixed.json")
save_json(t, out); print(f"הוחלו {applied} תיקונים → {out}")
if (fixes or skips or adds or blocked or stems or drops) and applied == 0:
    # אף תיקון לא נתפס: קוד יציאה 2 כדי שהאפיק לא ישלח "גרסה מתוקנת" זהה לקודמת 
    sys.exit(2)
