# -*- coding: utf-8 -*-
"""חיתוך התחלה וסוף לפי התמלול: מהמילה הראשונה (פחות pad) עד אחרי המילה האחרונה (ועוד pad).
שימוש: python trim_ends.py in.mp4 transcript.json out.mp4 [--pad 0.25] [--start s --end s] [--snap]
--snap : הגבולות נמדדים על גל השמע במקום על זמני whisper (שנודדים 0.1-0.3 שניות): ההתחלה = תחילת הדיבור
       האמיתית פחות 0.08, הסוף = סוף הדיבור (כולל זנב המילה) ועוד 0.12. כבוי כברירת מחדל: halacha_auto.py לא מושפע."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("transcript"); ap.add_argument("out")
ap.add_argument("--pad", type=float, default=0.25); ap.add_argument("--start", type=float); ap.add_argument("--end", type=float)
ap.add_argument("--snap", action="store_true", help="גבולות לפי גל השמע"); a = ap.parse_args()
t = load_json(a.transcript); words = [w for w in t["words"] if w["text"]]
info = probe(a.inp)
s = a.start if a.start is not None else max(0.0, words[0]["start"] - a.pad)
e = a.end if a.end is not None else min(info["duration"], words[-1]["end"] + a.pad)
snap_note = ""
if a.snap:
    import audiowave as aw
    _, _, db, th, _ = aw.analyze(a.inp)
    s0, e0 = s, e
    ws = a.start if a.start is not None else words[0]["start"]
    we = a.end if a.end is not None else words[-1]["end"]
    ns, ne = aw.snap_edges(db, ws, we, th)
    if a.start is None:
        s = ns
    if a.end is None:
        e = min(info["duration"], ne)
    snap_note = f" (לפי גל השמע; לפי התמלול היה {s0:.2f}→{e0:.2f})"
run([FFMPEG, "-v", "error", "-y", "-ss", f"{s:.3f}", "-to", f"{e:.3f}", "-i", a.inp, *nvenc_args(19), "-c:a", "aac", "-b:a", "192k", a.out])
# תמלול מוזז לקובץ החדש
for w in t["words"]:
    w["start"] = round(max(0, w["start"] - s), 2); w["end"] = round(max(0, w["end"] - s), 2)
for g in t["segments"]:
    g["start"] = round(max(0, g["start"] - s), 2); g["end"] = round(max(0, g["end"] - s), 2)
t["duration"] = round(e - s, 2); t["trim"] = {"start": round(s, 3), "end": round(e, 3), "original_duration": info["duration"], "snap": a.snap}
save_json(t, os.path.splitext(a.out)[0] + ".transcript.json")
print(f"חיתוך: {s:.2f}s → {e:.2f}s{snap_note} (היה {info['duration']:.1f}s, עכשיו {e-s:.1f}s) → {a.out}")
