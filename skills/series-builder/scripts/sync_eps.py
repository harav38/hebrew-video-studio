# -*- coding: utf-8 -*-
"""sync_eps.py [key ...] [--work <dir>]
לכל פרק שב-series.json -> episodes: היסט מצלמה 2 מול מצלמה 1, נקודת האפס של ההקלטה הרציפה (דש),
ותמלול הטייק עם ההפסקות. פלט: <work>/ep/<key>/sync.json + raw.txt.
  episodes: [{"key": "ep1", "cam1": "raw/cam1/....MP4", "cam2": "raw/cam2/....MP4", "lapel_start": 1234.5 (אופציונלי)}]
  lapel:    [{"file": "raw/lapel/....WAV", "base": 0.0, "transcript": "tr/....transcript.json"}]   (אפשר להשמיט: אז הקול מהמצלמה)
lapel_start (אומדן הזמן בהקלטה הרציפה של תחילת הקליפ) נלקח מהפרק, ואם אין: מ-clipmap.json לפי שם קובץ מצלמה 1.
בדיקות חובה על הפלט: cam2_conf ו-lapel_conf גבוהים (מעל 8 בערך), ו-cam2_end_on_cam1: המצלמה השנייה נעצרת לפעמים לפני הראשונה."""
import json, os, sys, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb
from sync2 import offset

sb.utf8()
ap = argparse.ArgumentParser(description="סנכרון מצלמות והקלטה רציפה לכל פרק")
ap.add_argument("keys", nargs="*"); ap.add_argument("--work")
A = ap.parse_args()
WORK = sb.work_dir(A.work); S = sb.load_series(WORK)
EPS = [e for e in S.get("episodes", []) if not A.keys or e["key"] in A.keys]
if not EPS:
    sys.exit("אין פרקים מתאימים ב-series.json -> episodes")
parts = sorted(S.get("lapel") or [], key=lambda p: float(p.get("base", 0)))
cm = sb.load_json(os.path.join(WORK, "clipmap.json"))["clips"] if os.path.exists(os.path.join(WORK, "clipmap.json")) else []

for e in EPS:
    key = e["key"]; f1 = sb.wp(WORK, e["cam1"]); f2 = sb.wp(WORK, e["cam2"]) if e.get("cam2") else None
    d1 = sb.duration(f1)
    info = dict(key=key, cam1=e["cam1"], dur1=round(d1, 2))
    if f2:
        d2 = sb.duration(f2)
        o2, cf2 = offset(f1, f2)                               # מצלמה 2 מתחילה ב-o2 על שעון מצלמה 1
        info.update(cam2=e["cam2"], cam2_off=round(-o2, 4), cam2_conf=round(cf2, 1), dur2=round(d2, 2), cam2_end_on_cam1=round(d2 + o2, 2))
    zero, tr = 0.0, None
    if parts:
        g = e.get("lapel_start")
        if g is None:
            stem = os.path.basename(f1)
            hit = [c for c in cm if c.get("cam1") and stem.startswith(c["cam1"])]
            if not hit:
                sys.exit("%s: אין אומדן לזמן בהקלטה הרציפה (lapel_start בפרק, או clipmap.json מ-map_clips.py)" % key)
            g = hit[0]["lapel_start"]
        part = max((p for p in parts if float(p.get("base", 0)) - 5 <= g), key=lambda p: float(p.get("base", 0)), default=parts[0])
        base = float(part.get("base", 0))
        ss = max(0.0, g - base - 25)
        ol, cfl = offset(f1, sb.wp(WORK, part["file"]), ss, d1 + 50)
        zero = ss - ol                                         # הזמן בקובץ ההקלטה הרציפה של אפס מצלמה 1
        tr = part.get("transcript") or "tr/" + os.path.splitext(os.path.basename(part["file"]))[0] + ".transcript.json"
        info.update(lapel=part["file"], lapel_zero=round(zero, 4), lapel_conf=round(cfl, 1), transcript=tr)
    else:
        tr = e.get("transcript") or "tr/" + os.path.splitext(os.path.basename(f1))[0] + ".transcript.json"
        info.update(transcript=tr)
    d = os.path.join(WORK, "ep", key); os.makedirs(d, exist_ok=True)
    if os.path.exists(sb.wp(WORK, tr)):
        out, prev = [], None
        for w in sb.load_json(sb.wp(WORK, tr))["words"]:
            t = w["start"] - zero
            if -1 < t < d1 + 1:
                gap = (t - prev) if prev is not None else 0
                if gap > 0.45:
                    out.append("\n[%.2f +%.2f] " % (t, gap))       # [הזמן על שעון מצלמה 1, אורך ההפסקה שלפני]
                out.append(sb.wtext(w) + " "); prev = w["end"] - zero
        open(os.path.join(d, "raw.txt"), "w", encoding="utf-8").write("".join(out))
    else:
        print("  %s: אין תמלול (%s), raw.txt לא נכתב" % (key, tr))
    sb.save_json(info, os.path.join(d, "sync.json"))
    warn = []
    if info.get("cam2_conf", 99) < 8: warn.append("התאמת מצלמה 2 חלשה")
    if info.get("lapel_conf", 99) < 8: warn.append("התאמת ההקלטה הרציפה חלשה")
    print(key, json.dumps(info, ensure_ascii=False), ("  !! " + ", ".join(warn)) if warn else "", flush=True)
