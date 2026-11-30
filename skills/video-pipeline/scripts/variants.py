# -*- coding: utf-8 -*-
"""
variants.py - גרסאות פתיחה לאותו רילס (הרעיון מוכר ממחקרי "רילס ניסיון"; הקוד נכתב כאן מאפס).

הרעיון: אותו קטע מהשיעור, 3-5 פתיחות שונות. מפרסמים (או מראים לצוות) ובודקים איזו פתיחה מחזיקה צופים.
נשען על התוצרים של produce_reels.py בתיקיית העבודה: reel<n>-audio.mp4 + reel<n>-tight.transcript.aligned.json.

שימוש:
  python variants.py <work-dir> <n> --suggest              → מדפיס את המשפטים בתמלול עם זמנים, ומועמדים לקפיצה קדימה
  python variants.py <work-dir> <n> --spec reel<n>.variants.json [--draft] [--only A C] [--force]

קובץ ההגדרות (קלוד כותב אותו, המשתמש מאשר את הכותרות):
{"variants": [
  {"name": "A", "title": "כותרת *לדוגמה* ראשונה"},
  {"name": "B", "title": "בזכות הגבורה *שלהם*", "title_style": "lower", "hook": [50.9, 57.1], "zoom": true, "progress": true},
  {"name": "C", "title": "", "title_style": "none", "opening_skip": 5.8, "keywords": "אסור,הלכה", "music": false}
]}

7 הממדים (כל זוג גרסאות חייב להיות שונה ב-3 לפחות, אחרת הבדיקה לא מלמדת כלום; --force עוקף):
  1 title          טקסט הכותרת
  2 title_style    pop (ברירת מחדל) / lower / high (pop מעל הראש) / none
  3 opening        מקור / hook=[S,E] (קפיצה קדימה: המשפט החזק מוצג קודם, הבזק, ואז מההתחלה) / opening_skip=S (מתחילים מאוחר)
  4 zoom           זום פנימה 1.25 ב-1.8 השניות הראשונות
  5 progress       פס התקדמות בתחתית
  6 keywords       מילות מפתח שנשארות בצהוב בכתוביות
  7 music          מוזיקה (ברירת מחדל: המוזיקה של הרילס מ-reels.json) / false = בלי

פלט בתיקיית העבודה: reel<n>-גרסה-<name>.mp4 לכל גרסה, reel<n>-variants-sheet.jpg (הפריים הראשון ו-2 שניות של כל גרסה, זה לצד זה),
reel<n>-variants.json (מה כל גרסה ומה ההבדלים). verify_output רץ על כל גרסה.
"""
import os, sys, json, argparse, subprocess, itertools, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FFMPEG, probe, load_json, save_json, nvenc_args, MUSIC_DIR  # noqa: E402

S = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
M = MUSIC_DIR
DIMS = ["title", "title_style", "opening", "zoom", "progress", "keywords", "music"]
ZOOM_DUR, ZOOM_F, FLASH = 1.8, 1.25, 0.12


def run(args, cwd, ok=(0,)):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in ok:
        raise SystemExit(os.path.basename(str(args[1] if args[0] == PY else args[0])) + " נכשל:\n" + (r.stdout[-800:] + r.stderr[-1500:]).strip())
    return r.stdout


def py(script, *args, cwd, ok=(0,)):
    return run([PY, "-I", os.path.join(S, script), *args], cwd, ok)


def dim_values(v):
    op = "hook:%s-%s" % tuple(v["hook"]) if v.get("hook") else ("skip:%s" % v["opening_skip"] if v.get("opening_skip") else "מקור")
    return {"title": (v.get("title") or "").replace("*", "").strip(), "title_style": v.get("title_style", "pop") if v.get("title") else "none",
            "opening": op, "zoom": bool(v.get("zoom")), "progress": bool(v.get("progress")),
            "keywords": ",".join(sorted(k.strip() for k in (v.get("keywords") or "").split(",") if k.strip())), "music": v.get("music", True) is not False}


def check_pairs(vs):
    bad = []
    for a, b in itertools.combinations(vs, 2):
        da, db = dim_values(a), dim_values(b)
        diff = [d for d in DIMS if da[d] != db[d]]
        if len(diff) < 3:
            bad.append((a["name"], b["name"], diff))
    return bad


def snap_range(words, s, e):
    """מצמיד את הקפיצה לגבולות מילים: מתחילת המילה הראשונה בטווח (פחות 0.05) עד סוף האחרונה (ועוד 0.2)."""
    inside = [w for w in words if w["start"] >= s - 0.15 and w["end"] <= e + 0.3]
    if not inside:
        raise SystemExit(f"אין מילים בטווח {s}-{e}")
    return max(0.0, inside[0]["start"] - 0.05), inside[-1]["end"] + 0.2, inside


