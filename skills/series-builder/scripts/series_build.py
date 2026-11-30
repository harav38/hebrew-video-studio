# -*- coding: utf-8 -*-
"""בונה פרק בסדרה מקובץ הגדרות (<work>/ep/<key>/config.json + fixes.txt), על בסיס ההגדרות של הסדרה (<work>/series.json).
שלבים:  prep  -> חלון התמלול של הטייק, תיקונים, הפסקות, הסרות, תוכנית מקטעים וזוויות (plan.json)
        audio -> קול מהודק ומנורמל (voice.wav) + יישור מילים + data.js/data.json לגרפיקה + captions.txt
        video -> מקטעים משתי הזוויות + פתיח קפוא מטושטש -> base.mp4
        mix   -> פסקול עם מוזיקה במעטפת עוצמה (mix.wav)
        final -> הרכבת שכבת הגרפיקה (אחרי gfx/cap_series.js) -> מאסטר + עותק צפייה Full HD
        clean -> גרסה נקייה לתקשורת: בלי פתיח, כתוביות, גרפיקה ומוזיקה (אופציונלי, אחרי video ו-audio)
שימוש: python -I series_build.py <ep dir | key> <stage> [stage...] [--work <dir>] [--fonts <dir>]
כל שדות ההגדרות: examples/CONFIG-FIELDS.md."""
import sys, os, json, subprocess, math, re, glob, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="בניית פרק בסדרה: prep audio video mix final [clean]")
ap.add_argument("ep", help="תיקיית הפרק או מפתח הפרק")
ap.add_argument("stages", nargs="+", choices=["prep", "audio", "video", "mix", "final", "clean"])
ap.add_argument("--work", help="תיקיית העבודה (ברירת מחדל: SERIES_WORK, או שתי רמות מעל תיקיית הפרק)")
ap.add_argument("--fonts", help="תיקיית פונטים נוספת (נבדקת לפני fonts/ של הפלאגין)")
A = ap.parse_args()

WORK = sb.work_dir(A.work, A.ep if os.path.isdir(A.ep) else None)
ep = sb.ep_dir(WORK, A.ep)
S, C = sb.load_ep(WORK, ep)
P = lambda *a: os.path.join(ep, *a)
FF, FP = sb.FFMPEG, sb.FFPROBE

FPS = int(C.get("fps", S.get("fps", 25)))
F = 1.0 / FPS
SR = 48000
OP = float(C.get("op", 4.2))
T0, T1 = float(C["t0"]), float(C["t1"])
W, H = int(C.get("out_w", 3840)), int(C.get("out_h", 2160))
# הפסקה של pmin ומעלה מתקצרת ל-k_after + k_before
PMIN, K_AFTER, K_BEFORE = float(C.get("pmin", 1.0)), float(C.get("k_after", 0.26)), float(C.get("k_before", 0.34))
ANY = bool(C.get("gfx_any_angle"))                 # רילס: הגרפיקה במרכז, מותרת בשתי הזוויות
LUT = C.get("lut", S.get("lut"))
FRONT = C.get("front", S.get("front", "cam2"))      # איזו מצלמה היא החזיתית (F). השנייה היא זווית הצד (S). לבדוק בפריים, לא להניח
SIDE = "cam1" if FRONT == "cam2" else "cam2"


def run(cmd, cwd=None, check=True):
    return sb.run(cmd, cwd=cwd or WORK, check=check)


def cam(ang):
    """(קובץ, היסט בשניות על שעון cam1) של המצלמה שמצלמת את הזווית."""
    name = FRONT if ang == "F" else SIDE
    if not C.get(name):
        name = "cam1"
    return sb.wp(WORK, C[name]), (float(C.get("cam2_off", 0.0)) if name == "cam2" else 0.0)


def grid(t):                      # הצמדה לרשת הפריימים, יחסית לתחילת הטייק
    return round(round(t * FPS) / FPS, 6)


def strip_p(s):
    return re.sub(r"[.,:;!?\"'״׳\-]", "", s)


