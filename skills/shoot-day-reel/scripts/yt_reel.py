# -*- coding: utf-8 -*-
"""עריכת רילס בפורמט "יום צילום" מקצה לקצה, לפי הגדרה ב-reels_config.py של הצילום (ראו shoot_common.py).
שימוש: yt_reel.py <מפתח-רילס> <שלב>
שלבים: plan (מדפיס מה נשאר ומה יורד, בלי לגעת בווידאו) | frames (פריים מכל פאנל לבדיקת מסגור)
        build (פאנלים + חיתוך קצוות + הידוק + ניקוי שמע + יישור מילים, לכל מקטע) | cut (הרכבה, זוויות, כותרת, רינדור, בדיקה) | all
        send [--max-mb N] (עותק Full HD עד גודל יעד לשליחה לפי כתובת, מתוך final.mp4; ברירת המחדל shoot_day.send_max_mb = 58. לא שולח)
שיטה: קובץ עבודה אחד עם שלושה פאנלים זה לצד זה (חזית | צד רחב | צד קרוב, 3240x1920) ושמע המיקרופון.
כל כלי הצינור רצים עליו, ובסוף בוחרים פאנל לפי זמן. תנועה איטית (zoompan) על חלק מהשוטים."""
import glob, json, math, os, shutil, subprocess, sys
import numpy as np
from PIL import ImageFont

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shoot_common import cfg, S, WORK as ROOT, FONTS, OUT, DRIVE_READY as DRIVE, MUSIC, LUT_DIR, takes_dir, transcripts_dir, load_shoot_config  # noqa: E402
_C = load_shoot_config()
REELS, CLIPS, CROPS = _C.REELS, _C.CLIPS, _C.CROPS
FPS = 25
TITLE_Y = 850         # ראש פס הכותרת: הכותרת מסתיימת מעל שורת הכתוביות (שירדה ל-65% מהגובה)
# גודל הכתוביות (גודל פונט של libass, ב-1080x1920, HeeboYT-ExtraBold): הערך שנמדד בכיול מול סרטון דוגמה שאושר
# (צירוף של 3 מילים קצרות ברוחב כ-595px). קבוע ולא מחושב: כשמשפט הכיול הוחלף במשפט אחר הגודל קפץ ל-124 (כ-14% יותר).
# לשינוי לצילום מסוים: CAPTION_SIZE = <מספר> ב-reels_config.py של הצילום.
CAPTION_SIZE = int(getattr(_C, "CAPTION_SIZE", 108))
SEND_MAX_MB = float(cfg("shoot_day.send_max_mb", 58))   # גודל היעד של עותק השליחה (שלב send)
PY =[sys.executable, "-I"]


def run(cmd, cwd=None, show=2):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print((r.stdout or "")[-1500:], (r.stderr or "")[-3000:])
        raise SystemExit("נכשל: " + " ".join(str(c) for c in cmd[:4]))
    lines = [ln for ln in (r.stdout or "").strip().splitlines() if ln.strip()]
    for ln in lines[-show:] if show else []:
        print("   ", ln)
    return r.stdout


def ff(args, cwd=None):
    return run(["ffmpeg", "-nostdin", "-v", "error", "-y"] + args, cwd=cwd, show=0)


def clip_paths(clip):
    c2, off = CLIPS[clip]
    f1 = [p for p in glob.glob(os.path.join(takes_dir(), "**", clip + "*.MP4"), recursive=True) if "נפסלו" not in p][0]
    f2 = [p for p in glob.glob(os.path.join(takes_dir(), "**", c2 + ".MP4"), recursive=True) if "נפסלו" not in p][0]
    return f1, f2, off


def clip_transcript(clip):
    return json.load(open(glob.glob(os.path.join(transcripts_dir(), clip, "*.fixed.json"))[0], encoding="utf-8"))


def snapgap(words, t):
    """מזיז זמן לאמצע הרווח הקרוב בין שתי מילים."""
    best = t
    bd = 9e9
    for a, b in zip(words, words[1:]):
        m = (a["end"] + b["start"]) / 2
        if abs(m - t) < bd:
            bd, best = abs(m - t), m
    return best


