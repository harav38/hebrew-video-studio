# -*- coding: utf-8 -*-
"""יישור תחילת כל מילה לגל השמע (לפי align_words של editonny): whisper מקדים מילה עד 0.3 שניות, במיוחד אחרי
הפסקה או חיתוך, וההדגשה בקריוקי נדלקת לפני שהמילה נשמעת. כאן כל מילה מקבלת את תחילת הצליל שנמדדה: אחרי שקט = הצליל
הראשון שנמשך 40ms; בדיבור רציף = העמק העמוק ביותר ב--0.08..+0.20 אם אחריו עלייה של 10 dB. לא חוצים את המילה הקודמת.
שימוש: python align_words.py media.mp4 transcript.json [--out transcript.aligned.json] [--min-shift 0.05]
פלט: תמלול זהה עם start מיושר (ו-end של המילה הקודמת מתוקן אם היא חפפה), ורשימת המילים שזזו ≥ min-shift."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
import audiowave as aw
ap = argparse.ArgumentParser(); ap.add_argument("media"); ap.add_argument("transcript"); ap.add_argument("--out")
ap.add_argument("--min-shift", type=float, default=0.05); a = ap.parse_args()
t = load_json(a.transcript); words = [w for w in t["words"] if w["text"]]
_, _, db, th, _ = aw.analyze(a.media)
moved, prev_end = [], None
for k, w in enumerate(words):
    nxt = words[k + 1]["start"] if k + 1 < len(words) else None
    on = aw.speech_onset(db, w["start"], th, prev_end=prev_end)
    if nxt is not None and on > nxt - 0.04:  # לא לחדור למילה הבאה
        on = w["start"]
    if on < w["end"] - 0.03 and abs(on - w["start"]) >= 0.005:
        if abs(on - w["start"]) >= a.min_shift:
            moved.append((w["text"], w["start"], on))
        w["start"] = round(on, 3)
    if prev_end is not None and k > 0 and words[k - 1]["end"] > w["start"]:
        words[k - 1]["end"] = round(w["start"], 3)
    prev_end = w["end"]
t["aligned"] = {"moved": len(moved), "min_shift": a.min_shift}
out = a.out or os.path.splitext(a.transcript)[0] + ".aligned.json"
save_json(t, out)
print(f"יישור מילים: {len(moved)} מתוך {len(words)} זזו ≥{a.min_shift*1000:.0f}ms" + (" (למשל " + ", ".join(f"{w} {s:.2f}→{o:.2f}" for w, s, o in moved[:6]) + ")" if moved else "") + f" → {out}")
