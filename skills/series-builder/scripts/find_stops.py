# -*- coding: utf-8 -*-
"""find_stops.py [key ...] [--work <dir>] [--def stops/stops_def.json]
מאתר כל נקודת עצירה של גרסת "עצירות": סוף הביטוי מהטבלה בתמלול של הפרק (ציר הזמן הסופי), המילה הבאה,
והנקודה השקטה ביותר (חלון 40ms) ביניהן בשמע של המיקס. כותב <work>/stops/stops.json ודוח לקריאה (stops-report.txt).
קובץ ההגדרה (ראו examples/stops.example.json): {"<key>": [{"at": 60, "after": "סוף הביטוי", "kind": "...", "teaser": "..."}, {"at": "end", ...}]}
  at = הזמן המשוער בסרטון בשניות (בוחר בין כמה הופעות של הביטוי), או "end" = אחרי המילה האחרונה.
התמלול המלא נלקח מ-tight.aligned.json (data.json לא מכיל את המילים שמוצגות כמשפט מפתח); ההיסט ביניהם = הפתיח."""
import json, re, sys, os, subprocess, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="איתור נקודות העצירה בשקט שבין המילים")
ap.add_argument("keys", nargs="*"); ap.add_argument("--work"); ap.add_argument("--def", dest="defs", default="stops/stops_def.json")
A = ap.parse_args()
WORK = sb.work_dir(A.work)
STOPS = sb.load_json(sb.wp(WORK, A.defs))
FIN = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"}


def norm(s):
    return re.sub(r"[^א-ת]", "", "".join(FIN.get(c, c) for c in s))


def silence(mix, a, b, sr=16000):
    raw = subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.3f" % a, "-t", "%.3f" % max(b - a, .05), "-i", mix, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32); w = int(sr * .04)
    if len(x) < w * 2:
        return (a + b) / 2, None
    e = np.array([np.sqrt(np.mean(x[i:i + w] ** 2)) for i in range(0, len(x) - w, w // 4)])
    i = int(np.argmin(e))
    return a + (i * (w // 4) + w / 2) / sr, 20 * np.log10(e[i] + 1e-9)


mm = lambda s: "%d:%05.2f" % (s // 60, s % 60) if isinstance(s, (int, float)) else str(s)
out, rep = {}, []
for key, stops in STOPS.items():
    if A.keys and key not in A.keys:
        continue
    d = sb.ep_dir(WORK, key); D = sb.load_json(os.path.join(d, "data.json"))
    tp = os.path.join(d, "tight.aligned.json")
    T = sb.load_json(tp if os.path.exists(tp) else os.path.join(d, "tight.json"))["words"]
    off = D["op"]
    Wd = [(w["text"], round(w["start"] + off, 3), round(w["end"] + off, 3)) for w in T]
    dur = D["dur"]; res = []
    for st in stops:
        if st["at"] == "end":
            res.append(dict(st, cut="end", speech_end=Wd[-1][2], table=dur, ctx=" ".join(t for t, _, _ in Wd[-8:]))); continue
        ph = norm(st["after"]); n = len(st["after"].split()); best = None
        for i in range(len(Wd)):
            seq = norm("".join(t for t, _, _ in Wd[max(0, i - n + 1):i + 1]))
            if seq and ph.endswith(seq) and len(seq) >= len(ph) * .8:
                dist = abs(Wd[i][1] - st["at"])
                if best is None or dist < best[0]:
                    best = (dist, i)
        if best is None:
            res.append(dict(st, cut=None, err="הביטוי לא נמצא")); continue
        i = best[1]; we = Wd[i][2]; nx = Wd[i + 1][1] if i + 1 < len(Wd) else dur
        c, db = silence(os.path.join(d, "mix.wav"), we - .05, nx + .02)
        res.append(dict(st, cut=round(c, 3), word_end=we, next=nx, gap=round(nx - we, 3), db=None if db is None else round(float(db), 1), table=st["at"],
                        ctx=" ".join(t for t, _, _ in Wd[max(0, i - 7):i + 1]) + "  ▶  " + " ".join(t for t, _, _ in Wd[i + 1:i + 6])))
    out[key] = dict(dur=dur, stops=res)
    for r in res:
        rep.append("%s | %s | טבלה %s | חיתוך %s | פער %s | %s dB\n   %s" % (key, r.get("kind"), mm(r.get("table")), mm(r.get("cut")), r.get("gap"), r.get("db"), r.get("ctx", r.get("err"))))
os.makedirs(os.path.join(WORK, "stops"), exist_ok=True)
prev = sb.load_json(os.path.join(WORK, "stops", "stops.json")) if os.path.exists(os.path.join(WORK, "stops", "stops.json")) else {}
prev.update(out)
sb.save_json(prev, os.path.join(WORK, "stops", "stops.json"))
open(os.path.join(WORK, "stops", "stops-report.txt"), "w", encoding="utf-8").write("\n".join(rep))
print("\n".join(rep))