def shift_transcript(t, pieces, total):
    """pieces = [(src_start, src_end, dst_start)], בונה תמלול חדש לפי סדר הקטעים בפלט."""
    words, segs = [], []
    for s0, s1, d0 in pieces:
        for w in t["words"]:
            if w["start"] >= s0 - 0.01 and w["end"] <= s1 + 0.01:
                words.append({**w, "start": round(w["start"] - s0 + d0, 3), "end": round(w["end"] - s0 + d0, 3)})
        for sg in t["segments"]:
            if sg["end"] > s0 + 0.05 and sg["start"] < s1 - 0.05:
                segs.append({**sg, "start": round(max(sg["start"], s0) - s0 + d0, 3), "end": round(min(sg["end"], s1) - s0 + d0, 3)})
    out = {k: v for k, v in t.items() if k not in ("words", "segments", "cuts")}
    out.update(words=words, segments=segs, duration=round(total, 3))
    return out


def build_source(work, base, crop, v, t, dur, out):
    """מקור אנכי לגרסה: חיתוך לפנים, ואז קפיצה קדימה / התחלה מאוחרת / זום. מחזיר תמלול מותאם."""
    vf0 = f"[0:v]{crop},setsar=1"
    if v.get("hook"):
        hs, he, _ = snap_range(t["words"], *v["hook"])
        hd = he - hs
        fc = (f"{vf0},split[v1][v2];[0:a]asplit[a1][a2];"
              f"[v1]trim={hs:.3f}:{he:.3f},setpts=PTS-STARTPTS[hv];[a1]atrim={hs:.3f}:{he:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.03,afade=t=out:st={hd-0.12:.3f}:d=0.12[ha];"
              f"[v2]setpts=PTS-STARTPTS[mv];[a2]afade=t=in:d=0.03[ma];"
              f"[hv][ha][mv][ma]concat=n=2:v=1:a=1[cv][ca];"
              f"[cv]drawbox=x=0:y=0:w=iw:h=ih:color=white@0.85:t=fill:enable='between(t,{hd:.3f},{hd+FLASH:.3f})'[pv]")
        pieces, total = [(hs, he, 0.0), (0.0, dur, hd)], hd + dur
    elif v.get("opening_skip"):
        sk = float(v["opening_skip"])
        nxt = [w for w in t["words"] if w["start"] >= sk - 0.05]
        sk = max(0.0, nxt[0]["start"] - 0.08) if nxt else sk
        fc = (f"{vf0},trim={sk:.3f},setpts=PTS-STARTPTS[pv];[0:a]atrim={sk:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04[ca]")
        pieces, total = [(sk, dur, 0.0)], dur - sk
    else:
        fc = f"{vf0}[pv];[0:a]anull[ca]"
        pieces, total = [(0.0, dur, 0.0)], dur
    if v.get("zoom"):
        zw, zh = int(1080 * ZOOM_F) // 2 * 2, int(1920 * ZOOM_F) // 2 * 2
        fc += (f";[pv]split[za][zb];[zb]scale={zw}:{zh},crop=1080:1920:{(zw-1080)//2}:{int((zh-1920)*0.35)}[zz];"
               f"[za][zz]overlay=0:0:enable='lt(t,{ZOOM_DUR})'[fv]")
    else:
        fc += ";[pv]null[fv]"
    run([FFMPEG, "-v", "error", "-y", "-i", base, "-filter_complex", fc, "-map", "[fv]", "-map", "[ca]", *nvenc_args(16),
         "-c:a", "aac", "-b:a", "256k", out], work)
    return shift_transcript(t, pieces, total)


def suggest(t):
    print("משפטים (שניות מתחילת הרילס):")
    for sg in t["segments"]:
        print(f"  {sg['start']:6.2f}-{sg['end']:6.2f}  {sg['text']}")
    dur = t.get("duration") or t["segments"][-1]["end"]
    cands = [sg for sg in t["segments"] if sg["start"] > dur * 0.3 and 1.5 <= sg["end"] - sg["start"] <= 6.5]
    print("\nמועמדים לקפיצה קדימה (hook): משפט קצר מהחצי השני, 1.5-6.5 שניות; לבחור את החד ביותר (מסקנה, פסק, הפתעה):")
    for sg in cands:
        print(f"  [{sg['start']:.2f}, {sg['end']:.2f}]  {sg['text']}")