def crops():
    """חיתוכים לכל זווית: [רגיל, קרוב]. מההגדרות, ואם אין: כל הפריים ביחס הפלט, והקרוב = 92% ממנו."""
    cr = C.get("crops") or S.get("crops")
    if cr:
        return {k: [tuple(v) for v in vs] for k, vs in cr.items()}
    out = {}
    for ang in ("F", "S"):
        try:
            sw, sh = sb.size(cam(ang)[0])
        except BaseException:
            continue
        cw = min(sw, int(sh * W / H)); ch = int(cw * H / W)
        ev = lambda v: int(v // 2 * 2)
        full = (ev(cw), ev(ch), ev((sw - cw) / 2), ev((sh - ch) / 2))
        tw, th = ev(cw * 0.92), ev(ch * 0.92)
        out[ang] = [full, (tw, th, ev((sw - tw) / 2), ev((sh - th) * 0.4))]
    return out


# ------------------------------------------------------------------ prep
def prep():
    sys.path.insert(0, sb.PIPE)
    try:
        import audiowave as aw
    except BaseException as e:
        sys.exit("לא נטען audiowave מהצינור (%s). בודקים שקובץ ההגדרות של video-pipeline קיים." % e)
    voice_src = sb.wp(WORK, C.get("lapel") or C["cam1"])
    zero = float(C.get("lapel_zero", 0.0)) if C.get("lapel") else 0.0
    tr = C.get("transcript") or os.path.join("tr", os.path.splitext(os.path.basename(voice_src))[0] + ".transcript.json")
    src = sb.load_json(sb.wp(WORK, tr))
    z = zero + T0                                         # הזמן בקובץ הקול של תחילת הטייק
    inside = lambda a, b: -0.05 <= a - z and b - z <= (T1 - T0) + 0.05
    words = [dict(id="w%d" % i, text=sb.wtext(w), start=round(w["start"] - z, 3), end=round(w["end"] - z, 3), prob=w.get("prob", 1))
             for i, w in enumerate(w for w in src["words"] if inside(w["start"], w["end"]))]
    segs = [dict(start=round(s["start"] - z, 3), end=round(s["end"] - z, 3), text=s["text"]) for s in src.get("segments", []) if inside(s["start"], s["end"])]
    if not words:
        sys.exit("אין מילים בחלון t0-t1. בודקים את lapel_zero, t0, t1 ואת קובץ התמלול " + tr)
    sb.save_json(dict(source=C.get("lapel") or C["cam1"], duration=round(T1 - T0, 3), model=src.get("model"), segments=segs, words=words), P("take.json"))
    if not os.path.exists(P("fixes.txt")):
        open(P("fixes.txt"), "w", encoding="utf-8").write("")
    run([sys.executable, "-I", sb.need_pipeline("apply_fixes.py"), P("take.json"), P("fixes.txt"), "--out", P("take.fixed.json")])
    # קול גולמי של הטייק
    run([FF, "-v", "error", "-y", "-ss", "%.4f" % z, "-t", "%.4f" % (T1 - T0), "-i", voice_src, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-c:a", "pcm_f32le", P("voice_raw.wav")])
    _, _, db, th, ps = aw.analyze(P("voice_raw.wav"), min_pause=0.3)
    fixed = [w for w in sb.load_json(P("take.fixed.json"))["words"] if w["text"]]
    first, last = fixed[0]["start"], fixed[-1]["end"]
    rem = []
    for a, b in ps:
        if b - a >= PMIN and a > first and b < last:
            s, e = grid(a + K_AFTER), grid(b - K_BEFORE)
            if e - s >= 3 * F:
                rem.append([s, e])

    # הסרות יזומות (התחלה כפולה, משפט שהדובר חזר עליו): טווחים על שעון cam1, מוצמדים להפסקות שסביבם
    def pause_at(t):
        best = None
        for a, b in ps:
            if a - 0.05 <= t <= b + 0.05:
                return a, b
            d = min(abs(a - t), abs(b - t))
            if best is None or d < best[0]:
                best = (d, a, b)
        if best is None:
            sys.exit("לא נמצאו הפסקות בקול; אי אפשר להצמיד הסרה יזומה")
        return best[1], best[2]

    drops = []
    for da, dbb in C.get("drops", []):
        pa, pb = pause_at(da - T0), pause_at(dbb - T0)
        s, e = grid(pa[0] + K_AFTER), grid(pb[1] - K_BEFORE)
        drops.append([s, e, pa[0] - 0.02, pb[0] + 0.05])      # טווח החיתוך + טווח המילים שיורדות (לפי גבולות הדיבור)
        rem = [r for r in rem if r[1] <= s or r[0] >= e]
        rem.append([s, e])
    rem.sort()
    if drops:
        allw = sb.load_json(P("take.fixed.json"))
        nd = 0
        for w in allw["words"]:
            if w["text"] and any(lo <= w["start"] < hi for s, e, lo, hi in drops):
                w["text"] = ""; nd += 1
        sb.save_json(allw, P("take.fixed.json"))
        fixed = [w for w in allw["words"] if w["text"]]
        print("  הסרות יזומות: %d טווחים, %d מילים ירדו מהתמלול: %s" % (len(drops), nd, drops))
    total = grid(T1 - T0)
    angles, angles_abs = C.get("angles", "auto"), C.get("angles_abs", True)
    if not C.get("cam2"):
        angles, angles_abs = [[0, "S" if FRONT == "cam2" else "F"]], False       # מצלמה אחת: זווית אחת, והזום מתחלף בתפרים
    elif angles == "auto":
        angles, angles_abs = auto_angles(fixed, ps, rem, total), False
    # מקטעים שנשארים
    kept, cur = [], 0.0
    for s, e in rem:
        kept.append([cur, s, True]); cur = e          # True = הגבול שאחריו הוא תפר של הידוק
    kept.append([cur, total, False])

    # זוויות: כל מעבר מוצמד לאמצע ההפסקה הקרובה (או לתפר הידוק קרוב)
    def snap_switch(t):
        best = None
        for a, b in ps:
            m = (a + b) / 2
            if best is None or abs(m - t) < abs(best - t):
                best = m
        for s, e in rem:
            if s - 0.6 <= t <= e + 0.6:
                return ("cut", s)
        return ("mid", grid(best if best is not None else t))

    sw = []
    for t, ang in angles:
        if t <= 0:
            sw.append((0.0, ang, "start")); continue
        kind, tt = snap_switch(float(t) - T0 if angles_abs else float(t))
        sw.append((tt, ang, kind))

    def angle_at(t):
        a = sw[0][1]
        for tt, ang, _ in sw:
            if t >= tt - 1e-6:
                a = ang
        return a

    pieces = []
    for a, b, cut_after in kept:
        pts = [a] + [tt for tt, _, kind in sw if kind == "mid" and a + 2 * F < tt < b - 2 * F] + [b]
        for i in range(len(pts) - 1):
            pieces.append(dict(a=pts[i], b=pts[i + 1], jump=(cut_after and i == len(pts) - 2)))
    var, prev_ang = 0, None
    out_t = 0.0
    for i, p in enumerate(pieces):
        p["ang"] = angle_at((p["a"] + p["b"]) / 2)
        if p["ang"] != prev_ang:
            var = 0
        elif i and pieces[i - 1]["jump"]:
            var = 1 - var                               # אותה זווית משני צידי תפר: מחליפים רמת זום כדי להסתיר את הקפיצה
        p["var"] = var; prev_ang = p["ang"]
        p["n"] = int(round((p["b"] - p["a"]) * FPS)); p["out"] = round(out_t, 4)
        out_t += p["n"] * F
    plan = dict(op=OP, fps=FPS, speech=round(out_t, 4), dur=round(OP + out_t, 4), removals=rem, pieces=pieces,
                removed=round(sum(e - s for s, e in rem), 2), snr=th.get("snr"))
    sb.save_json(plan, P("plan.json"))
    print("prep: מילים %d · הוסרו %d הפסקות, %.1f שניות · מקטעים %d · משך סופי %.1f שניות (פתיח %.1f) · יחס דיבור/רעש %s dB" % (
        len(fixed), len(rem), plan["removed"], len(pieces), plan["dur"], OP, "%.0f" % th["snr"] if th.get("snr") is not None else "?"))
    for p in pieces:
        print("  %7.2f-%7.2f  %s%d  %s" % (p["a"], p["b"], p["ang"], p["var"], "| תפר" if p["jump"] else ""))


def auto_angles(fixed, ps, rem, total):
    """תוכנית זוויות אוטומטית: חזית f_min שניות ומעלה, צד s_min עד s_max, מעברים רק בהפסקות.
    ציטוטים ומשפטי מפתח תמיד בחזית (בזווית הצד הגרפיקה עלולה לכסות את מה שברקע), אלא אם gfx_any_angle."""
    forced = []
    for q in C.get("quotes", []):
        i = find(fixed, q["anchor"]); n = q.get("n", sum(len(l.split()) for l in q["lines"]))
        forced.append((fixed[i]["start"] - 0.6, fixed[min(i + n - 1, len(fixed) - 1)]["end"] + 1.8))
    for k in C.get("keys", []):
        i = find(fixed, k["anchor"])
        forced.append((fixed[i]["start"] - 0.6, fixed[min(i + k["l2_at"], len(fixed) - 1)]["start"] + k.get("hold", 2.6) + 0.4))
    if ANY:
        forced = []
    forced.append((0.0, float(C.get("open_front", 8.0)))); forced.append((total - float(C.get("end_front", 7.0)), total))
    FMIN, SMIN, SMAX = float(C.get("f_min", 9.0)), float(C.get("s_min", 4.5)), float(C.get("s_max", 6.5))

    def removed_between(a, b):
        return sum(max(0, min(e, b) - max(s, a)) for s, e in rem)

    cands = sorted(set([round((a + b) / 2, 2) for a, b in ps if b - a >= 0.42] + [s for s, e in rem]))

    def free(a, b):
        return all(b <= fa or a >= fb for fa, fb in forced)

    a0 = C.get("first", "F")        # טייק שמצלמת החזית התחילה בו באיחור נפתח בזווית הצד
    if a0 == "S":
        forced = [f for f in forced if f[0] > 0.0]
    out, ang, last = [[0, a0]], a0, 0.0
    for ci, c in enumerate(cands):
        run_len = (c - last) - removed_between(last, c)
        if ang == "F" and run_len >= FMIN:
            nxt = [x for x in cands if (x - c) - removed_between(c, x) >= SMIN]
            if nxt and free(c, nxt[0]):
                out.append([c, "S"]); ang, last = "S", c
        elif ang == "S":
            nc = cands[ci + 1] if ci + 1 < len(cands) else total
            if run_len >= SMIN and (run_len >= SMAX or not free(c, nc)):
                out.append([c, "F"]); ang, last = "F", c
            elif not free(c, nc):
                out.append([c, "F"]); ang, last = "F", c
    return out


def load_plan():
    return sb.load_json(P("plan.json"))


def remap(plan, t):               # זמן בטייק -> זמן בקול המהודק (בלי הפתיח)
    for p in plan["pieces"]:
        if t < p["a"]:
            return p["out"]
        if t <= p["b"]:
            return p["out"] + (t - p["a"])
    return plan["speech"]


# ------------------------------------------------------------------ audio + data
def audio():
    plan = load_plan()
    raw = np.frombuffer(subprocess.run([FF, "-v", "error", "-i", P("voice_raw.wav"), "-f", "f32le", "-"], capture_output=True).stdout, dtype=np.float32).copy()
    fade = int(0.008 * SR); ramp = np.linspace(0, 1, fade, dtype=np.float32)
    parts = []
    for p in plan["pieces"]:
        a = int(round(p["a"] * SR)); n = int(round(p["n"] * F * SR))
        x = raw[a:a + n].copy()
        if len(x) < n:
            x = np.concatenate([x, np.zeros(n - len(x), np.float32)])
        if p["jump"]:
            x[-fade:] *= ramp[::-1]
        parts.append(x)
    for i in range(1, len(parts)):
        if plan["pieces"][i - 1]["jump"]:
            parts[i][:fade] *= ramp
    v = np.concatenate(parts)
    open(P("voice_tight.f32"), "wb").write(v.tobytes())
    run([FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", P("voice_tight.f32"), "-c:a", "pcm_f32le", P("voice_tight.wav")])
    os.remove(P("voice_tight.f32"))
    # נרמול דו-שלבי (ברירת מחדל 14- LUFS)
    lufs = float(C.get("lufs", -14))
    base = "highpass=f=80,loudnorm=I=%g:TP=-1.5:LRA=11" % lufs
    r = run([FF, "-hide_banner", "-nostats", "-i", P("voice_tight.wav"), "-af", base + ":print_format=json", "-f", "null", "-"])
    m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    af = base + ":measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true" % (
        m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"])
    run([FF, "-v", "error", "-y", "-i", P("voice_tight.wav"), "-af", af, "-ar", str(SR), "-c:a", "pcm_s24le", P("voice.wav")])
    print("audio: קול מהודק %.2f שניות · עוצמה לפני %s LUFS" % (len(v) / SR, m["input_i"]))
    # תמלול בזמני הקול המהודק + יישור מילים לגל השמע
    fixed = sb.load_json(P("take.fixed.json"))
    ws = []
    for w in fixed["words"]:
        if not w["text"]:
            continue
        s = remap(plan, w["start"]); e = max(s + 0.05, remap(plan, w["end"]))
        ws.append(dict(id=w["id"], text=w["text"], start=round(s, 3), end=round(e, 3), prob=w.get("prob", 1)))
    sb.save_json(dict(source="voice.wav", duration=plan["speech"], segments=[dict(start=ws[0]["start"], end=ws[-1]["end"], text=" ".join(w["text"] for w in ws))], words=ws), P("tight.json"))
    use = P("tight.json")
    if not C.get("no_align"):
        if os.path.exists(P("tight.aligned.json")):
            os.remove(P("tight.aligned.json"))
        r = run([sys.executable, "-I", sb.need_pipeline("align_words.py"), P("voice.wav"), P("tight.json"), "--out", P("tight.aligned.json")], check=False)
        if r.returncode == 0 and os.path.exists(P("tight.aligned.json")):
            use = P("tight.aligned.json")
        print("  יישור מילים:", "בוצע" if use.endswith("aligned.json") else "נכשל, נשארים עם זמני התמלול: " + r.stderr[-300:])
    data(plan, sb.load_json(use)["words"])


def find(ws, phrase, start=0):
    tk = [strip_p(x) for x in phrase.split()]
    for i in range(start, len(ws) - len(tk) + 1):
        if all(strip_p(ws[i + j]["text"]) == tk[j] for j in range(len(tk))):
            return i
    sys.exit("העוגן לא נמצא בתמלול המתוקן: " + phrase)


def data(plan, ws):
    for w in ws:
        w["s"] = round(w["start"] + OP, 3); w["e2"] = round(w["end"] + OP, 3)
    hide = set()
    side = [OP + p["out"] for p in plan["pieces"] if p["ang"] == "S"]     # תחילת כל מקטע של זווית הצד

    def clampS(s0, e0):            # גרפיקה שנפתחה בחזית נסגרת לפני המעבר לזווית הצד
        if ANY:
            return e0
        for x in side:
            if s0 < x < e0:
                return round(x - 0.04, 3)
        return e0

    quotes = []
    for q in C.get("quotes", []):
        i = find(ws, q["anchor"]); shown = [x for l in q["lines"] for x in l.split()]
        n = q.get("n", len(shown))            # כמה מילים נאמרו בפועל (כשהנוסח הכתוב שונה במספר המילים)
        n = min(n, len(ws) - i)
        k, lines, m = 0, [], len(shown)
        for l in q["lines"]:
            row = []
            for x in l.split():
                j = k if n == m else int(round(k * (n - 1) / float(max(1, m - 1))))
                row.append(dict(t=x, s=ws[i + j]["s"])); k += 1
            lines.append(row)
        quotes.append(dict(src=q.get("src", ""), lines=lines, s=round(ws[i]["s"] - 0.3, 3), se=round(ws[i + n - 1]["e2"] + 0.1, 3),
                           e=clampS(ws[i]["s"], round(ws[i + n - 1]["e2"] + 1.4, 3))))
    keys = []
    for kk in C.get("keys", []):
        i = find(ws, kk["anchor"])
        for o in kk.get("hide", []):
            hide.add(i + o)
        t2 = ws[min(i + kk["l2_at"], len(ws) - 1)]["s"]
        lastw = ws[min(i + max(kk.get("hide", []) + [kk["l2_at"]]), len(ws) - 1)]["e2"]
        keys.append(dict(l1=kk["l1"], l2=kk["l2"], s=ws[i]["s"], t2=t2, e=clampS(ws[i]["s"], round(max(t2 + kk.get("hold", 2.6), lastw + 1.2), 3))))
    # קטעים שבהם הכתוביות מוסתרות (מילים לא ברורות: לא מנחשים על המסך). טווחים בשניות על שעון cam1
    mute = [(remap(plan, a - T0) + OP, remap(plan, b - T0) + OP) for a, b in C.get("mute_captions", [])]
    for i, w in enumerate(ws):
        if any(a <= w["s"] < b for a, b in mute):
            hide.add(i)
    # קבוצות כתוביות: עד cap_words מילים, נשברות בפיסוק ובהפסקה
    NW = int(C.get("cap_words", 3))
    chunks, cur = [], []
    for i, w in enumerate(ws):
        if i in hide:
            if cur: chunks.append(cur); cur = []
            continue
        cur.append(w)
        nxt = ws[i + 1] if i + 1 < len(ws) else None
        if re.search(r"[.,?!:]$", w["text"]) or nxt is None or nxt["s"] - w["e2"] > 0.45:
            chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    merged = []
    for c in chunks:                                   # מילה בודדת מצטרפת לשכנה כשהן צמודות
        if merged and len(c) == 1 and len(merged[-1]) < NW and c[0]["s"] - merged[-1][-1]["e2"] < 0.3 and not re.search(r"[.?!]$", merged[-1][-1]["text"]):
            merged[-1] = merged[-1] + c
        else:
            merged.append(c)
    groups = []
    for c in merged:
        k = int(math.ceil(len(c) / float(NW))); base, extra = divmod(len(c), k); j = 0
        for g in range(k):
            n = base + (1 if g < extra else 0); groups.append(c[j:j + n]); j += n
    G = []
    for gi, g in enumerate(groups):
        nx = groups[gi + 1][0]["s"] if gi + 1 < len(groups) else None
        e = g[-1]["e2"] + 0.4
        if nx is not None:
            e = min(e, nx) if nx - g[-1]["e2"] > 0.25 else nx
        G.append(dict(s=g[0]["s"], e=round(e, 3), w=[dict(t=re.sub(r"[.,:]+$", "", w["text"]), s=w["s"]) for w in g]))
    fonts, notes = sb.resolve_fonts(WORK, S, A.fonts)
    for n in notes:
        print("  פונט:", n)
    stage = C.get("stage", "series")
    intro = dict(S.get("intro") or {}); intro.update(C.get("intro") or {})
    for k in ("bg", "shape_js"):
        if intro.get(k):
            intro[k] = sb.wp(WORK, intro[k])
    D = dict(series=C.get("series", S.get("series", "")), tag=C.get("tag", S.get("tag", "")), name=C.get("name", ""),
             number=int(C.get("number", 0)), badge=C.get("badge", ""), badge_label=C.get("badge_label", S.get("badge_label", "")), badge_icon=bool(C.get("badge_icon")),
             low=bool(C.get("low")), plain=bool(C.get("plain")), op=OP, dur=plan["dur"], fps=FPS, fade_out=float(C.get("fade_out", 0.7)),
             title_end=round(OP + 0.5 + float(C.get("title_hold", 4.6)), 3), groups=G, quotes=quotes, keys=keys,
             stage=stage, vw=int(C.get("vw", 1920)), vh=int(C.get("vh", 1080)), style=C.get("style", "A"), title=C.get("title", []), title_in=float(C.get("title_in", 0.25)),
             theme=dict(S.get("theme") or {}, **(C.get("theme") or {})), intro=intro, fonts=fonts, cap_size=C.get("cap_size", S.get("cap_size")))
    if stage == "reel":
        D["title_end"] = float(C.get("title_end", 4.8))
    open(P("data.js"), "w", encoding="utf-8").write("window.DATA=" + json.dumps(D, ensure_ascii=False) + ";")
    sb.save_json(D, P("data.json"))
    open(P("captions.txt"), "w", encoding="utf-8").write("\n".join("%6.2f  %s" % (g["s"], " ".join(w["t"] for w in g["w"])) for g in G))
    print("data: %d קבוצות כתוביות · %d ציטוטים · %d משפטי מפתח · משך %.2f" % (len(G), len(quotes), len(keys), plan["dur"]))


# ------------------------------------------------------------------ video
def video():
    plan = load_plan(); os.makedirs(P("seg"), exist_ok=True)
    lst = []
    CR = crops()
    SC = sb.load_json(P("side_crops.json")) if os.path.exists(P("side_crops.json")) else {}   # חיתוך צד מותאם לקטע (side_crops.py)
    lut = sb.lut_filter(WORK, LUT)

    def vf(ang, var, idx=None):
        w, h, x, y = SC[str(idx)] if (ang == "S" and str(idx) in SC) else CR[ang][min(var, len(CR[ang]) - 1)]
        return "%scrop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos,setsar=1,format=yuv420p,setpts=N/(%d*TB)" % (lut, w, h, x, y, W, H, FPS)

    # setpts=N/(FPS*TB) + fps_mode passthrough: בלי זה "-frames:v N" מחזיר N-1 פריימים בכל מקטע והתמונה נסחפת מהקול
    enc = ["-an"] + sb.venc("seg", FPS) + ["-fps_mode", "passthrough", "-video_track_timescale", "12800"]
    p0 = plan["pieces"][0]
    src0, off0 = cam(p0["ang"])
    nop = int(round(OP * FPS))
    if nop > 0:
        out = P("seg", "000_open.mp4")
        run([FF, "-v", "error", "-y", "-ss", "%.4f" % (T0 + p0["a"] + off0), "-i", src0, "-frames:v", "1", "-vf", vf(p0["ang"], p0["var"], 0) + ",gblur=sigma=42,eq=brightness=-0.06", P("seg", "open.png")])
        run([FF, "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", P("seg", "open.png"), "-frames:v", str(nop), "-vf", "format=yuv420p,setpts=N/(%d*TB)" % FPS] + enc + [out])
        lst.append(out)
    bad = 0
    for i, p in enumerate(plan["pieces"]):
        src, off = cam(p["ang"])
        out = P("seg", "%03d.mp4" % (i + 1))
        run([FF, "-v", "error", "-y", "-ss", "%.4f" % (T0 + p["a"] + off), "-i", src, "-frames:v", str(p["n"]), "-vf", vf(p["ang"], p["var"], i)] + enc + [out])
        got = sb.frames(out)
        if got != p["n"]:
            bad += 1
            print("  !! מקטע %d: %d פריימים במקום %d" % (i + 1, got, p["n"]), flush=True)
        lst.append(out)
    open(P("seg", "list.txt"), "w", encoding="utf-8").write("".join("file '%s'\n" % os.path.basename(x) for x in lst))
    run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", P("base.mp4")], cwd=P("seg"))
    print("video: base.mp4 פריימים %d (צפוי %d)%s" % (sb.frames(P("base.mp4")), int(round(plan["dur"] * FPS)), " · !! %d מקטעים חסרים פריימים" % bad if bad else ""))


# ------------------------------------------------------------------ mix
def mix():
    plan = load_plan(); dur = plan["dur"]
    music = C.get("music", S.get("music"))
    D = sb.load_json(P("data.json"))
    last = max([g["e"] for g in D["groups"]] + [OP + 1.0])        # סוף הדיבור
    voice = ["-i", P("voice.wav")]
    delay = int(OP * 1000) + int(C.get("voice_delay_ms", 0))
    if not music:
        run([FF, "-v", "error", "-y"] + voice + ["-af", "adelay=%d:all=1,apad=whole_dur=%.3f" % (delay, dur), "-t", "%.3f" % dur, "-ar", str(SR), "-c:a", "pcm_s24le", P("mix.wav")])
        print("mix: בלי מוזיקה"); return
    music = sb.wp(WORK, music)
    hi, lo = float(C.get("music_open", 0.50)), float(C.get("music_under", 0.11))
    a, b = max(0.0, OP - 0.5), OP + 0.9
    # מעטפת: חזק בפתיח, יורד מתחת לדיבור, עולה אחרי המילה האחרונה
    env = ("if(lt(t,%.3f),%.3f,if(lt(t,%.3f),%.3f-(%.3f)*(t-%.3f)/%.3f,if(lt(t,%.3f),%.3f,min(%.3f,%.3f+(t-%.3f)*0.16))))"
           % (a, hi, b, hi, hi - lo, a, b - a, last, lo, hi * 0.8, lo, last))
    # alimiter בלי level=false מנרמל את הכל ל-0dB
    fc = ("[1:a]aloop=loop=-1:size=2e9,atrim=0:%.3f,loudnorm=I=-16:TP=-2:LRA=9,volume='%s':eval=frame,afade=t=in:d=0.25,afade=t=out:st=%.3f:d=1.1[m];"
          "[0:a]adelay=%d:all=1,apad=whole_dur=%.3f[v];[v][m]amix=inputs=2:normalize=0:duration=first,volume=1.4dB,alimiter=limit=0.84:level=false[o]"
          % (dur, env, dur - 1.1, delay, dur))
    run([FF, "-v", "error", "-y"] + voice + ["-i", music, "-filter_complex", fc, "-map", "[o]", "-t", "%.3f" % dur, "-ar", str(SR), "-c:a", "pcm_s24le", P("mix.wav")])
    print("mix: מוזיקה %s · פתיחה %.2f · מתחת לדיבור %.3f" % (os.path.basename(music), hi, lo))


# ------------------------------------------------------------------ final
def final():
    plan = load_plan(); dur = plan["dur"]; sc = C.get("gfx_scale", 2)
    name = C["out_name"]
    # פריימים אטומים נשמרים כ-PNG בלי ערוץ שקיפות; שינוי פורמט באמצע הרצף מפיל פריים בהרכבה. ממירים את כולם ל-RGBA.
    conv = 0
    for f in sorted(glob.glob(P("fr%s" % sc, "*.png"))):
        with open(f, "rb") as fh:
            ct = fh.read(26)[25]
        if ct != 6:
            tmp = f + ".tmp.png"
            run([FF, "-v", "error", "-y", "-i", f, "-pix_fmt", "rgba", tmp]); os.replace(tmp, f); conv += 1
    if conv:
        print("final: %d פריימים הומרו ל-RGBA" % conv)
    master = P(name + ".mp4")
    # reinit_filter 0: הפתיח הקפוא (טווח צבע לא מוגדר) והמצלמה (pc) שונים; בלי זה ההרכבה נבנית מחדש במעבר
    # ומפילה את שכבת הגרפיקה ל-2-4 פריימים (הבזק של הצילום באמצע הפתיח)
    run([FF, "-v", "error", "-y", "-reinit_filter", "0", "-i", P("base.mp4"), "-framerate", str(FPS), "-i", P("fr%s" % sc, "%05d.png"), "-i", P("mix.wav"),
         "-filter_complex", "[1:v]scale=%d:%d:flags=lanczos[g];[0:v][g]overlay=0:0:shortest=1,format=yuv420p[v]" % (W, H), "-map", "[v]", "-map", "2:a"]
        + sb.venc("master", FPS) + ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-t", "%.3f" % dur, master])
    outs = [master]
    if C.get("hd_copy", True):
        hd = P(name + "-FullHD.mp4")
        kb = sb.hd_kbps(dur, float(C.get("hd_target_mb", S.get("hd_target_mb", 58))))
        # עותק צפייה. מאסטר אנכי: חידוד עדין אחרי ההקטנה
        vfh = "scale=1920:1080:flags=lanczos" if W > H else "scale=1080:1920:flags=lanczos,unsharp=5:5:0.5:5:5:0"
        run([FF, "-v", "error", "-y", "-i", master, "-vf", vfh] + sb.venc("hd", FPS, kb) + ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", hd])
        outs.append(hd)
    for f in outs:
        print("final: %s  %.1f MB" % (os.path.basename(f), os.path.getsize(f) / 1e6))


# ------------------------------------------------------------------ clean
def clean():
    """גרסה נקייה לתקשורת: התמונה והקול בלבד, מהמילה הראשונה. בלי פתיח, כתוביות, כותרות, גרפיקה ומוזיקה."""
    plan = load_plan(); sp = plan["speech"]; fo = float(C.get("fade_out", 0.7))
    out = P(C["out_name"] + C.get("clean_suffix", "-clean") + ".mp4")
    run([FF, "-v", "error", "-y", "-ss", "%.4f" % OP, "-i", P("base.mp4"), "-i", P("voice.wav"),
         "-filter_complex", "[0:v]setpts=PTS-STARTPTS,fade=t=out:st=%.3f:d=%.3f,format=yuv420p[v];[1:a]afade=t=out:st=%.3f:d=%.3f[a]" % (sp - fo, fo, sp - fo, fo),
         "-map", "[v]", "-map", "[a]"] + sb.venc("master", FPS) + ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-t", "%.3f" % sp, out])
    print("clean: %s  %.1f MB" % (os.path.basename(out), os.path.getsize(out) / 1e6))


for s in A.stages:
    dict(prep=prep, audio=audio, video=video, mix=mix, final=final, clean=clean)[s]()
