# -*- coding: utf-8 -*-
"""חיתוך 16:9 → 9:16 שעוקב אחרי הפנים (OpenCV YuNet). דוגם פריים 4 פעמים בשנייה, מסנן זיהויים שגויים, מחליק בחציון,
ולא מזיז את החלון על תנועות קטנות (אזור מת), כדי שהמעקב לא ירגיש כמו רעידה. מייצר ביטוי crop ל-ffmpeg.
שימוש: python face_crop.py in.mp4 out.mp4 [--w 1080 --h 1920] [--static] [--expr-only] [--step 0.25]
(לפי face_layout/track_faces של editonny) סף זיהוי 0.7 (היה 0.6); פנים נמוכות מ-6% מגובה הפריים = רקע/קהל, נזרקות;
תיבות קטנות מ-40% מהגדולה בפריים נזרקות; חציון של 5 דגימות (היה ממוצע 7); אזור מת 3% מהרוחב; אחרי אובדן של 0.3 שניות
זיהוי חדש מתקבל רק אם 2 מ-3 הדגימות הבאות מאשרות; מעבר בין יעדים ב-0.5 שניות עם ריכוך סינוסי."""
import os, sys, argparse, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from common import *
import cv2, numpy as np
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out", nargs="?")
ap.add_argument("--w", type=int, default=1080); ap.add_argument("--h", type=int, default=1920)
ap.add_argument("--static", action="store_true"); ap.add_argument("--expr-only", action="store_true"); ap.add_argument("--step", type=float, default=0.25)
ap.add_argument("--score", type=float, default=0.7); ap.add_argument("--deadband", type=float, default=0.03, help="חלק מהרוחב שמתחתיו החלון לא זז")
ap.add_argument("--zoom-cues", metavar="TRANSCRIPT", help="(ניסיוני) זום נקודתי על מילות מפתח מהתמלול: punch (1.3, שנייה) על הכי/חשוב/באמת/אף פעם/!, jump (1.5, 0.9 שניות) על אבל/רגע/?; לא לפני 1.5 שניות, לא יותר מאחד ב-12 שניות")
ap.add_argument("--zoom-max", type=int, default=6, help="כמה זומים לכל היותר")
a = ap.parse_args()
MODEL = os.path.join(os.path.dirname(__file__), "face_detection_yunet_2023mar.onnx")
if not os.path.exists(MODEL):
    urllib.request.urlretrieve("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx", MODEL)
cap = cv2.VideoCapture(a.inp); W = int(cap.get(3)); H = int(cap.get(4)); fps = cap.get(5) or 30
det = cv2.FaceDetectorYN.create(MODEL, "", (W, H), a.score, 0.3, 500)
crop_w = min(int(H * a.w / a.h), W); crop_h = H
if crop_w >= W:  # המקור כבר אנכי/צר: חותכים גובה במקום רוחב
    crop_w = W; crop_h = min(H, int(W * a.h / a.w))
MIN_FACE_H = 0.06 * H
samples = []  # (t, cx, cy) או (t, None, None) כשאין פנים
step = max(1, int(round(fps * a.step))); i = 0; total = 0; rejected = 0
while True:
    if not cap.grab():
        break
    if i % step == 0:
        ok, frame = cap.retrieve()
        if ok:
            _, faces = det.detect(frame)
            total += 1
            pick = None
            if faces is not None and len(faces):
                faces = [f for f in faces if f[3] >= MIN_FACE_H]
                if faces:
                    big = max(f[2] * f[3] for f in faces)
                    faces = [f for f in faces if f[2] * f[3] >= 0.4 * big]  # הגדולות בלבד (לא קהל)
                    f = max(faces, key=lambda r: r[2] * r[3]); pick = (f[0] + f[2] / 2, f[1] + f[3] / 2)
                else:
                    rejected += 1
            samples.append((i / fps, *(pick or (None, None))))
    i += 1
cap.release()
have = [s for s in samples if s[1] is not None]
if not have:
    print("לא זוהו פנים (או רק פנים קטנות ברקע), חיתוך במרכז")
    xe, ye = f"{int(max(0, W / 2 - crop_w / 2))}", f"{int(max(0, H / 2 - crop_h / 2))}"; mode = "מרכז"
