# -*- coding: utf-8 -*-
"""חיתוך קטע מסרטון ארוך (לרילסים משיעור), עם תמלול מוזז של הקטע.
שימוש: python cut.py in.mp4 transcript.json out.mp4 --start 752.4 --end 811.0 [--pad 0.3] [--no-snap]
   או: python cut.py in.mp4 transcript.json out.mp4 --start-phrase "אבא היה אומר" --end-phrase "זה כל הסיפור" [--after 600]
       (הגבולות לפי ביטויים מהתמלול דרך anchor.py; בסוף מודפס מה נאמר בכל גבול, לקרוא לפני שממשיכים)
ברירת המחדל: הגבולות מיושרים לגל השמע (snap): ההתחלה לתחילת הדיבור האמיתית (פחות 0.08), הסוף לסוף הדיבור
(ועוד 0.12), כך שלא נחתך עיצור ראשון או זנב של מילה. גבול שנופל באמצע מילה זז עד 0.25 שניות כדי לסיים אותה.
--no-snap מחזיר את ההתנהגות הישנה (pad קבוע סביב זמני whisper)."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("transcript"); ap.add_argument("out")
ap.add_argument("--start", type=float); ap.add_argument("--end", type=float)
ap.add_argument("--start-phrase", help="במקום --start: 2-3 מילים כפי שהן בתמלול; הקטע מתחיל במילה הראשונה שלהן (anchor.py)")
ap.add_argument("--end-phrase", help="במקום --end: 2-3 מילים; הקטע נגמר אחרי המילה האחרונה שלהן. מחפש אחרי ההתחלה")
ap.add_argument("--after", type=float, default=0.0, help="לחפש את ביטוי ההתחלה רק אחרי שנייה זו (ביטוי שחוזר בשיעור)"); ap.add_argument("--pad", type=float, default=0.3)
ap.add_argument("--no-snap", action="store_true")
ap.add_argument("--breath", type=float, default=0.6, help="נשימה אחרי סוף הדיבור (בלי הנשימה הסרטון נגמר חד מדי)")
ap.add_argument("--fade-in", type=float, default=0.06); ap.add_argument("--fade-out", type=float, default=0.25)
a = ap.parse_args()
t = load_json(a.transcript)
if a.start_phrase or a.end_phrase:
    from anchor import find_phrase
    if a.start_phrase:
        hits = find_phrase(t["words"], a.start_phrase, a.after)
        if not hits:
            raise SystemExit(f"ביטוי ההתחלה לא נמצא בתמלול: «{a.start_phrase}» (אחרי {a.after:.0f}s). להעתיק 2-3 מילים כפי שהן בתמלול הגולמי.")
        a.start = hits[0][0]
        if len(hits) > 1:
            print(f"ביטוי ההתחלה מופיע {len(hits)} פעמים ({', '.join(f'{h[0]:.1f}' for h in hits[:5])}); נבחר הראשון אחרי {a.after:.0f}s. לשנות עם --after")
    if a.end_phrase:
        hits = find_phrase(t["words"], a.end_phrase, a.start if a.start is not None else a.after)
        if not hits:
            raise SystemExit(f"ביטוי הסיום לא נמצא בתמלול אחרי {(a.start or a.after):.1f}s: «{a.end_phrase}»")
        a.end = hits[0][1]
if a.start is None or a.end is None:
    raise SystemExit("צריך --start/--end (שניות) או --start-phrase/--end-phrase (ביטויים מהתמלול)")
s, e = max(0, a.start - a.pad), a.end + a.pad
note = ""
if not a.no_snap:
    import audiowave as aw
    lo, hi = max(0, a.start - 2.0), a.end + 2.0
    audio, sr = aw.load_mono(a.inp, start=lo, end=hi)
    db = aw.envelope_db(audio, sr); th = aw.thresholds(db)
    ns, ne = aw.snap_edges(db, a.start - lo, a.end - lo, th)
    ns, ne = ns + lo, ne + lo
    note = f" (לפי גל השמע; לפי התמלול+pad היה {s:.2f}→{e:.2f})"
    s, e = max(0, ns), ne
e = min(e + a.breath, probe(a.inp)["duration"])  # נשימה בסוף 
af = f"afade=t=in:st=0:d={a.fade_in},afade=t=out:st={max(0, (e - s) - a.fade_out):.3f}:d={a.fade_out}"
run([FFMPEG, "-v", "error", "-y", "-ss", f"{s:.3f}", "-to", f"{e:.3f}", "-i", a.inp, "-af", af, *nvenc_args(18), "-c:a", "aac", "-b:a", "192k", a.out])
words = [dict(w, start=round(w["start"] - s, 2), end=round(w["end"] - s, 2)) for w in t["words"] if w["start"] >= s - 0.05 and w["end"] <= e + 0.05]
segs = [dict(g, start=round(max(0, g["start"] - s), 2), end=round(min(e, g["end"]) - s, 2)) for g in t["segments"] if g["end"] > s and g["start"] < e]
save_json({"source": a.out, "duration": round(e - s, 2), "model": t.get("model"), "segments": segs, "words": words, "cut": {"start": s, "end": e, "snap": not a.no_snap}}, os.path.splitext(a.out)[0] + ".transcript.json")
print(f"קטע {s:.2f}-{e:.2f}s{note} ({e-s:.0f} שניות, {len(words)} מילים) → {a.out}")
# טבלת ביקורת: מה נאמר בגבולות; לקרוא לפני שממשיכים. ▶ = נקודת החיתוך
from anchor import context as _ctx
print(f"  התחלה: {_ctx(t['words'], s, before=5, after_n=5)}\n  סוף:    {_ctx(t['words'], e - a.breath - 0.01, before=5, after_n=5)}")