def piece_words(p):
    """המילים של מקטע (בזמני הקליפ), אחרי snap של הגבולות; מסמן drop לפי טווחי ההסרה."""
    d = clip_transcript(p["clip"])
    ws = d["words"]
    for w in ws:                                   # retime: תיקון זמני מילים שהתמלול הצמיד להתחלה שגויה (לפי תמלול נפרד של הקטע)
        if w["id"] in p.get("retime", {}):
            w["start"], w["end"] = p["retime"][w["id"]]
    a = snapgap(ws, p["a"]) if p["a"] > ws[0]["start"] and not p.get("a_exact") else max(0.0, p["a"])
    b = snapgap(ws, p["b"]) if p["b"] < ws[-1]["end"] else p["b"]
    keep = [dict(w) for w in ws if a <= w["start"] < b]
    for w in keep:
        w["drop"] = None
        for i, (d0, d1) in enumerate(p.get("drops", [])):
            if d0 <= w["start"] < d1:
                w["drop"] = i
    return a, b, keep, d


def stage_plan(key):
    R = REELS[key]
    for pid, p in R["pieces"].items():
        a, b, ws, _ = piece_words(p)
        print(f"== מקטע {pid}: {p['clip']} {a:.2f}-{b:.2f}")
        out, cur = [], None
        for w in ws:
            if w["drop"] != cur:
                cur = w["drop"]
                out.append(f"\n   {'[-- יורד: ' if cur is not None else '[נשאר] '}")
                if cur is not None and p.get("inserts", {}).get(cur):
                    out.append(f"(במקומו מקטע {p['inserts'][cur]}) ")
            out.append(w["text"] + " ")
        print("".join(out))
        print(f"   מילה ראשונה {ws[0]['start']:.2f}, אחרונה נגמרת {ws[-1]['end']:.2f}")


def panels_filter(clip, w=1080, h=1920):
    c = dict(CROPS["default"]); c.update(CROPS.get(clip, {}))
    sc = f"scale={w}:{h}:in_range=full:out_range=full:flags=lanczos,format=gbrp16le"
    bal = "colorbalance=rm=0.03:gm=-0.015:bm=-0.01"
    return (f"[0:v]crop={c['front']},{sc},lut3d=cam1.cube[a];"
            f"[1:v]split[s1][s2];[s1]crop={c['side']},{sc},lut3d=cam2.cube,{bal}[b];"
            f"[s2]crop={c['close']},{sc},lut3d=cam2.cube,{bal}[c];[a][b][c]hstack=inputs=3,format=yuv420p[v]")


def ensure_luts(wd):
    for n in ("cam1.cube", "cam2.cube"):
        if not os.path.exists(os.path.join(wd, n)):
            shutil.copy(os.path.join(LUT_DIR, n), os.path.join(wd, n))


def stage_frames(key):
    R = REELS[key]
    wd = os.path.join(ROOT, key); os.makedirs(wd, exist_ok=True); ensure_luts(wd)
    for pid, p in R["pieces"].items():
        f1, f2, off = clip_paths(p["clip"])
        for i, t in enumerate([p["a"] + 8, (p["a"] + p["b"]) / 2]):
            ff(["-ss", f"{t:.3f}", "-i", f1, "-ss", f"{t - off:.3f}", "-i", f2, "-filter_complex", panels_filter(p["clip"], 360, 640),
                "-map", "[v]", "-frames:v", "1", "-update", "1", f"frames_{pid}{i}.jpg"], cwd=wd)
    print("פריימים:", wd)


