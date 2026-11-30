# -*- coding: utf-8 -*-
"""side_crops.py <key>... [--work <dir>]
חיתוך מותאם לכל קטע של מצלמת הצד. הצלם מזיז ומקרב את המצלמה בין הטייקים, ולפעמים גם באמצע טייק, ולכן חיתוך קבוע
אחד לא מחזיק: נחשף פס לא רצוי בקצה הפריים (חלון בהיר, מסגרת, ציוד). כאן מודדים בכל קטע צד (התחלה, אמצע, סוף):
  1. את "הקצה": מעבר מאזור בהיר לאזור כהה בפס אופקי של הפריים (series.json -> side_edge). בלי side_edge: רק לפי הפנים.
  2. את הפנים (YuNet), לקביעת הגובה.
קטעים עם אותו קצה (עד 16 פיקסלים) נחשבים אותו מצב מצלמה ומקבלים אותו חיתוך. הזום החלופי (var=1) הוא תקריב בלבד: לא מתרחקים.
דורש plan.json (אחרי prep). פלט: ep/<key>/side_crops.json {"<מספר קטע>": [w,h,x,y]} + דף בדיקה <work>/chk/sc_<key>.jpg.
הגלאי תלוי במקום הצילום: את הפרמטרים של side_edge מכוונים על פריים אמיתי, ותמיד מסתכלים על דף הבדיקה.

side_edge (כל הערכים בפריים מוקטן ל-1920 רוחב):
  rows [230,420]   הפס האופקי שבו מחפשים      bright 205 / dark 185   ספי הבהירות משני צידי הקצה
  x_range [100,1100]  טווח החיפוש              safe 96 (בפיקסלים של המקור)  מרווח ביטחון מהקצה הנמדד
  keep "right"     איזה צד של הקצה נשאר בפריים (right = חותכים את מה שמשמאל לקצה)"""
import sys, os, subprocess, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="חיתוך מותאם לכל קטע של מצלמת הצד")
ap.add_argument("keys", nargs="+"); ap.add_argument("--work")
A = ap.parse_args()
import cv2
WORK = sb.work_dir(A.work)
AW = 1920
ev = lambda v: int(v // 2 * 2)


def grab(path, t, lut, ah):
    raw = subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.2f" % t, "-i", path, "-frames:v", "1", "-vf", "%sscale=%d:%d" % (lut, AW, ah),
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True, cwd=WORK).stdout
    return np.frombuffer(raw, np.uint8).reshape(ah, AW, 3) if len(raw) == AW * ah * 3 else None


def edge(img, E, k):
    r0, r1 = E.get("rows", [230, 420]); x0, x1 = E.get("x_range", [100, 1100])
    col = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(float)[r0:r1].mean(axis=0)
    if E.get("keep", "right") == "left":
        col = col[::-1]
    bright = col > E.get("bright", 205)
    for x in range(max(40, x0), min(len(col) - 60, x1)):
        if bright[x - 40:x].mean() > 0.9 and col[x + 6:x + 60].mean() < E.get("dark", 185):
            return x * k
    return None


