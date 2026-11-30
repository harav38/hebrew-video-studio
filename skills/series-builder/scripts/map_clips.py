# -*- coding: utf-8 -*-
"""map_clips.py [--work <dir>] [--zero <sec>]
משייך את מילות התמלול של ההקלטה הרציפה (מיקרופון דש שהקליט את כל היום) לקליפים של המצלמה לפי השעון,
ומדפיס את הטקסט של כל קליפ: כך יודעים איזה טייק נמצא באיזה קובץ לפני שמורידים ועורכים.
קלט: <work>/timeline.json (timeline.py), series.json -> lapel: [{file, base, transcript}] (base = תחילת הקובץ בציר הרציף, בשניות).
--zero / series.json lapel_zero_clock = אפס ההקלטה על שעון מצלמה 1 (שניות מחצות). בלי ערך: נאמד לפי "כמה מילים נופלות בתוך קליפים".
האומדן טוב לשיוך טקסט; את האפס המדויק לכל טייק מודד sync_eps.py בקורלציית שמע.
פלט: <work>/clipmap.json + clipmap.txt"""
import json, datetime as dt, sys, os, bisect, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="שיוך תמלול ההקלטה הרציפה לקליפים לפי השעון")
ap.add_argument("--work"); ap.add_argument("--zero", type=float)
A = ap.parse_args()
WORK = sb.work_dir(A.work); S = sb.load_series(WORK)
parts = S.get("lapel") or []
if not parts:
    sys.exit("ב-series.json חסר lapel: [{file, base, transcript}]")
words = []
for p in parts:
    tr = p.get("transcript") or os.path.join("tr", os.path.splitext(os.path.basename(p["file"]))[0] + ".transcript.json")
    for w in sb.load_json(sb.wp(WORK, tr))["words"]:
        words.append((float(p.get("base", 0)) + float(w["start"]), float(p.get("base", 0)) + float(w["end"]), sb.wtext(w)))
words.sort()
print("מילים: %d · אורך ההקלטה %.1f דקות" % (len(words), words[-1][1] / 60))

tl = sb.load_json(os.path.join(WORK, "timeline.json"))
clips = [c for c in tl["clips"] if c.get("cam1")]
day0 = dt.datetime.fromisoformat(clips[0]["start"]).replace(hour=0, minute=0, second=0, microsecond=0)
for c in clips:
    c["t"] = (dt.datetime.fromisoformat(c["start"]) - day0).total_seconds()
starts = [w[0] for w in words]


def inside(off):
    return sum(bisect.bisect_left(starts, c["t"] - off + c["dur"]) - bisect.bisect_left(starts, c["t"] - off) for c in clips)


off = A.zero if A.zero is not None else S.get("lapel_zero_clock")
if off is None:
    lo = int(clips[0]["t"] - words[-1][1]) - 60; hi = int(clips[-1]["t"]) + 60
    best = max(range(lo, hi), key=inside)
    off = max((best + k / 10.0 for k in range(-20, 21)), key=inside)
    print("אפס ההקלטה על שעון מצלמה 1 (אומדן): %.1f שניות מחצות · מילים בתוך קליפים %d מתוך %d" % (off, inside(off), len(words)))
out, txt = [], []
for c in clips:
    a = bisect.bisect_left(starts, c["t"] - off); b = bisect.bisect_left(starts, c["t"] - off + c["dur"])
    ws = [w[2] for w in words[a:b]]
    c["lapel_start"] = round(c["t"] - off, 2); c["n_words"] = len(ws); c["text"] = " ".join(ws)
    head = "=== %s | %s | %.0f שניות | מצלמה 2: %s | בהקלטה הרציפה: %.0f | %d מילים" % (c["cam1"], c["start"][11:19], c["dur"], c.get("cam2"), c["lapel_start"], len(ws))
    txt += [head, c["text"], ""]
    out.append(c)
sb.save_json(dict(lapel_zero_cam1_clock=off, clips=out), os.path.join(WORK, "clipmap.json"))
open(os.path.join(WORK, "clipmap.txt"), "w", encoding="utf-8").write("\n".join(txt))
print("\n".join(txt[:60]))
print("נכתב: clipmap.json, clipmap.txt (%d קליפים)" % len(out))
