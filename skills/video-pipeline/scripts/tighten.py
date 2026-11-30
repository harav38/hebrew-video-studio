# -*- coding: utf-8 -*-
"""הידוק הפסקות לפי גל השמע (שיטת tighten_cut של editonny): הפסקה נמדדת באורך pause-min ומעלה מתקצרת
לשארית של pause-max. החיתוך נעשה *בתוך* ההפסקה (אף פעם לא בתוך מילה), עם ריפוד אחרי המילה ולפני הבאה, הליכה
אחורה דרך עיצור חלש, בחירת הפריימים השקטים ביותר חזותית בתוך ההפסקה, ו-fade של 8ms בכל תפר נגד קליקים.
התמלול מוזז בהתאם ונשמר עם רשימת התפרים (cuts) לבדיקות ההמשך (audit_reel.py, verify_output.py).

שימוש: python tighten.py in.mp4 transcript.json out.mp4 [--pause-min 0.6] [--pause-max 0.3] [--plan] [--no-visual]
  --pause-min  הפסקה קצרה מזה לא נוגעים בה (ברירת מחדל 0.6: קצב דיבור של שיעור; לרילס מהיר 0.45)
  --pause-max  כמה שקט נשאר אחרי ההידוק (0.3; editonny משאיר 0.15, זה מהיר מדי לדיבור רגוע)
  --plan       רק מדפיס את טבלת ההפסקות המוצעות, בלי רינדור (להציג למשתמש / לבדוק לפני)
  --no-visual  בלי בחירת פריים שקט חזותית (מהיר יותר; החיתוך באמצע ההפסקה)
  --max-gap/--keep  השמות הישנים עדיין מתקבלים: max-gap = pause-min, keep = pause-max."""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
import numpy as np
import audiowave as aw

ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("transcript"); ap.add_argument("out")
ap.add_argument("--pause-min", type=float, default=None); ap.add_argument("--pause-max", type=float, default=None)
ap.add_argument("--max-gap", type=float, default=None, help="שם ישן של --pause-min"); ap.add_argument("--keep", type=float, default=None, help="שם ישן של --pause-max")
ap.add_argument("--pad", type=float, default=0.2, help="ריפוד בתחילת הסרטון ובסופו")
ap.add_argument("--plan", action="store_true"); ap.add_argument("--no-visual", action="store_true")
ap.add_argument("--start", type=float, default=0.08, help="שקט שנשאר לפני המילה הראשונה")
a = ap.parse_args()
pause_min = a.pause_min if a.pause_min is not None else (a.max_gap if a.max_gap is not None else 0.6)
pause_max = a.pause_max if a.pause_max is not None else (a.keep if a.keep is not None else 0.3)
if pause_min < pause_max + 0.05:
    pause_min = pause_max + 0.1
PRE0, POS0, WALK_PAD, FADE = 0.06, 0.07, 0.04, 0.008  # ריפוד אחרי מילה, לפני הסף הבא, לפני עיצור חלש, fade בתפר

t = load_json(a.transcript); words = [w for w in t["words"] if w["text"]]; info = probe(a.inp)
dur = info["duration"]; fps = info["fps"]
audio, sr, db, th, ps = aw.analyze(a.inp, min_pause=pause_min)
if th["snr"] < 40:
    print(f"שים לב: הפרש דיבור/רקע רק {th['snr']:.0f} dB. אם יש מוזיקה ברקע, להדק לפני המוזיקה או להריץ על שמע הקול בלבד.")

