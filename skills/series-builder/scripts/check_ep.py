# -*- coding: utf-8 -*-
"""check_ep.py <key>... [--work <dir>]
בקרת איכות לפרק גמור: (1) דף פריימים ברגעי הגרפיקה (פתיח, כותרת, כל משפט מפתח וציטוט, זווית הצד, הסיום) -> ep/<key>/check.jpg
(2) סנכרון תמונה-קול: קורלציית שמע בין המאסטר לקובץ המצלמה בשלושה מקטעים (התחלה, אמצע, סוף), בנפרד לכל זווית.
עד כ-50ms נחשב תקין. היסט קבוע בכל המקטעים מתקנים ב-voice_delay_ms; היסט שגדל = סחיפה (לבדוק את ספירת הפריימים).
המדידה מול שמע המצלמה, ולכן כוללת את ההיסט הקבוע בין מיקרופון המצלמה להקלטת הדש אם יש כזה."""
import os, subprocess, sys, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="דף פריימים + מדידת סנכרון לפרק גמור")
ap.add_argument("keys", nargs="+"); ap.add_argument("--work")
A = ap.parse_args()
WORK = sb.work_dir(A.work)


def aud(path, ss, t):
    a = np.frombuffer(subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.3f" % ss, "-t", "%.3f" % t, "-i", path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                                     capture_output=True).stdout, dtype=np.float32).astype(float)
    return a - a.mean() if len(a) else a


for key in A.keys:
    d = sb.ep_dir(WORK, key)
    S, C = sb.load_ep(WORK, d); pl = sb.load_json(os.path.join(d, "plan.json")); D = sb.load_json(os.path.join(d, "data.json"))
    fps = D["fps"]
    M = os.path.join(d, C["out_name"] + ".mp4"); m = os.path.join(d, C["out_name"] + "-FullHD.mp4")
    if not os.path.exists(m):
        m = M
    ts = ([min(3.4, D["op"] * .8)] if D["op"] > 0 else []) + [D["op"] + 2.4] + [k["t2"] + 0.8 for k in D["keys"]] + [(q["s"] + q["se"]) / 2 + 0.5 for q in D["quotes"]]
    side = [p for p in pl["pieces"] if p["ang"] == "S"]
    ts += [D["op"] + p["out"] + 1.0 for p in side[:2]] + [D["dur"] - 2.2]
    ts = sorted(t for t in ts if 0 <= t < D["dur"])[:12]
    sel = "+".join("eq(n\\,%d)" % int(round(t * fps)) for t in ts)
    cols = 4; rows = (len(ts) + cols - 1) // cols
    out = os.path.join(d, "check.jpg")
    sb.run([sb.FFMPEG, "-v", "error", "-y", "-i", m, "-vf", "select='%s',scale=640:-2,tile=%dx%d" % (sel, cols, rows), "-frames:v", "1", "-fps_mode", "passthrough", "-q:v", "3", out], check=False)
    front = C.get("front", S.get("front", "cam2"))
    res = []
    for i in sorted(set([0, len(pl["pieces"]) // 2, len(pl["pieces"]) - 1])):
        p = pl["pieces"][i]
        name = front if p["ang"] == "F" else ("cam1" if front == "cam2" else "cam2")
        if not C.get(name):
            name = "cam1"
        if not C.get(name):
            continue                                            # פרק ממאסטר מחובר מראש (prep_single): אין קובץ מצלמה להשוות אליו
        ss = float(C["t0"]) + p["a"] + (float(C.get("cam2_off", 0)) if name == "cam2" else 0)
        L = min(3.5, p["n"] / fps - 0.2)
        if L < 1.0:
            continue
        a = aud(sb.wp(WORK, C[name]), ss, L); b = aud(M, D["op"] + p["out"], L)
        if not len(a) or not len(b):
            continue
        n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
        c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n); k = int(np.argmax(c)); lag = k if k < n // 2 else k - n
        res.append("%s:%+dms" % (p["ang"], round(lag / 8)))
    print("%-14s %5.1fs  סנכרון %s  מפתח %d ציטוט %d  -> %s" % (key, D["dur"], " ".join(res) or "(לא נמדד)", len(D["keys"]), len(D["quotes"]), out), flush=True)