def sheet(files, out):
    from PIL import Image, ImageDraw
    tmp = tempfile.mkdtemp(prefix="vsheet-")
    cols = []
    for name, f in files:
        frames = []
        for i, at in enumerate((0.15, 2.0)):
            p = os.path.join(tmp, f"{name}-{i}.jpg")
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", str(at), "-i", f, "-frames:v", "1", "-vf", "scale=360:640", p], capture_output=True)
            frames.append(Image.open(p) if os.path.exists(p) else Image.new("RGB", (360, 640), "gray"))
        cols.append((name, frames))
    W = Image.new("RGB", (len(cols) * 380 + 20, 2 * 660 + 60), "white")
    d = ImageDraw.Draw(W)
    for c, (name, frames) in enumerate(cols):
        d.text((20 + c * 380 + 170, 15), name, fill="black")
        for r, im in enumerate(frames):
            W.paste(im, (20 + c * 380, 50 + r * 660))
    W.save(out, quality=88)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("n", type=int); ap.add_argument("--spec"); ap.add_argument("--suggest", action="store_true")
    ap.add_argument("--draft", action="store_true", help="רינדור מהיר 540p לבדיקה"); ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--force", action="store_true", help="לרנדר גם כשזוג גרסאות שונה בפחות מ-3 ממדים")
    a = ap.parse_args()
    work, b = os.path.abspath(a.work), f"reel{a.n}"
    base = os.path.join(work, b + "-audio.mp4")
    t = load_json(os.path.join(work, b + "-tight.transcript.aligned.json"))
    if a.suggest:
        suggest(t); return
    spec = load_json(a.spec if os.path.isabs(a.spec or "") else os.path.join(work, a.spec or b + ".variants.json"))
    vs = spec["variants"]
    if not 2 <= len(vs) <= 5:
        raise SystemExit("צריך 2-5 גרסאות")
    bad = check_pairs(vs)
    for x, y, diff in bad:
        print(f"⚠️ גרסאות {x} ו-{y} שונות רק ב-{len(diff)} ממדים ({', '.join(diff) or 'אף אחד'}); צריך 3 לפחות")
    if bad and not a.force:
        raise SystemExit("לא מרנדר. לשנות את קובץ ההגדרות או להריץ עם --force")
    music = None
    rj = os.path.join(work, "reels.json")
    if os.path.exists(rj):
        music = next((r.get("music") for r in load_json(rj).get("reels", []) if r.get("n") == a.n), None)
    crop_f = os.path.join(work, b + ".crop.txt")
    if os.path.exists(crop_f):
        crop = open(crop_f, encoding="utf-8").read().strip()
    else:
        crop = [l for l in py("face_crop.py", base, "--expr-only", cwd=work).splitlines() if l.startswith("crop=")][-1]
        open(crop_f, "w", encoding="utf-8").write(crop)
    info = probe(base)
    dur = t.get("duration") or info["duration"]
    results, files = [], []
    for v in vs:
        if a.only and v["name"] not in a.only:
            continue
        nm = f"{b}-גרסה-{v['name']}"
        print(f"\n== גרסה {v['name']}: {dim_values(v)}")
        src = os.path.join(work, nm + "-src.mp4")
        tv = build_source(work, base, crop, v, t, dur, src)
        tj = os.path.join(work, nm + ".transcript.json"); save_json(tv, tj)
        cap = [tj, "--style", "karaoke", "--w", "1080", "--h", "1920", "--font", "Heebo", "--out", nm + ".ass"]
        st = v.get("title_style", "pop")
        if v.get("title") and st != "none":
            cap += ["--title", v["title"].replace("*", "") if st == "lower" else v["title"], "--title-style", "lower" if st == "lower" else "pop"]  # lower לא מכיר *מילה*
            if st == "high":
                cap += ["--title-bottom", "0.21"]
        if v.get("keywords"):
            cap += ["--keywords", v["keywords"]]
        py("captions.py", *cap, cwd=work)
        out = os.path.join(work, nm + ".mp4")
        rnd = [src, out, "--ass", nm + ".ass"]
        if v.get("music", True) is not False and music:
            rnd += ["--music", os.path.join(M, music), "--below-voice", "22"]
        rnd += ["--normalize"]
        if v.get("progress"):
            rnd += ["--progress"]
        if a.draft:
            rnd += ["--draft"]
        print("  " + py("render.py", *rnd, cwd=work).strip().splitlines()[-1][:160])
        ver = py("verify_output.py", out, cwd=work, ok=(0, 1, 2)).strip().splitlines()
        verdict = ver[-1] if ver else ""
        print("  בקרה: " + verdict[:160])
        os.remove(src)
        results.append({"name": v["name"], "file": out, "dims": dim_values(v), "spec": v, "duration": round(tv["duration"], 1), "verify": verdict})
        files.append((v["name"], out))
    vj = os.path.join(work, b + "-variants.json")
    if a.only and os.path.exists(vj):  # --only: לשמור את הגרסאות שלא רונדרו מחדש
        done = {r["name"] for r in results}
        prev = [r for r in load_json(vj).get("variants", []) if r["name"] not in done and os.path.exists(r["file"])]
        order = [v["name"] for v in vs]
        results = sorted(results + prev, key=lambda r: order.index(r["name"]) if r["name"] in order else 99)
        files = [(r["name"], r["file"]) for r in results]
    names = [r["name"] for r in results]
    diffs = {f"{x}-{y}": [d for d in DIMS if dim_values(results[i]["spec"])[d] != dim_values(results[j]["spec"])[d]]
             for (i, x), (j, y) in itertools.combinations(list(enumerate(names)), 2)}
    save_json({"reel": a.n, "music": music, "variants": results, "pair_diffs": diffs}, vj)
    if files:
        sp = os.path.join(work, b + "-variants-sheet.jpg"); sheet(files, sp)
        print(f"\nדף השוואה (פריים ראשון ו-2 שניות): {sp}")
    print(f"גרסאות בתיקייה: {len(results)} → {vj}")


if __name__ == "__main__":
    main()