else:
    # אישור אחרי אובדן: אחרי פער של 0.3 שניות בלי פנים, זיהוי חדש מתקבל רק אם 2 מתוך 3 הדגימות הבאות גם מזהות
    valid = []
    for k, s in enumerate(samples):
        if s[1] is None:
            valid.append(False); continue
        prev_ok = k > 0 and samples[k - 1][1] is not None
        if not prev_ok and k > 0:
            lost = next((s[0] - samples[j][0] for j in range(k - 1, -1, -1) if samples[j][1] is not None), 9e9)
            if lost >= 0.3:
                nxt = [samples[j][1] is not None for j in range(k + 1, min(len(samples), k + 4))]
                if sum(nxt) < 2:
                    valid.append(False); continue
        valid.append(True)
    pts = [(s[0], s[1], s[2]) for s, v in zip(samples, valid) if v] or have
    ts_ = np.array([p[0] for p in pts]); cx = np.array([p[1] for p in pts]); cy = np.array([p[2] for p in pts])

    def med5(v):
        if len(v) < 5:
            return v
        pad = np.pad(v, (2, 2), mode="edge"); return np.array([np.median(pad[j:j + 5]) for j in range(len(v))])

    cx, cy = med5(cx), med5(cy)
    x = np.clip(cx - crop_w / 2, 0, W - crop_w); y = np.clip(cy - crop_h / 2, 0, H - crop_h)
    if a.static or (x.max() - x.min()) < W * 0.04:
        xe, ye = f"{int(np.median(x))}", f"{int(np.median(y))}"; mode = "קבוע"
    else:
        # אזור מת: יעד חדש רק כשהפנים זזו יותר מ-deadband מהרוחב (או 12% מהגובה); אחרת החלון נשאר
        tx, ty = [x[0]], [y[0]]; tt = [ts_[0]]
        for k in range(1, len(ts_)):
            if abs(x[k] - tx[-1]) > W * a.deadband or abs(y[k] - ty[-1]) > H * 0.12:
                tx.append(x[k]); ty.append(y[k]); tt.append(ts_[k])
        # מעבר לכל יעד חדש: 0.5 שניות עם ריכוך סינוסי (0.5-0.5*cos(pi*u))
        D = 0.5

        def ease(vals):
            e = f"{int(vals[-1])}"
            for j in range(len(tt) - 1, 0, -1):
                t0 = tt[j]; v0, v1 = int(vals[j - 1]), int(vals[j])
                u = f"min(1,(t-{t0:.2f})/{D})"
                e = f"if(lt(t,{t0:.2f}),{v0},if(lt(t,{t0 + D:.2f}),{v0}+({v1}-{v0})*(0.5-0.5*cos(PI*{u})),{e}))"
            return e

        xe, ye = ease(tx), ease(ty); mode = f"עוקב ({len(tt)} יעדים, אזור מת {int(W * a.deadband)}px)"
expr = f"crop={crop_w}:{crop_h}:'{xe}':'{ye}',scale={a.w}:{a.h}:flags=lanczos"
zoom_note = ""
if a.zoom_cues:
    # זום לפי רמזי דיבור (cues.py של talking-head-fx, מצומצם לשני סוגים, מילון עברי): מתבצע אחרי החיתוך והסקייל, ב-zoompan
    # (crop לא יכול לשנות גודל פלט בזמן ריצה). פלט קבוע, זום סביב מרכז הפנים (יחסית לחלון: אופקי במרכז, אנכי לפי חציון הדגימות).
    import json, re
    tr = json.load(open(a.zoom_cues, encoding="utf-8")); words = [w for w in tr["words"] if w.get("text")]
    PUNCH = {"הכי", "חשוב", "באמת", "לעולם", "תמיד", "חייבים", "חייב", "אסור", "כולם", "אף"}
    JUMP = {"אבל", "רגע", "בדיוק", "למה", "איך"}
    dur_v = i / fps if fps else 0
    cues = []
    for k, w in enumerate(words):
        c = w["text"].strip('",.;:()')
        base = c[1:] if c[:1] in "ולהבמשכ" and len(c) > 3 else c
        if w["start"] < 1.5:
            continue
        if c.endswith("!") or base in PUNCH or c in PUNCH:
            cues.append((w["start"], "punch"))
        elif c.endswith("?") or base in JUMP or c in JUMP:
            cues.append((w["start"], "jump"))
    chosen, last = [], -99
    for t_, kind in cues:
        if t_ - last >= 12.0 and len(chosen) < a.zoom_max:
            chosen.append((t_, kind)); last = t_
    if chosen:
        fy = float(np.median(cy)) if have else H * 0.4
        rel_y = min(0.9, max(0.1, (fy - (float(np.median(y)) if have else 0)) / crop_h))  # מיקום הפנים בתוך החלון, 0-1
        parts = []
        for t_, kind in chosen:
            if kind == "punch":  # עלייה 0.25 שניות ל-1.3, החזקה 0.45, ירידה 0.4
                parts.append(f"if(between(time,{t_:.2f},{t_+0.25:.2f}),1+0.3*(time-{t_:.2f})/0.25,if(between(time,{t_+0.25:.2f},{t_+0.7:.2f}),1.3,if(between(time,{t_+0.7:.2f},{t_+1.1:.2f}),1.3-0.3*(time-{t_+0.7:.2f})/0.4,0)))")
            else:  # חיתוך קשה ל-1.5 למשך 0.9 וחזרה
                parts.append(f"if(between(time,{t_:.2f},{t_+0.9:.2f}),1.5,0)")
        z = ("max(1," + "+".join(f"({p})" for p in parts) + ")").replace(",", "\\,")  # פסיקים בתוך ביטוי של פילטר חייבים בריחה
        zp = f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih*{rel_y:.3f}-(ih/zoom)*{rel_y:.3f}':d=1:s={a.w}x{a.h}:fps={fps:.3f}"
        expr = expr + "," + zp
        zoom_note = f"; זום: {len(chosen)} (" + ", ".join(f"{k}@{t_:.1f}" for t_, k in chosen) + ")"
    else:
        zoom_note = "; זום: לא נמצאו מילות מפתח מתאימות"
print(f"חיתוך פנים: מקור {W}x{H} → חלון {crop_w}x{crop_h}, מצב {mode}, {len(have)}/{total} דגימות עם פנים" + (f", {rejected} נדחו כפנים קטנות" if rejected else "") + zoom_note)
if a.expr_only or not a.out:
    print(expr)
else:
    run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-vf", expr, *nvenc_args(19), "-c:a", "copy", a.out]); print(f"→ {a.out}")