for key in A.keys:
    d = sb.ep_dir(WORK, key)
    S, C = sb.load_ep(WORK, d); p = sb.load_json(os.path.join(d, "plan.json"))
    front = C.get("front", S.get("front", "cam2")); side = "cam1" if front == "cam2" else "cam2"
    cam = sb.wp(WORK, C[side]); off = float(C.get("cam2_off", 0)) if side == "cam2" else 0.0
    SW, SH = sb.size(cam); k = SW / float(AW); ah = ev(AW * SH / SW)
    W, H = int(C.get("out_w", 3840)), int(C.get("out_h", 2160)); asp = H / float(W)
    E = C.get("side_edge", S.get("side_edge"))
    base = (C.get("crops") or S.get("crops") or {}).get("S")
    lut = sb.lut_filter(WORK, C.get("lut", S.get("lut")))
    det = cv2.FaceDetectorYN.create(sb.yunet(), "", (AW // 2, ah // 2), 0.6, 0.3, 500)

    def face(img):
        _, fs = det.detect(cv2.resize(img, (AW // 2, ah // 2)))
        if fs is None:
            return None
        b = max(fs, key=lambda r: r[2] * r[3])
        return ((b[0] + b[2] / 2) * 2 * k, (b[1] + b[3] / 2) * 2 * k, b[3] * 2 * k)

    rows = []
    for i, x in enumerate(p["pieces"]):
        if x["ang"] != "S":
            continue
        es, fs, mid = [], [], None
        for fr in (0.04, 0.5, 0.96):
            im = grab(cam, float(C["t0"]) + off + x["a"] + (x["b"] - x["a"]) * fr, lut, ah)
            if im is None:
                continue
            if fr == 0.5:
                mid = im
            e = edge(im, E, k) if E else None; f = face(im)
            if e: es.append(e)
            if f: fs.append(f)
        rows.append(dict(i=i, var=x["var"], e=max(es) if es else None, es=es, fs=fs, mid=mid))
    if not rows:
        print(key, "אין קטעי צד"); continue
    known = [r["e"] for r in rows if r["e"]]
    for r in rows:
        if r["e"] is None:
            r["e"] = max(known) if known else 0
            if E:
                print("  !! קטע %d: הקצה לא זוהה, לוקחים %s" % (r["i"], "את המקסימום" if known else "את חיתוך ברירת המחדל"))
    out, tiles = {}, []
    wmax = base[0][0] if base else ev(min(SW, SH / asp))
    safe = (E or {}).get("safe", 96)
    left = (E or {}).get("keep", "right") == "left"
    for r in rows:
        grp = [q for q in rows if abs(q["e"] - r["e"]) <= 16]          # אותו מצב מצלמה
        faces = [f for q in grp for f in q["fs"]]
        if E and known:
            lim = ev(max(q["e"] for q in grp) + safe)                   # כמה חותכים מהצד שבו הקצה
            w = int(min(wmax, SW - lim) // 32 * 32); x0 = (SW - lim - w) if left else lim
        else:
            w = int(wmax // 32 * 32); x0 = base[0][2] if base else ev((SW - w) / 2)
        h = ev(w * asp)
        if faces:
            Fm = np.median(np.array(faces), axis=0)
            y0 = Fm[1] - 0.92 * Fm[2] - 0.15 * h
        else:
            y0 = base[0][3] if base else (SH - h) / 2
        y0 = ev(max(0, min(SH - h, y0)))
        if r["var"] == 0:
            cr = [w, h, ev(x0), y0]
        else:                                                           # תקריב: 92%, מוסט הרחק מהקצה
            wt = int(w * 0.92 // 32 * 32); ht = ev(wt * asp)
            cr = [wt, ht, ev(x0 + (w - wt) * (0.3 if left else 0.7)), ev(y0 + (h - ht) * 0.45)]
        out[str(r["i"])] = cr
        if r["mid"] is not None:
            m = cv2.resize(r["mid"], (SW, SH))[cr[3]:cr[3] + cr[1], cr[2]:cr[2] + cr[0]]
            m = cv2.resize(m, (640, ev(640 * asp))); cv2.putText(m, "%d v%d e%d" % (r["i"], r["var"], r["e"]), (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            tiles.append(m)
        print("  קטע %3d  סוג %d  קצה %s  פנים %d -> חיתוך %s" % (r["i"], r["var"], r["es"], len(r["fs"]), cr))
    sb.save_json(out, os.path.join(d, "side_crops.json"), indent=None)
    if tiles:
        th = tiles[0].shape[0]
        while len(tiles) % 3:
            tiles.append(np.zeros((th, 640, 3), np.uint8))
        sheet = np.vstack([np.hstack(tiles[j:j + 3]) for j in range(0, len(tiles), 3)])
        os.makedirs(os.path.join(WORK, "chk"), exist_ok=True)
        cv2.imwrite(os.path.join(WORK, "chk", "sc_%s.jpg" % key), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print(key, "קטעי צד:", len(rows), "· דף בדיקה: chk/sc_%s.jpg" % key)