def stage_build(key):
    R = REELS[key]
    wd = os.path.join(ROOT, key); os.makedirs(wd, exist_ok=True); ensure_luts(wd)
    pids = list(R["pieces"])
    for pid, p in R["pieces"].items():
        a, b, ws, src = piece_words(p)
        f1, f2, off = clip_paths(p["clip"])
        a0 = max(0.0, a - 0.3); dur = b - a0 + (1.6 if p.get("tail") else 0.3)
        raw = f"{pid}_raw.mov"
        print(f"== {key}/{pid}: פאנלים {a0:.2f} +{dur:.1f}s")
        ff(["-ss", f"{a0:.3f}", "-t", f"{dur:.3f}", "-i", f1, "-ss", f"{a0 - off:.3f}", "-t", f"{dur:.3f}", "-i", f2,
            "-filter_complex", panels_filter(p["clip"]), "-map", "[v]", "-map", "0:a:0", "-c:v", "h264_nvenc", "-preset", "p6",
            "-rc", "vbr", "-cq", "15", "-b:v", "0", "-r", str(FPS), "-c:a", "pcm_s16le", "-ar", "48000", raw], cwd=wd)
        words = [{"id": w["id"], "text": w["text"], "start": round(w["start"] - a0, 3), "end": round(w["end"] - a0, 3)} for w in ws]
        dropmap = {w["id"]: w["drop"] for w in ws if w["drop"] is not None}
        segs = []
        for sg in src["segments"]:
            inn = [w for w in ws if sg["start"] - 0.01 <= w["start"] < sg["end"] + 0.01]
            if inn:
                segs.append({"start": round(inn[0]["start"] - a0, 3), "end": round(inn[-1]["end"] - a0, 3), "text": " ".join(w["text"] for w in inn)})
        tj = {"source": raw, "duration": round(dur, 3), "model": src.get("model", ""), "segments": segs, "words": words}
        json.dump(tj, open(os.path.join(wd, f"{pid}_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        json.dump(dropmap, open(os.path.join(wd, f"{pid}_drops.json"), "w", encoding="utf-8"))
        cur = f"{pid}_raw.json"
        if R.get("fixes"):
            open(os.path.join(wd, "fixes.txt"), "w", encoding="utf-8").write("\n".join(R["fixes"]) + "\n")
            run(PY + [os.path.join(S, "apply_fixes.py"), cur, "fixes.txt", "--out", f"{pid}_fix.json"], cwd=wd, show=1)
            cur = f"{pid}_fix.json"
            # apply_fixes נותן למילים שהוחלפו מזהים חדשים: ממספרים מחדש ומסמנים את ההסרות לפי זמן, לא לפי מזהה
            fj = json.load(open(os.path.join(wd, cur), encoding="utf-8"))
            dropmap = {}
            for i, w in enumerate(fj["words"]):
                w["id"] = f"w{i + 1}"
                for di, (d0, d1) in enumerate(p.get("drops", [])):
                    if d0 <= w["start"] + a0 < d1:
                        dropmap[w["id"]] = di
            json.dump(fj, open(os.path.join(wd, cur), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            json.dump(dropmap, open(os.path.join(wd, f"{pid}_drops.json"), "w", encoding="utf-8"))
        run(PY + [os.path.join(S, "trim_ends.py"), raw, cur, f"{pid}_trim.mp4", "--snap"], cwd=wd, show=1)
        if p.get("tail"):
            tr = json.load(open(os.path.join(wd, f"{pid}_trim.transcript.json"), encoding="utf-8"))["trim"]
            end = min(tr["end"] + 0.85, dur - 0.05)
            run(PY + [os.path.join(S, "trim_ends.py"), raw, cur, f"{pid}_trim.mp4", "--start", f"{tr['start']:.3f}", "--end", f"{end:.3f}"], cwd=wd, show=1)
        run(PY + [os.path.join(S, "tighten.py"), f"{pid}_trim.mp4", f"{pid}_trim.transcript.json", f"{pid}_tight.mp4",
                  "--pause-min", "0.6", "--pause-max", "0.3"], cwd=wd, show=1)
        run(PY + [os.path.join(S, "audio_clean.py"), f"{pid}_tight.mp4", f"{pid}_clean.mp4", "--auto"], cwd=wd, show=3)
        shutil.copy(os.path.join(wd, f"{pid}_tight.transcript.json"), os.path.join(wd, f"{pid}_clean.transcript.json"))
        run(PY + [os.path.join(S, "align_words.py"), f"{pid}_clean.mp4", f"{pid}_clean.transcript.json"], cwd=wd, show=1)
        for junk in (raw, f"{pid}_trim.mp4", f"{pid}_tight.mp4"):
            try:
                os.remove(os.path.join(wd, junk))
            except OSError:
                pass
    print("build הסתיים:", key, pids)


# ---------- הרכבה ----------
def load_audio(path, sr=16000):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def quiet_point(aud, lo, hi, sr=16000):
    """הנקודה השקטה ביותר בטווח (חלון 60ms)."""
    lo, hi = max(0.0, lo), max(lo + 0.06, hi)
    best, bt = 9e9, (lo + hi) / 2
    t = lo
    while t + 0.06 <= hi + 1e-6:
        seg = aud[int(t * sr):int((t + 0.06) * sr)]
        if len(seg):
            r = float(np.sqrt((seg ** 2).mean()))
            if r < best:
                best, bt = r, t + 0.03
        t += 0.01
    return bt


def fr(t):
    """מספר הפריים הראשון שזמנו >= t."""
    return int(math.ceil(t * FPS - 1e-6))


def nframes(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=nb_frames", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return int(o.strip().split(",")[0])


def build_timeline(key, wd):
    R = REELS[key]
    P = {}
    for pid in R["pieces"]:
        tj = json.load(open(os.path.join(wd, f"{pid}_clean.transcript.aligned.json"), encoding="utf-8"))
        P[pid] = {"t": tj, "drops": json.load(open(os.path.join(wd, f"{pid}_drops.json"), encoding="utf-8")),
                  "aud": load_audio(os.path.join(wd, f"{pid}_clean.mp4")), "n": nframes(os.path.join(wd, f"{pid}_clean.mp4"))}

    def ranges(pid):
        """טווחי פריימים שנשארים במקטע + מה מוכנס אחרי כל טווח."""
        X = P[pid]; ws = X["t"]["words"]; out = []; f0 = 0; i = 0
        ins = R["pieces"][pid].get("inserts", {})
        while i < len(ws):
            if ws[i]["id"] in X["drops"]:
                j = i
                while j < len(ws) and ws[j]["id"] in X["drops"]:
                    j += 1
                c0 = quiet_point(X["aud"], ws[i - 1]["end"] - 0.02, ws[i]["start"] + 0.05) if i else 0.0
                c1 = quiet_point(X["aud"], ws[j - 1]["end"] - 0.02, ws[j]["start"] + 0.05) if j < len(ws) else X["n"] / FPS
                out.append((pid, f0, fr(c0), ins.get(X["drops"][ws[i]["id"]])))
                f0 = fr(c1); i = j
            else:
                i += 1
        out.append((pid, f0, X["n"], None))
        return out

    segs = []
    main = list(R["pieces"])[0]
    for pid, f0, f1, ins in ranges(main):
        segs.append((pid, f0, f1))
        if ins:
            segs.extend((q, a, b) for q, a, b, _ in ranges(ins))
    words, cuts, seams, sents, off = [], [], [], [], 0
    for pid, f0, f1 in segs:
        X = P[pid]; t0, t1 = f0 / FPS, f1 / FPS; sh = off / FPS - t0
        if off:
            seams.append(round(off / FPS - 0.02, 3))
        for w in X["t"]["words"]:
            if w["id"] not in X["drops"] and t0 - 0.02 <= w["start"] < t1:
                words.append({"id": f"{pid}{w['id']}", "text": w["text"], "start": round(w["start"] + sh, 3), "end": round(min(w["end"], t1) + sh, 3)})
        cuts += [round(c + sh, 3) for c in X["t"].get("cuts", []) if t0 < c < t1]
        off += f1 - f0
    total = off
    # משפטים מחדש (לפי פיסוק) בשביל הכתוביות והבדיקות
    cur = []
    for w in words:
        cur.append(w)
        if w["text"].rstrip("\"'״׳").endswith((".", "?", "!")):
            sents.append(cur); cur = []
    if cur:
        sents.append(cur)
    segments = [{"start": s[0]["start"], "end": s[-1]["end"], "text": " ".join(w["text"] for w in s)} for s in sents]
    tj = {"source": "cut.mp4", "duration": round(total / FPS, 3), "segments": segments, "words": words,
          "cuts": sorted(set(cuts + seams)), "seams": seams, "aligned": True}
    return segs, tj, total


def find_phrase(words, anchor, nwords):
    def norm(s):
        return s.strip(".,?!:;\"'״׳-")
    toks = [norm(x) for x in anchor.split()]
    for i in range(len(words) - len(toks) + 1):
        if all(norm(words[i + k]["text"]).endswith(toks[k]) if k == 0 else norm(words[i + k]["text"]) == toks[k] for k in range(len(toks))):
            j = min(len(words) - 1, i + nwords - 1)
            return words[i]["start"], words[j]["end"]
    raise SystemExit("לא נמצא משפט המפתח בתמלול: " + anchor)


def plan_angles(tj, total_t, title_end, keyzone):
    words, cuts, seams = tj["words"], tj["cuts"], tj["seams"]
    cands = []
    for a, b in zip(words, words[1:]):
        txt = a["text"].rstrip("\"'״׳")
        gap = b["start"] - a["end"]
        strong = txt.endswith((".", "?", "!"))
        if not (strong or (txt.endswith(",") and gap >= 0.2)):
            continue
        inc = [c for c in cuts if a["end"] - 0.12 <= c <= b["start"] + 0.12]
        t = inc[0] if inc else (math.floor(((a["end"] + b["start"]) / 2) * FPS) + 0.5) / FPS
        if keyzone and keyzone[0] - 0.3 <= t <= keyzone[1] + 0.2:
            continue
        cands.append((round(t, 3), bool(inc), strong))
    sw, t, ang = [], 0.0, "F"
    while True:
        lo, hi, tg = (6.0, 11.5, 8.5) if ang == "F" else (3.5, 7.5, 5.0)
        if not sw:
            lo = max(lo, title_end + 0.4)
        # תפר של הסרה חייב ליפול על החלפת זווית; לא מחליפים זווית פחות מ-3 שניות לפני תפר כזה (שלא ייצא שוט של 2 שניות)
        forced = [s for s in seams if t + 1.5 < s <= t + hi + 3]
        pick = None
        if forced:
            pick = forced[0]
        else:
            limit = total_t - (8.0 if ang == "F" else 3.2)
            for extra in (0, 3, 6):
                opts = [c for c in cands if t + lo <= c[0] <= t + hi + extra and c[0] <= limit
                        and not any(c[0] < s <= c[0] + 3 for s in seams)]
                if opts:
                    pick = min(opts, key=lambda c: abs(c[0] - (t + tg)) - (1.0 if c[1] else 0) - (0.8 if c[2] else 0))[0]
                    break
        if pick is None:
            break
        sw.append(pick); t = pick; ang = "S" if ang == "F" else "F"
    if ang == "S":
        back = [c[0] for c in cands if t + 2.5 <= c[0] <= total_t - 2.5]
        if back:
            sw.append(back[-1] if back[-1] - t <= 8 else back[0])
        else:
            last = sw.pop()
            if last in seams:
                # תפר הסרה קרוב לסוף: כדי שלא יישאר קפיצה באותה זווית, עוברים לצד כמה שניות לפני התפר וחוזרים לחזית בתפר
                prev = sw[-1] if sw else 0.0
                pre = [c[0] for c in cands if prev + 4 <= c[0] <= last - 3 and c[0] >= title_end + 0.4]
                if pre:
                    sw += [min(pre, key=lambda c: abs(c - (last - 5))), last]
    edges = [0.0] + sw + [total_t]
    shots = []
    for i in range(len(edges) - 1):
        shots.append({"t0": edges[i], "t1": edges[i + 1], "ang": "F" if i % 2 == 0 else "S"})
    return shots


LINKERS = {"של", "את", "על", "אל", "עם", "כי", "זה", "מה", "גם", "רק", "לא", "או", "אם", "כל", "הוא", "היא", "הם", "יש", "אז", "אבל"}
CAP_Y = 1245          # מרכז שורת הכתוביות (65% מהגובה), כמו בסרטון הדוגמה
CREAM, WHITE = "&HC8E3EF&", "&HFFFFFF&"


def make_ass(tj, path):
    """כתוביות בסגנון סרטון הדוגמה: שורה אחת של 2-3 מילים, Heebo מודגש בינוני, בלי צהוב ובלי הגדלה.
    הקבוצה נכנסת בדהייה; מילה שעוד לא נאמרה בגוון שמנת, ומילה שנאמרה הופכת ללבן. צל רך, בלי פסיקים ונקודות.
    כל מילה היא אירוע נפרד עם מיקום מחושב (libass לא מסדר נכון עברית עם תגיות באמצע השורה)."""
    # HeeboYT-ExtraBold.ttf = מופע קבוע (משקל 800) של Heebo בשם משפחה "Heebo YT": libass לא בוחר משקל מתוך פונט משתנה
    pf = ImageFont.truetype(os.path.join(FONTS, "HeeboYT-ExtraBold.ttf"), 100)
    asc, desc = pf.getmetrics()
    # גודל הכתוביות קבוע: CAPTION_SIZE (ראו ההערה ליד הקבוע). לא מחשבים אותו ממשפט כיול, כי משפט אחר נותן גודל אחר.
    size = CAPTION_SIZE
    k = size / (asc + desc)

    def wd(s):
        return pf.getlength(s) * k

    def show(t):
        t = t.strip()
        while t and t[-1] in ".,;":
            t = t[:-1]
        return t

    words = [w for w in tj["words"] if show(w["text"])]
    cuts = tj.get("cuts", [])
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        txt = w["text"].rstrip("\"'״׳")
        hard = nxt is None or txt.endswith((".", "?", "!", ":")) or nxt["start"] - w["end"] >= 0.35 \
            or any(w["end"] - 0.05 <= c <= nxt["start"] + 0.05 for c in tj.get("seams", []))
        soft = txt.endswith(",") and len(cur) >= 2
        full = len(cur) >= 3 or (nxt and wd(" ".join(show(x["text"]) for x in cur + [nxt])) > 880)
        if hard or soft or full:
            if not hard and len(cur) >= 2 and show(cur[-1]["text"]) in LINKERS:
                carry = cur.pop(); groups.append(cur); cur = [carry]
            else:
                groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    # מילה בודדת מתמזגת עם הקבוצה הקודמת אם אין ביניהן הפסקה והרוחב מאפשר
    merged = []
    for g in groups:
        if merged and len(g) == 1 and len(merged[-1]) <= 2 and g[0]["start"] - merged[-1][-1]["end"] < 0.3 \
                and not merged[-1][-1]["text"].rstrip("\"'״׳").endswith((".", "?", "!")) \
                and wd(" ".join(show(x["text"]) for x in merged[-1] + g)) <= 880:
            merged[-1] = merged[-1] + g
        else:
            merged.append(g)
    groups = merged

    def ts(t):
        t = max(0.0, t)
        h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Heebo YT,{size},&H00FFFFFF,&H00FFFFFF,&H78000000,&H8C000000,0,0,0,0,100,100,0,0,1,3,2,5,40,40,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    sp = wd(" ")
    for gi, g in enumerate(groups):
        t0 = g[0]["start"] - 0.06
        nxt = groups[gi + 1][0]["start"] - 0.06 if gi + 1 < len(groups) else None
        t1 = g[-1]["end"] + 0.3
        if nxt is not None:
            t1 = nxt if nxt - g[-1]["end"] <= 0.6 else t1
            t1 = min(t1, nxt)
        tx = [show(w["text"]) for w in g]
        ws = [wd(t) for t in tx]
        total = sum(ws) + sp * (len(g) - 1)
        x = 540 + total / 2
        for w, t, ww in zip(g, tx, ws):
            cx = x - ww / 2
            x -= ww + sp
            rel = int(max(0, (w["start"] - t0)) * 1000)
            ev.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},Sub,,0,0,0,,{{\\an5\\pos({cx:.1f},{CAP_Y})\\blur4\\fad(110,0)\\c{CREAM}"
                      f"\\t({rel},{rel + 90},\\c{WHITE})}}‫{t}‬")
    open(path, "w", encoding="utf-8-sig").write(head + "\n".join(ev) + "\n")
    print(f"   כתוביות: {len(groups)} קבוצות, גודל {size}")


def fit_size(lines, size, maxw=950):
    while size > 60:
        f = ImageFont.truetype(os.path.join(FONTS, "Heebo[wght].ttf"), size)
        f.set_variation_by_axes([900])
        if max(f.getlength(ln) for ln in lines) <= maxw:
            return size
        size -= 2
    return size


def stage_cut(key):
    R = REELS[key]
    wd = os.path.join(ROOT, key)
    segs, tj, total = build_timeline(key, wd)
    total_t = total / FPS
    json.dump(tj, open(os.path.join(wd, "final.transcript.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"== {key}: {total_t:.1f}s, {len(segs)} מקטעים, {len(tj['cuts'])} תפרים, תפרי הסרה: {tj['seams']}")
    for s in tj["segments"]:
        print(f"   [{s['start']:6.2f}] {s['text']}")
    # כותרת ומשפט מפתח
    tl = R["title"].split("|")
    tsize = fit_size(tl, 98)
    for d in ("title", "key"):
        shutil.rmtree(os.path.join(wd, d), ignore_errors=True)
    run(PY + [os.path.join(HERE, "title_reveal.py"), "title", R["title"], "--gold", R["gold"], "--size", str(tsize), "--hold", "5.0"], cwd=wd, show=1)
    keyzone, k0 = None, None
    if R.get("key"):
        kl = R["key"].split("|")
        ks, ke = find_phrase(tj["words"], R["key_anchor"], R.get("key_words", sum(len(x.split()) for x in kl)))
        ksize = fit_size(kl, 84 if len(kl) < 3 else 76)
        hold = max(2.8, (ke - ks) + 1.0)
        k0 = max(6.2, ks - 0.43)
        run(PY + [os.path.join(HERE, "title_reveal.py"), "key", R["key"], "--gold", R["key_gold"], "--size", str(ksize), "--hold", f"{hold:.2f}"], cwd=wd, show=1)
        keyzone = (k0, k0 + hold + 0.75)
        ky = TITLE_Y if len(kl) < 3 else TITLE_Y - 80
        print(f"   משפט מפתח: {k0:.2f}-{keyzone[1]:.2f} גודל {ksize}")
    shots = plan_angles(tj, total_t, 5.75, keyzone)
    # גיוון: צד רחב עם תנועה פנימה / צד קרוב / צד רחב / צד קרוב עם תנועה; חזית: תנועה עדינה בכל שוט שני
    cyc = [("W", "in", 0.07), ("C", "out", 0.05), ("W", None, 0), ("C", "in", 0.05)]
    si = fi = 0
    for sh in shots:
        d = sh["t1"] - sh["t0"]
        ovl = (sh["t0"] < 5.9) or (keyzone and sh["t0"] < keyzone[1] and sh["t1"] > keyzone[0])
        if sh["ang"] == "S":
            v, m, amp = cyc[si % len(cyc)]; si += 1
            if ovl and v == "C":
                v, m, amp = "W", "in", 0.06
            sh.update(panel=v, move=m, amp=amp)
        else:
            m = "in" if (fi % 2 == 1 and d >= 5 and not sh["t0"] < 5.9) else None
            fi += 1
            sh.update(panel="F", move=m, amp=0.04 if m else 0)
        print(f"   {sh['t0']:6.2f}-{sh['t1']:6.2f} {sh['panel']} {sh['move'] or ''}")
    json.dump(shots, open(os.path.join(wd, "shots.json"), "w"), indent=1)
    side = sum(s["t1"] - s["t0"] for s in shots if s["ang"] == "S") / total_t
    print(f"   צד {side * 100:.0f}% מהזמן, {len(shots)} שוטים")

    def zexpr(panel):
        terms = []
        for sh in shots:
            if sh["panel"] == panel and sh["move"]:
                A, B = fr(sh["t0"]), fr(sh["t1"])
                p = f"(in-{A})/{max(1, B - A)}"
                terms.append(f"between(in,{A},{B})*{sh['amp']}*({p if sh['move'] == 'in' else '1-' + p})")
        return "1+" + "+".join(terms) if terms else "1"

    def en(panel):
        return "+".join(f"between(t,{sh['t0']:.3f},{sh['t1']:.3f})" for sh in shots if sh["panel"] == panel) or "0"

    inputs, fc, vl, al = [], [], [], []
    pidx = {pid: i for i, pid in enumerate(R["pieces"])}
    for pid in R["pieces"]:
        inputs += ["-i", f"{pid}_clean.mp4"]
    for k, (pid, f0, f1) in enumerate(segs):
        i = pidx[pid]
        fc.append(f"[{i}:v]trim=start={f0 / FPS - 0.02:.3f}:end={f1 / FPS - 0.02:.3f},setpts=PTS-STARTPTS[v{k}]")
        d = (f1 - f0) / FPS
        af = f"[{i}:a]atrim=start={f0 / FPS:.3f}:end={f1 / FPS:.3f},asetpts=PTS-STARTPTS"
        if k:
            af += ",afade=t=in:d=0.008"
        if k < len(segs) - 1:
            af += f",afade=t=out:st={d - 0.008:.3f}:d=0.008"
        fc.append(af + f"[a{k}]")
        vl.append(f"[v{k}]"); al.append(f"[a{k}]")
    n = len(segs)
    fc.append("".join(vl) + f"concat=n={n}:v=1:a=0,split=3[p0][p1][p2]")
    fc.append("".join(al) + f"concat=n={n}:v=0:a=1[a]")
    zp = "scale=2160:3840:flags=bicubic,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.28':d=1:s=1080x1920:fps=25,setsar=1"
    for j, (panel, x) in enumerate((("F", 0), ("W", 1080), ("C", 2160))):
        z = zexpr(panel)
        tail = zp.format(z=z) if z != "1" else "setsar=1"
        fc.append(f"[p{j}]crop=1080:1920:{x}:0,{tail}[q{j}]")
    fc.append(f"[q0][q1]overlay=enable='{en('W')}'[o1]")
    fc.append(f"[o1][q2]overlay=enable='{en('C')}'[o2]")
    ti = len(R["pieces"])
    inputs += ["-framerate", "25", "-i", "title/%04d.png"]
    last = "[o2]"
    fc.append(f"{last}[{ti}:v]overlay=0:{TITLE_Y}:eof_action=pass[t1]"); last = "[t1]"
    if R.get("key"):
        inputs += ["-framerate", "25", "-i", "key/%04d.png"]
        fc.append(f"[{ti + 1}:v]setpts=PTS+{k0:.3f}/TB[k]")
        fc.append(f"{last}[k]overlay=0:{ky}:eof_action=pass[t2]"); last = "[t2]"
    fc.append(f"{last}fade=t=out:st={total_t - 0.45:.3f}:d=0.45[v]")
    open(os.path.join(wd, "fc.txt"), "w", encoding="utf-8").write(";\n".join(fc))
    ff(inputs + ["-/filter_complex", "fc.txt", "-map", "[v]", "-map", "[a]", "-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr",
                 "-cq", "16", "-b:v", "0", "-r", "25", "-c:a", "aac", "-b:a", "256k", "cut.mp4"], cwd=wd)
    make_ass(tj, os.path.join(wd, "final.ass"))
    run(PY + [os.path.join(S, "render.py"), "cut.mp4", "final.mp4", "--ass", "final.ass", "--music", os.path.join(MUSIC, R["music"]),
              "--below-voice", str(R.get("below", 16)), "--normalize"], cwd=wd, show=1)
    r = subprocess.run(PY + [os.path.join(S, "verify_output.py"), "final.mp4", "--sheet", "--faces", "--transcript", "final.transcript.json", "--tight"],
                       cwd=wd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("\n".join(ln for ln in r.stdout.splitlines() if not ln.startswith("[ WARN")))
    ff(["-i", "final.mp4", "-vf", "scale=720:1280", "-c:v", "libx264", "-preset", "slow", "-b:v", str(int(min(1400, 13.2 * 8000 / total_t - 128))) + "k",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "preview.mp4"], cwd=wd)
    name = R["name"]
    for dst in (OUT, DRIVE):
        os.makedirs(dst, exist_ok=True)
        shutil.copy(os.path.join(wd, "final.mp4"), os.path.join(dst, name + ".mp4"))
    shutil.copy(os.path.join(wd, "final.sheet.jpg"), os.path.join(OUT, "דף-פריימים-" + key + ".jpg"))
    print("נמסר:", os.path.join(OUT, name + ".mp4"))


def make_send_copy(src, dst, max_mb=None):
    """עותק Full HD לשליחה (וואטסאפ דרך קישור, מייל): אותה רזולוציה עד 1080 בצד הקצר, בקצב סיביות שמחושב כך שהקובץ לא יעבור
    את max_mb. תקרה של 9 מגה-ביט: מעבר לזה אין רווח נראה ב-Full HD. סרטון ארוך מקבל קצב נמוך יותר, לא רזולוציה נמוכה יותר.
    שליחה ישירה של קובץ גדול נדחית בשרתי וואטסאפ רבים (גוף בקשה מעל כ-50MB), ולכן שולחים את העותק הזה לפי כתובת (send_url.ps1)."""
    max_mb = float(max_mb or SEND_MAX_MB)
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "json", src], show=0)
    info = json.loads(out)
    w, h = int(info["streams"][0]["width"]), int(info["streams"][0]["height"])
    dur = float(info["format"]["duration"])
    kb = int(min(9000, max_mb * 8000 / dur - 200))      # קצב הווידאו בקילו-ביט: גודל היעד פחות השמע (192k) ומרווח קטן
    if kb < 800:
        raise SystemExit(f"הסרטון ארוך מדי ({dur:.0f} שניות) לעותק Full HD של עד {max_mb:.0f}MB (יוצא {kb}k). להגדיל את --max-mb או לפצל.")
    # מקטינים רק אם המקור גדול מ-Full HD; חידוד קל אחרי הקטנה של צילום אנכי
    if w > h:
        vf = "scale=1920:1080:flags=lanczos" if h > 1080 else "null"
    else:
        vf = "scale=1080:1920:flags=lanczos,unsharp=5:5:0.5:5:5:0" if w > 1080 else "null"
    ff(["-i", src, "-vf", vf, "-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-b:v", f"{kb}k", "-maxrate", f"{int(kb * 1.4)}k",
        "-bufsize", f"{kb * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", dst])
    mb = os.path.getsize(dst) / 1e6
    print(f"עותק לשליחה: {os.path.basename(dst)}  {mb:.1f}MB (יעד עד {max_mb:.0f}MB, וידאו {kb}k)")
    if mb > max_mb * 1.05:
        print("   אזהרה: הקובץ יצא גדול מהיעד; להריץ שוב עם --max-mb קטן יותר")
    return dst


def stage_send(key, max_mb=None):
    """עותק Full HD עד גודל יעד מתוך final.mp4 של הרילס: <תיקיית העבודה>\\<מפתח>\\send-fullhd.mp4. לא שולח כלום."""
    wd = os.path.join(ROOT, key)
    src = os.path.join(wd, "final.mp4")
    if not os.path.isfile(src):
        raise SystemExit(f"אין final.mp4 בתיקיית העבודה של {key}: קודם מריצים את השלב cut")
    make_send_copy(src, os.path.join(wd, "send-fullhd.mp4"), max_mb)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); sys.exit(0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2)
    key, stage = sys.argv[1], sys.argv[2]
    mx = float(sys.argv[sys.argv.index("--max-mb") + 1]) if "--max-mb" in sys.argv else None
    for st in (["build", "cut"] if stage == "all" else [stage]):
        if st == "send":
            stage_send(key, mx)
        else:
            {"plan": stage_plan, "frames": stage_frames, "build": stage_build, "cut": stage_cut}[st](key)
