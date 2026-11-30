# -*- coding: utf-8 -*-
"""זיהוי סצנות (חילופי שוט) עם PySceneDetect. לאירועים: לחתוך קליפים לשוטים ולבחור יציבים לקולאז'; לשיעורים: חילופי מצלמה.
שימוש: python scenes.py in.mp4 [--threshold 27] [--min 1.0] [--out base] [--split]
פלט: base.scenes.json (רשימת סצנות עם start/end/duration) + base.scenes.md לקריאה. עם --split: base-scene-NN.mp4 לכל סצנה (nvenc).
scenedetect 0.7.2 בפייתון המערכת, משתמש ב-OpenCV 5 הקיים."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from scenedetect import open_video, SceneManager, ContentDetector
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("--threshold", type=float, default=27.0)
ap.add_argument("--min", type=float, default=1.0, help="אורך סצנה מינימלי בשניות"); ap.add_argument("--out")
ap.add_argument("--split", action="store_true"); a = ap.parse_args()
base = a.out or os.path.splitext(a.inp)[0]
info = probe(a.inp)
video = open_video(a.inp)
sm = SceneManager(); sm.add_detector(ContentDetector(threshold=a.threshold, min_scene_len=int(a.min * info["fps"])))
sm.detect_scenes(video, show_progress=False)
scenes = [{"n": i + 1, "start": round(s.get_seconds(), 3), "end": round(e.get_seconds(), 3), "duration": round(e.get_seconds() - s.get_seconds(), 3)}
          for i, (s, e) in enumerate(sm.get_scene_list())]
if not scenes:
    scenes = [{"n": 1, "start": 0.0, "end": round(info["duration"], 3), "duration": round(info["duration"], 3)}]
save_json({"source": a.inp, "threshold": a.threshold, "scenes": scenes}, base + ".scenes.json")
with open(base + ".scenes.md", "w", encoding="utf-8") as f:
    f.write(f"# סצנות: {os.path.basename(a.inp)} ({len(scenes)} סצנות, סף {a.threshold})\n\n| # | התחלה | סוף | אורך |\n|---|---|---|---|\n")
    for s in scenes:
        f.write(f"| {s['n']} | {s['start']:.1f} | {s['end']:.1f} | {s['duration']:.1f} |\n")
if a.split:
    for s in scenes:
        out = f"{base}-scene-{s['n']:02d}.mp4"
        run([FFMPEG, "-v", "error", "-y", "-ss", f"{s['start']:.3f}", "-to", f"{s['end']:.3f}", "-i", a.inp,
             *nvenc_args(20), "-c:a", "aac", "-b:a", "192k", out])
print(f"סצנות: {len(scenes)} ב-{info['duration']:.1f} שניות → {base}.scenes.json / .md" + (" + קבצים" if a.split else ""))
