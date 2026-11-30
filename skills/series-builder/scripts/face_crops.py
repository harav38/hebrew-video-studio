# -*- coding: utf-8 -*-
"""face_crops.py <key> [t_from t_to] [--work <dir>] [--aspect 9:16] [--frac 0.128 0.168]
מזהה את הפנים בשתי המצלמות של טייק (YuNet, 9 דגימות לכל מצלמה, חציון) ומחזיר לכל זווית שני חיתוכים ביחס המבוקש:
רגיל וקרוב. בזווית הצד משאירים מקום בכיוון המבט. מיועד לרילס אנכי מצילום אנכי; עובד גם ליחסים אחרים.
frac = גובה הפנים כחלק מגובה החיתוך (רגיל, קרוב). דורש ep/<key>/sync.json (sync_eps.py). פלט: ep/<key>/crops.json {F:[..],S:[..]}."""
import sys, os, subprocess, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="חיתוכים לפי זיהוי פנים לשתי הזוויות")
ap.add_argument("key"); ap.add_argument("t_from", nargs="?", type=float); ap.add_argument("t_to", nargs="?", type=float)
ap.add_argument("--work"); ap.add_argument("--aspect", default="9:16"); ap.add_argument("--frac", nargs=2, type=float, default=[0.128, 0.168])
A = ap.parse_args()
import cv2
WORK = sb.work_dir(A.work); S = sb.load_series(WORK)
d = sb.ep_dir(WORK, A.key)
sy = sb.load_json(os.path.join(d, "sync.json"))
aw, ah = [float(x) for x in A.aspect.split(":")]
ASP = aw / ah
front = S.get("front", "cam2")
if os.path.exists(os.path.join(d, "config.json")):
    front = sb.load_json(os.path.join(d, "config.json")).get("front", front)


def detect(path, times):
    FW, FH = sb.size(path); dw = 540 if FW <= FH else 960; dh = int(round(dw * FH / FW / 2) * 2); k = FW / float(dw)
    det = cv2.FaceDetectorYN.create(sb.yunet(), "", (dw, dh), 0.6, 0.3, 500)
    rows = []
    for t in times:
        raw = subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.2f" % max(0, t), "-i", path, "-frames:v", "1", "-vf", "scale=%d:%d" % (dw, dh), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                             capture_output=True).stdout
        if len(raw) != dw * dh * 3:
            continue
        _, faces = det.detect(np.frombuffer(raw, np.uint8).reshape(dh, dw, 3))
        if faces is None:
            continue
        b = max(faces, key=lambda r: r[2] * r[3])
        x, y, w, h = b[:4]; eyes = (b[4] + b[6]) / 2; nose = b[8]
        rows.append((x + w / 2, y + h / 2, h, (nose - eyes) / max(w, 1)))
    if not rows:
        sys.exit("לא זוהו פנים ב-" + path)
    a = np.median(np.array(rows), axis=0) * np.array([k, k, k, 1])
    return dict(cx=float(a[0]), cy=float(a[1]), fh=float(a[2]), gaze=float(a[3]), n=len(rows), w=FW, h=FH)


def crop(face, frac, side):
    FW, FH = face["w"], face["h"]
    hc = min(FH, face["fh"] / frac); wc = hc * ASP
    if wc > FW:
        wc = FW; hc = wc / ASP
    px = 0.5
    if side:
        px = 0.40 if face["gaze"] > 0.04 else (0.60 if face["gaze"] < -0.04 else 0.5)   # מקום בכיוון המבט
    x0 = max(0, min(FW - wc, face["cx"] - px * wc)); y0 = max(0, min(FH - hc, face["cy"] - 0.34 * hc))
    r = lambda v: int(v // 2 * 2)
    return [r(wc), r(hc), r(x0), r(y0)]


a = A.t_from if A.t_from is not None else 5.0
b = A.t_to if A.t_to is not None else sy["dur1"] - 5
ts = np.linspace(a, b, 9)
f1 = detect(sb.wp(WORK, sy["cam1"]), ts)
f2 = detect(sb.wp(WORK, sy["cam2"]), ts + sy["cam2_off"]) if sy.get("cam2") else f1
ff, fs = (f2, f1) if front == "cam2" else (f1, f2)
out = dict(F=[crop(ff, A.frac[0], False), crop(ff, A.frac[1], False)], S=[crop(fs, A.frac[0], True), crop(fs, A.frac[1], True)], face_front=ff, face_side=fs)
sb.save_json(out, os.path.join(d, "crops.json"))
print(A.key, "F", out["F"], "S", out["S"], "| פנים חזית %.0f px, צד %.0f px, מבט צד %+.2f, זוהו %d/%d" % (ff["fh"], fs["fh"], fs["gaze"], ff["n"], fs["n"]))
