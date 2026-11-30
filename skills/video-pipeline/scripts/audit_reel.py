# -*- coding: utf-8 -*-
"""ביקורת תוצר: תמלול חוזר של הסרטון המוכן והשוואת מילים מול התמלול ששימש לכתוביות (לפי audit_cut של editonny).
מילה שחסרה בתמלול החוזר *ליד תפר* (0.5 שניות מחיתוך של tighten/cut) = כנראה נחתכה: דגל אדום. הבדלים אחרים = "לבדיקה"
(גם התמלול החוזר טועה). זה הופך את הלקח "לפני צריבה מאזינים" לבדיקה אוטומטית; האזנה לתפרים המסומנים עדיין חובה.
שימוש: python audit_reel.py final.mp4 captions-transcript.json [--window 0.5] [--json]
  captions-transcript.json = התמלול המוזז האחרון (אחרי trim/tighten/cut, לפני captions.py), עם cuts אם היו.
קוד יציאה: 0 תקין, 1 יש מילה חסרה ליד תפר."""
import os, sys, argparse, tempfile, shutil, subprocess, json
from difflib import SequenceMatcher
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from audiowave import hebrew_norm
ap = argparse.ArgumentParser(); ap.add_argument("media"); ap.add_argument("transcript"); ap.add_argument("--window", type=float, default=0.5)
ap.add_argument("--json", action="store_true"); ap.add_argument("--keep", help="לשמור את התמלול החוזר בנתיב הזה (בלי סיומת)"); a = ap.parse_args()
ref = load_json(a.transcript); cuts = ref.get("cuts", [])
tmp = tempfile.mkdtemp(prefix="audit-"); out = a.keep or os.path.join(tmp, "recheck")
r = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "transcribe.py"), a.media, "--out", out],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode:
    shutil.rmtree(tmp, ignore_errors=True); raise SystemExit("התמלול החוזר נכשל:\n" + (r.stderr or r.stdout)[-1500:])
new = load_json(out + ".json")
A = [w for w in ref["words"] if hebrew_norm(w["text"])]; B = [w for w in new["words"] if hebrew_norm(w["text"])]
sm = SequenceMatcher(None, [hebrew_norm(w["text"]) for w in A], [hebrew_norm(w["text"]) for w in B], autojunk=False)
missing, extra, replaced = [], [], []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    if tag in ("delete", "replace"):
        for w in A[i1:i2]:
            missing.append(w)
    if tag in ("insert", "replace"):
        for w in B[j1:j2]:
            extra.append(w)
    if tag == "replace":
        replaced.append((" ".join(w["text"] for w in A[i1:i2]), " ".join(w["text"] for w in B[j1:j2]), A[i1]["start"]))


def near_cut(t):
    return any(abs(t - c) <= a.window for c in cuts)


# מילה חסרה ליד תפר: בודקים אם "החלפה" סמוכה לתפר ומקצרת את המילה (סימן לחיתוך), או מחיקה ממש
red = [w for w in missing if cuts and (near_cut(w["start"]) or near_cut(w["end"]))]
ratio = sm.ratio()
report = {"ref_words": len(A), "new_words": len(B), "similarity": round(ratio, 3), "cuts": len(cuts),
          "missing_near_cuts": [(w["text"], w["start"]) for w in red],
          "missing_other": [(w["text"], w["start"]) for w in missing if w not in red][:40],
          "replaced": [(x, y, s) for x, y, s in replaced[:40]], "extra": [(w["text"], w["start"]) for w in extra][:40]}
if not a.keep:
    shutil.rmtree(tmp, ignore_errors=True)
if a.json:
    print(json.dumps(report, ensure_ascii=False, indent=1))
else:
    print(f"ביקורת: {len(A)} מילים בכתוביות מול {len(B)} בתמלול החוזר, דמיון {ratio:.0%}, {len(cuts)} תפרים")
    if red:
        print(f"❌ מילים חסרות ליד תפר ({len(red)}): " + ", ".join(f"«{w}» ב-{s:.1f}" for w, s in report["missing_near_cuts"]) + "\n   להאזין בנקודות האלה; אם המילה באמת נחתכה: להגדיל pause-max או לבטל את התפר ולהדק שוב.")
    else:
        print("✅ אין מילה חסרה ליד תפר")
    if report["replaced"]:
        print(f"ℹ️ לבדיקה, הבדלי מילים ({len(replaced)}): " + "; ".join(f"«{x}»→«{y}» ב-{s:.1f}" for x, y, s in report["replaced"][:8]) + (" ..." if len(replaced) > 8 else ""))
    if report["missing_other"]:
        print(f"ℹ️ חסרות לא ליד תפר ({len(report['missing_other'])}): " + ", ".join(f"«{w}» {s:.1f}" for w, s in report["missing_other"][:8]))
raise SystemExit(1 if red else 0)
