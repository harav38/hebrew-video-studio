# -*- coding: utf-8 -*-
"""build.py - מכין את קובץ הסצנה (scene.json) שממנו מצלמים ומרכיבים.

קלט:  וידאו + תמלול מילים (הפורמט של skills/video-pipeline/scripts/transcribe.py: {"words":[{"text","start","end"}]})
      + קובץ נתונים (spec) שבוחר סצנה וממלא את הטקסטים שלה.
פלט:  scene.json: גודל, קצב פריימים, משפטי הכתוביות בזמן יחסי, וכל זמני הסצנה כמספרים.

בקובץ הנתונים זמן יכול להיות מספר (שניות מתחילת הקטע) או עוגן למילה בתמלול:
  {"at": "המילה", "nth": 0, "offset": -0.2, "edge": "start", "prefix": false}
העוגן מוחלף כאן בזמן האמיתי של המילה, כך שהגרפיקה נצמדת לדיבור ולא לניחוש.
ההשוואה בלי ניקוד ובלי פיסוק; "prefix": true מתאים גם מילה שרק מתחילה כך.
nth סופר מופעים: ב-start/end מתחילת התמלול, ובתוך params מתחילת הקטע.

דוגמה:
  python build.py --video in.mp4 --transcript in.json --spec examples/data.json --scene book-page --out work/scene.json
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # גם כשמריצים עם python -I
import _env  # noqa: E402

SKILL_DIR = _env.SKILL_DIR
def _rng(a, b):
    return chr(a) + "-" + chr(b)


# התווים נבנים לפי מספר, כדי שלא יהיו בקובץ תווים בלתי נראים
NIQQUD = re.compile("[" + _rng(0x0591, 0x05C7) + "]")                                  # טעמים וניקוד
BIDI = re.compile("[" + chr(0x200E) + chr(0x200F) + _rng(0x202A, 0x202E) + _rng(0x2066, 0x2069) + "]")   # תווי כיווניות
PUNCT = re.compile("[" + re.escape(".,;:!?\"'()[]-" + chr(0x05F3) + chr(0x05F4) + chr(0x2013) + chr(0x2014)) + "]")


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def clean(t):
    """מנקה תווי כיווניות בלתי נראים שמנוע התמלול מוסיף לפעמים למילה הראשונה בשורה."""
    return BIDI.sub("", t).strip()


def norm(t):
    return PUNCT.sub("", NIQQUD.sub("", clean(t)))


def probe(video):
    r = subprocess.run([_env.ffprobe(), "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", video],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("ffprobe נכשל על הווידאו: " + r.stderr[-500:])
    j = json.loads(r.stdout)
    s = j["streams"][0]
    num, den = (s.get("r_frame_rate") or "25/1").split("/")
    return {"w": int(s["width"]), "h": int(s["height"]), "fps_str": f"{num}/{den}",
            "fps": float(num) / float(den or 1), "dur": float(j["format"].get("duration", 0))}


def find_word(words, text, nth=0, t_from=-1e9, prefix=False):
    key = norm(text)
    c = 0
    for w in words:
        n = norm(w["text"])
        if w["start"] >= t_from - 0.05 and (n.startswith(key) if prefix else n == key):
            if c == nth:
                return w
            c += 1
    raise SystemExit(f'העוגן "{text}" (מופע {nth}) לא נמצא בתמלול אחרי {max(t_from, 0):.2f} שניות. בודקים את הכתיב מול התמלול.')


def anchor(words, v, t_from, rel):
    """מספר נשאר מספר; עוגן הופך לזמן (יחסי ל-rel)."""
    if isinstance(v, dict) and "at" in v:
        w = find_word(words, v["at"], int(v.get("nth", 0)), t_from, bool(v.get("prefix")))
        return round(w["end" if v.get("edge") == "end" else "start"] - rel + float(v.get("offset", 0)), 3)
    return v


def resolve(words, v, a):
    """עובר על כל הפרמטרים של הסצנה ומחליף עוגנים בזמנים יחסיים לתחילת הקטע."""
    if isinstance(v, dict):
        if "at" in v:
            return anchor(words, v, a, a)
        return {k: resolve(words, x, a) for k, x in v.items()}
    if isinstance(v, list):
        return [resolve(words, x, a) for x in v]
    return v


def phrases(words, a, b, maxc, strip=False, split_comma=True):
    """משפטי הכתוביות: שבירה לפי אורך מרבי, פיסוק ושתיקה של יותר מ-0.9 שניות.
    מחזיר [{s, e, text, words:[{t, s}]}] בזמן יחסי לתחילת הקטע."""
    ws = [w for w in words if a - 0.05 <= w["start"] < b]
    groups, cur = [], []

    def flush():
        if cur:
            groups.append(list(cur))
            cur.clear()

    for i, w in enumerate(ws):
        txt = clean(w["text"])
        ln = sum(len(clean(x["text"])) + 1 for x in cur) + len(txt)
        gap = (w["start"] - ws[i - 1]["end"]) if i else 0
        if cur and (ln > maxc or gap > 0.9):
            flush()
        cur.append(w)
        if re.search(r"[.?!]$", txt) or (split_comma and txt.endswith(",") and sum(len(clean(x["text"])) + 1 for x in cur) > maxc * 0.45):
            flush()
    flush()
    out = []
    for i, g in enumerate(groups):
        s = g[0]["start"] - a
        e = (groups[i + 1][0]["start"] - a) if i + 1 < len(groups) else g[-1]["end"] - a + 0.5
        e = min(e, g[-1]["end"] - a + 0.9)
        text = " ".join(clean(x["text"]) for x in g)
        if strip:
            text = re.sub(r"[.,]", "", text)
        out.append({"s": round(max(s, 0), 3), "e": round(e, 3), "text": text,
                    "words": [{"t": re.sub(r"[.,]", "", clean(x["text"])) if strip else clean(x["text"]),
                               "s": round(x["start"] - a, 3)} for x in g]})
    return out


def even(x):
    return int(x) // 2 * 2


def main():
    ap = argparse.ArgumentParser(description="מכין scene.json למנוע שכבות הגרפיקה")
    ap.add_argument("--video", required=True, help="קובץ הווידאו שעליו מניחים את השכבה")
    ap.add_argument("--transcript", required=True, help="תמלול מילים (JSON עם words: text/start/end)")
    ap.add_argument("--spec", required=True, help="קובץ הנתונים: סצנה אחת, או כמה סצנות לפי שם")
    ap.add_argument("--scene", help="שם הסצנה כשקובץ הנתונים מכיל כמה (למשל book-page)")
    ap.add_argument("--brand", help="קובץ JSON של שפת הארגון: colors, fonts (גובר על ברירות המחדל, נדרס על ידי spec)")
    ap.add_argument("--scale", type=float, default=1.0, help="לסצנות חלון בלבד: מכפיל לגודל הפלט (1 = 1080x1920 או 1920x1080, 2 = כפול)")
    ap.add_argument("--out", required=True, help="נתיב scene.json")
    a = ap.parse_args()
    _env.common()

    meta_all = load(os.path.join(SKILL_DIR, "scenes.meta.json"))
    spec = load(a.spec)
    if "scene" not in spec:
        if not a.scene or a.scene not in spec:
            raise SystemExit("בקובץ הנתונים כמה סצנות. בוחרים אחת עם --scene: " + ", ".join(k for k in spec if not k.startswith("_")))
        spec = spec[a.scene]
    name = spec["scene"]
    if name not in meta_all:
        raise SystemExit(f'סצנה לא מוכרת: "{name}". הקיימות: ' + ", ".join(meta_all))
    meta = meta_all[name]
    words = [dict(w, text=clean(w["text"])) for w in load(a.transcript)["words"] if clean(w.get("text", ""))]
    v = probe(a.video)

    t0 = anchor(words, spec.get("start", 0.0), -1e9, 0.0)
    t1 = anchor(words, spec.get("end", v["dur"]), -1e9, 0.0)
    t0 = max(0.0, float(t0))
    t1 = min(float(t1), v["dur"]) if v["dur"] else float(t1)
    if t1 - t0 < 0.2:
        raise SystemExit(f"קטע ריק או הפוך: start={t0:.2f} end={t1:.2f}")

    dw, dh = meta["design"]
    if meta["mode"] == "over":
        W, H = even(v["w"]), even(v["h"])
        if abs(W / H - dw / dh) / (dw / dh) > 0.03:
            raise SystemExit(f'הסצנה "{name}" מתוכננת ליחס {dw}:{dh}, והווידאו הוא {v["w"]}x{v["h"]}. '
                             "חותכים קודם את הווידאו ליחס הזה, או בוחרים סצנת חלון (paper-frame, daily-strip, daily-vertical) שמקבלת כל יחס.")
        k = W / dw
    else:
        k = a.scale
        W, H = even(dw * k), even(dh * k)

    cap = meta.get("caption")
    ph = []
    if cap is not None:
        c = dict(cap, **(spec.get("caption") or {}))
        ph = phrases(words, t0, t1, int(c.get("max_chars", 44)), bool(c.get("strip_punct")), bool(c.get("split_comma", True)))

    brand = load(a.brand) if a.brand else {}
    sb = spec.get("brand") or {}
    params = resolve(words, spec.get("params") or {}, t0)
    # ברירות מחדל לזמני "הרגע": נכנס עם המילה הראשונה שלו, יוצא זמן קצר אחרי האחרונה
    for key, items, tail in (("verse", "words", 1.5), ("key", "lines", 2.0)):
        blk = params.get(key)
        if isinstance(blk, dict) and blk.get(items):
            times = [x[1] for x in blk[items]]
            blk.setdefault("in", min(times))
            blk.setdefault("out", round(min(max(times) + tail, t1 - t0), 3))
    layout = {"mode": meta["mode"]}
    if meta["mode"] == "window":
        layout["window"] = meta["window"]
        layout["focus"] = [params.get("focus_x", meta["focus"][0]), params.get("focus_y", meta["focus"][1])]
    scene = {
        "scene": name, "n": meta["n"], "w": W, "h": H, "dw": dw, "dh": dh, "k": round(k, 6),
        "fps": v["fps"], "fps_str": v["fps_str"], "a": round(t0, 3), "b": round(t1, 3), "dur": round(t1 - t0, 3),
        "frames": int((t1 - t0) * v["fps"] + 0.5),
        "video": os.path.abspath(a.video), "src_w": v["w"], "src_h": v["h"],
        "layout": layout, "grain": spec.get("grain", meta.get("grain", 0)),
        "colors": dict(brand.get("colors") or {}, **(sb.get("colors") or {})),
        "fonts": dict(brand.get("fonts") or {}, **(sb.get("fonts") or {})),
        "ph": ph, "params": params,
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(scene, f, ensure_ascii=False, indent=1)
    print(f'{name}: {W}x{H} @ {v["fps_str"]}, {scene["dur"]} שניות, {len(ph)} משפטי כתובית')
    for p in ph:
        print(f'  {p["s"]:6.2f}-{p["e"]:6.2f}  {p["text"]}')
    print(a.out)


if __name__ == "__main__":
    main()
