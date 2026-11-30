# -*- coding: utf-8 -*-
"""make_configs.py <episodes.json> [key ...] [--work <dir>] [--force]
כותב ep/<key>/config.json + fixes.txt לכל פרק, מקובץ הגדרות תוכן אחד (ראו examples/episodes.example.json) ומ-sync.json של כל פרק.
כל התוכן (שמות, תיקוני תמלול, ציטוטים, משפטי מפתח, כותרות) יושב בקובץ הזה, שנשמר בתיקיית העבודה ולא בסקיל.

מבנה episodes.json:
  {"common": {...שדות לכל הפרקים...}, "reel_common": {...שדות לכל הרילסים...},
   "episodes": [{"key", "format": "wide" | "reel", "name", "number", "badge", "start", "end", "out_name",
                 "fixes": ["שגוי => נכון", ...], "drops": [[מ, עד]], "quotes": [...], "keys": [...], "title": [...], ...כל שדה אחר של config}]}
start / end = גבולות הדיבור של הטייק על שעון מצלמה 1 (מ-raw.txt). t0 ו-t1 מחושבים מהם: מעט לפני המילה הראשונה ואחרי האחרונה,
בתוך המשך של שתי המצלמות. ברילס ("format": "reel") נוספות ברירות המחדל של רילס, והחיתוכים נמדדים ב-face_crops.py אם אין crops.json.
קובץ config.json קיים לא נדרס בלי --force (גרסה חדשה נשמרת ליד הישנה: הקודם מועתק ל-chk/cfg_<key>_<n>.json)."""
import os, sys, subprocess, argparse, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="יצירת קובצי ההגדרות של הפרקים מקובץ תוכן אחד")
ap.add_argument("episodes"); ap.add_argument("keys", nargs="*"); ap.add_argument("--work"); ap.add_argument("--force", action="store_true")
A = ap.parse_args()
WORK = sb.work_dir(A.work); S = sb.load_series(WORK)
E = sb.load_json(sb.wp(WORK, A.episodes))

# ברירות המחדל של רילס: בלי פתיח, קצב מהודק יותר, שוטים קצרים יותר, הגרפיקה במרכז ומותרת בשתי הזוויות.
# המאסטר ברזולוציית המקור (צילום אנכי 4K = 2160x3840), אף פעם לא מתחתיה.
REEL = dict(op=0, out_w=2160, out_h=3840, gfx_scale=2, stage="reel", vw=1080, vh=1920, style="A", gfx_any_angle=True,
            pmin=0.6, k_after=0.13, k_before=0.19, f_min=6.0, s_min=3.5, s_max=6.0, open_front=5.0, end_front=4.0,
            fade_out=0.45, title_in=0.25, title_end=4.6, music_open=0.30, music_under=0.16)
SKIP = ("format", "start", "end", "fixes")

for e in E["episodes"]:
    key = e["key"]
    if A.keys and key not in A.keys:
        continue
    d = os.path.join(WORK, "ep", key); os.makedirs(d, exist_ok=True)
    reel = e.get("format") == "reel"
    C = dict(key=key)
    sy = sb.load_json(os.path.join(d, "sync.json")) if os.path.exists(os.path.join(d, "sync.json")) else {}
    for f in ("cam1", "cam2", "cam2_off", "lapel", "lapel_zero", "transcript"):
        if f in sy:
            C[f] = sy[f]
    if reel:
        C.update(REEL)
    C.update(E.get("common") or {})
    if reel:
        C.update(E.get("reel_common") or {})
    C.update({k: v for k, v in e.items() if k not in SKIP})
    if "master" not in C:
        if "cam1" not in C:
            sys.exit("%s: אין sync.json (מריצים sync_eps.py) ואין cam1 בהגדרות" % key)
        first = C.get("first", "F")
        cam2_is_front = C.get("front", S.get("front", "cam2")) == "cam2"
        off = float(C.get("cam2_off", 0)) if C.get("cam2") else 0.0
        # הטייק מתחיל רק כששתי המצלמות כבר מצלמות (אלא אם הוא נפתח בזווית של מצלמה 1)
        opens_cam2 = C.get("cam2") and ((first == "F") == cam2_is_front)
        lo = max(0.02, -off + 0.06) if opens_cam2 else 0.02
        hi = min(sy.get("dur1", 1e9) - 0.12, sy.get("cam2_end_on_cam1", 1e9) - 0.12)
        if "t0" not in e:
            C["t0"] = round(max(float(e["start"]) - 0.35, lo), 2)
        if "t1" not in e:
            C["t1"] = round(min(float(e["end"]) + 0.9, hi), 2)
        if reel and "crops" not in C:
            cj = os.path.join(d, "crops.json")
            if not os.path.exists(cj):
                r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(sb.HERE, "face_crops.py"), key, "%.1f" % (C["t0"] + 3), "%.1f" % (C["t1"] - 3), "--work", WORK],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
                print(" ", (r.stdout or r.stderr).strip()[-300:])
            if os.path.exists(cj):
                cr = sb.load_json(cj); C["crops"] = dict(F=cr["F"], S=cr["S"])
    else:                                                   # מאסטר מחובר מראש (prep_single.py)
        C.setdefault("t0", 0)
        if "t1" not in C:
            C["t1"] = round(sb.duration(sb.wp(WORK, C["master"])), 2)
        C["angles"] = [[0, "F"]]
    C.setdefault("out_name", key)
    C.setdefault("angles", "auto")
    cfg = os.path.join(d, "config.json")
    if os.path.exists(cfg):
        if not A.force:
            print("%s: config.json קיים, לא נדרס (--force כדי להחליף; הקודם נשמר ב-chk)" % key); continue
        os.makedirs(os.path.join(WORK, "chk"), exist_ok=True)
        n = 1
        while os.path.exists(os.path.join(WORK, "chk", "cfg_%s_%d.json" % (key, n))):
            n += 1
        shutil.copy2(cfg, os.path.join(WORK, "chk", "cfg_%s_%d.json" % (key, n)))
    sb.save_json(C, cfg, indent=2)
    fx = e.get("fixes", [])
    open(os.path.join(d, "fixes.txt"), "w", encoding="utf-8").write(("\n".join(fx) + "\n") if isinstance(fx, list) else fx)
    print("%s: t0 %s  t1 %s  %s  -> %s" % (key, C.get("t0"), C.get("t1"), "רילס" if reel else "רוחב", C["out_name"]))