# --- בחירת מה להסיר מכל הפסקה
hop = aw.HOP
removals = []  # dict: c0, c1 = החלון שמותר לחתוך בתוכו; rem = כמה להסיר; edge = קצה הסרטון (מסירים הכל, בלי בחירה חזותית)
for (p0, p1) in ps:
    if p0 <= 0.001:  # שקט בתחילת הסרטון: משאירים a.start לפני המילה הראשונה
        c0, c1 = 0.0, max(0.0, p1 - a.start)
        if c1 - c0 >= 0.1:
            removals.append({"c0": c0, "c1": c1, "rem": c1 - c0, "edge": True})
        continue
    if p1 >= dur - 0.02:  # שקט בסוף: משאירים pad
        c0, c1 = p0 + a.pad, dur
        if c1 - c0 >= 0.1:
            removals.append({"c0": c0, "c1": c1, "rem": c1 - c0, "edge": True})
        continue
    # ריפוד: PRE0 אחרי סוף המילה, ולפני המילה הבאה הליכה אחורה דרך עיצור חלש (עד 120ms) ואז POS0 / WALK_PAD
    i1 = int(p1 / hop)
    i_weak = aw._walk_back(db, i1, th["weak"], th["thr"], hop, aw.WEAK_REACH)
    next_speech = i_weak * hop
    c0 = p0 + PRE0
    c1 = next_speech - (WALK_PAD if i_weak < i1 else POS0)
    if c1 - c0 < pause_max + 0.05:
        continue
    # ההפסקה נשארת באורך pause_max: מסירים (c1-c0-pause_max) מתוך [c0,c1]. איפה בדיוק? במקום השקט ביותר חזותית
    rem = (c1 - c0) - pause_max
    removals.append({"c0": c0, "c1": c1, "rem": rem, "edge": False})

# --- בחירת מיקום החיתוך בתוך ההפסקה לפי הפרש-פריימים (התמונה הכי שקטה), אחרת באמצע
cuts = []  # (s, e) להסרה, בזמן המקור
if removals and not a.no_visual:
    import cv2
    cap = cv2.VideoCapture(a.inp)
    def frame_diffs(t0, t1):
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t0 * 1000)); diffs, times, prev = [], [], None
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            tt = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if tt > t1:
                break
            g = cv2.cvtColor(cv2.resize(fr, (96, max(1, int(96 * fr.shape[0] / fr.shape[1])))), cv2.COLOR_BGR2GRAY).astype(np.float32)
            if prev is not None:
                diffs.append(float(np.abs(g - prev).mean())); times.append(tt)
            prev = g
        return times, diffs
for r in removals:
    c0, c1, rem = r["c0"], r["c1"], r["rem"]
    if r["edge"]:
        cuts.append((round(c0, 3), round(c1, 3))); continue
    s = c0 + ((c1 - c0) - rem) / 2  # ברירת מחדל: באמצע
    if not a.no_visual:
        times, diffs = frame_diffs(c0, c1)
        n_rem = max(1, int(round(rem * fps)))
        if len(diffs) > n_rem:
            sums = np.convolve(diffs, np.ones(n_rem), mode="valid")
            k = int(np.argmin(sums)); s = max(c0, min(times[k], c1 - rem))
    cuts.append((round(s, 3), round(s + rem, 3)))
if not a.no_visual and removals:
    cap.release()

# בדיקת בטיחות: כל מה שמוסר חייב להיות מתחת לסף (לא נוגעים בדיבור)
safe = []
for s, e in cuts:
    seg = db[int(s / hop):max(int(s / hop) + 1, int(e / hop))]
    if len(seg) and seg.max() >= th["thr"]:
        print(f"  דילוג על {s:.2f}-{e:.2f}: היה נוגע בדיבור ({seg.max():.0f} dB)")
        continue
    safe.append((s, e))
cuts = safe
removed = sum(e - s for s, e in cuts)
print(f"הפסקות ≥{pause_min}s: {len(ps)} · מוצע להסיר {len(cuts)} קטעים, {removed:.1f}s מתוך {dur:.1f}s (סף {th['thr']} dB, רצפה {th['floor']}, דיבור {th['loud']})")
if a.plan or not cuts:
    for s, e in cuts:
        print(f"  {s:7.2f} → {e:7.2f}  (-{e-s:.2f}s)")
    if a.plan:
        raise SystemExit
    if not cuts:
        print("אין מה להדק; הקובץ לא נוצר.")
        raise SystemExit

