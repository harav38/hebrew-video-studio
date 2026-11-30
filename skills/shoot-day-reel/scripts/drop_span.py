# -*- coding: utf-8 -*-
"""הסרת קטע (מילים שהמשתמש אישר להוריד) מהתמלול, אחרי ההידוק: מוחק את המילים שבקטע ומזיז את כל מה שאחריו.
החיתוך עצמו בווידאו נעשה ב-ffmpeg באותם זמנים. שימוש: drop_span.py in.json out.json <מ-שנייה> <עד-שנייה> [--tail 0.8]
--tail: כמה שניות נוספו בסוף (נשימה אחרי המילה האחרונה), רק מעדכן את המשך."""
import argparse, json, sys

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("out"); ap.add_argument("a", type=float); ap.add_argument("b", type=float)
ap.add_argument("--tail", type=float, default=0.0)
x = ap.parse_args()
d = json.load(open(x.inp, encoding="utf-8"))
gap = x.b - x.a


def shift(t):
    return round(t - gap, 3) if t >= x.b else t


def inside(o):
    return x.a <= o["start"] < x.b


dropped = [w["text"] for w in d["words"] if inside(w)]
for key in ("words", "segments"):
    keep = []
    for o in d[key]:
        if inside(o) and o["end"] <= x.b + 0.05:
            continue
        o["start"], o["end"] = shift(o["start"]), shift(o["end"])
        for w in o.get("words", []):
            w["start"], w["end"] = shift(w["start"]), shift(w["end"])
        keep.append(o)
    d[key] = keep
cuts = sorted({round(c, 3) for c in [shift(c) for c in d.get("cuts", []) if not (x.a < c < x.b)] + [x.a]})
d["cuts"] = cuts
d["duration"] = round(d["duration"] - gap + x.tail, 3)
d.setdefault("dropped", []).append({"from": x.a, "to": x.b, "words": dropped})
json.dump(d, open(x.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("הוסרו:", " ".join(dropped), "| משך חדש:", d["duration"], "| תפרים:", len(cuts))