# --- קטעים שנשארים. כל גבול מיושר לרשת הפריימים: אחרת trim של הווידאו מעגל לפריים ו-concat מרפד את השמע בשקט
# עד אורך הווידאו, וההיסט מצטבר (22 תפרים ב-24fps = עד 0.9 שניות) והכתוביות זזות (נמצא בבדיקה עם verify_output).
def snap_f(x):
    # לאמצע שבין שני פריימים (k+0.5)/fps, לא על זמן פריים: גבול שנופל בדיוק על pts של פריים נכנס פעם לקטע הזה ופעם לבא
    # (שגיאת עיגול), והשמע קיבל ריפוד של פריים (נמדד: 0.21 שניות סטייה אחרי 17 תפרים). באמצע אין תיקו.
    return round((round(x * fps - 0.5) + 0.5) / fps, 5)
cuts = [(snap_f(s), snap_f(e)) for s, e in cuts if snap_f(e) - snap_f(s) >= 1 / fps]
removed = sum(e - s for s, e in cuts)
keep, cur = [], 0.0
for s, e in cuts:
    if s > cur + 0.001:
        keep.append((cur, s))
    cur = e
if cur < dur - 0.001:
    keep.append((cur, dur))


def remap(x):
    acc = 0.0
    for s, e in keep:
        if x < s:
            return acc
        if x <= e:
            return acc + (x - s)
        acc += e - s
    return acc


# --- רינדור: trim לכל קטע + fade 8ms בשני הקצוות של כל קטע, concat
parts, fc = [], []
for i, (s, e) in enumerate(keep):
    L = e - s
    fades = f",afade=t=in:st=0:d={FADE},afade=t=out:st={max(0, L - FADE):.4f}:d={FADE}"
    fc.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}];[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS{fades}[a{i}]")
    parts.append(f"[v{i}][a{i}]")
fc.append("".join(parts) + f"concat=n={len(keep)}:v=1:a=1[v][a]")
run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", *nvenc_args(19), "-c:a", "aac", "-b:a", "192k", a.out])

for w in t["words"]:
    w["start"], w["end"] = round(remap(w["start"]), 2), round(remap(w["end"]), 2)
for g in t["segments"]:
    g["start"], g["end"] = round(remap(g["start"]), 2), round(remap(g["end"]), 2)
new_dur = sum(e - s for s, e in keep)
out_cuts = [round(remap(s), 3) for s, e in cuts]  # זמני התפרים בקובץ החדש
t["duration"] = round(new_dur, 2)
t["tighten"] = {"segments": len(keep), "removed": round(removed, 2), "pause_min": pause_min, "pause_max": pause_max, "thr_db": th["thr"]}
t["cuts"] = sorted(set(t.get("cuts", []) + out_cuts))
save_json(t, os.path.splitext(a.out)[0] + ".transcript.json")

# --- בדיקה אחרי: משך, והפסקות שנותרו ארוכות מהמצופה
o = probe(a.out)
_, _, db2, th2, ps2 = aw.analyze(a.out, min_pause=pause_min)
left = [(s, e) for s, e in ps2 if 0.05 < s < o["duration"] - 0.05]
msg = f"הידוק: {len(keep)} קטעים, הוסרו {removed:.1f}s מתוך {dur:.1f}s → {o['duration']:.1f}s → {a.out}"
if abs(o["duration"] - new_dur) > 0.3:
    msg += f"\n  שים לב: משך הפלט {o['duration']:.2f} שונה מהמתוכנן {new_dur:.2f}"
if left:
    msg += f"\n  נשארו {len(left)} הפסקות מעל {pause_min:.2f}s (" + ", ".join(f"{s:.1f}" for s, e in left[:5]) + "): ההסרה שלהן הייתה נוגעת בדיבור, או שהן נשמעות אחרת אחרי הקידוד"
print(msg)
