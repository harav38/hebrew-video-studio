# -*- coding: utf-8 -*-
"""join_takes.py <join.json> [--measure] [--no-final]
מחבר כמה קטעים מטייקים שונים (מצלמה אחת) לסרטון אחד "בלי שירגישו": גרסה נקייה לתקשורת, או מאסטר ל-prep_single.py.
הכללים שהתקבלו (ומה שנדחה):
  * חותכים רק בשקט שבין משפטים. לא חיתוך חד: מעבר רך (dissolve) קצר, ברירת מחדל 8 פריימים.
  * אותו קנה מידה לכל הסרטון (zoom, ברירת מחדל 1.06). זום פנימה/החוצה במעבר כדי להסתיר קפיצה נדחה.
  * לכל קטע היסט חיתוך (shift) כך שהפנים באותו מקום משני צידי המעבר. --measure מודד את הפנים (YuNet) ומציע היסטים.
  * כשהמצלמה זזה בין הטייקים הרקע עדיין קופץ מעט: אי אפשר להעלים לגמרי.
  * לא מאיצים דיבור; מקצרים בחיתוך. חזרה על אותו מסר בין שני טייקים יורדת.
קובץ ההגדרות (ראו examples/join.example.json), נתיבים יחסיים לתיקיית הקובץ:
  {"fps": 30, "out_w": 1920, "out_h": 1080, "zoom": 1.06, "dissolve_frames": 8, "tonemap": "hlg" | null,
   "out": "joined", "lufs": -14, "crf": 14,
   "segs": [{"file": "take1.mov", "from": 18, "to": 839, "shift": [-30, -24]}, ...]}     (from/to בפריימים, to לא כולל)
פלט: <out>.mov (ProRes 422 HQ, ביניים) + <out>.mp4 (x264, loudnorm דו-שלבי). --no-final = רק קובץ הביניים.
tonemap "hlg" = אייפון/מצלמה ב-HLG (arib-std-b67) ל-Rec.709 עם mobius (נבחר מהשוואה כטבעי ביותר); דורש ffmpeg עם zscale."""
import subprocess, sys, os, json, re, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="חיבור טייקים עם מעבר רך ויישור פנים")
ap.add_argument("spec"); ap.add_argument("--measure", action="store_true", help="רק למדוד פנים ולהציע היסטים, בלי לרנדר")
ap.add_argument("--no-final", action="store_true")
A = ap.parse_args()
J = sb.load_json(A.spec)
BASE = os.path.dirname(os.path.abspath(A.spec))
rp = lambda p: p if os.path.isabs(p) else os.path.join(BASE, p)
FPS = int(J.get("fps", 25)); D = int(J.get("dissolve_frames", 8)); Hh = D // 2
Z = float(J.get("zoom", 1.06)); OW, OH = int(J.get("out_w", 1920)), int(J.get("out_h", 1080))
SEGS = J["segs"]; n = len(SEGS)
TM = {"hlg": "zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,", None: "", "": ""}[J.get("tonemap")]
ev = lambda v: int(v // 2 * 2)


def measure():
    import numpy as np, cv2
    cs = []
    for s in SEGS:
        f = rp(s["file"]); sw, sh = sb.size(f); dw = 960; dh = ev(dw * sh / sw); k = sw / float(dw)
        det = cv2.FaceDetectorYN.create(sb.yunet(), "", (dw, dh), 0.6, 0.3, 500)
        pts = []
        for fr in np.linspace(s["from"], s["to"] - 1, 7):
            raw = subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.3f" % (fr / FPS), "-i", f, "-frames:v", "1", "-vf", "scale=%d:%d" % (dw, dh), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                                 capture_output=True).stdout
            if len(raw) != dw * dh * 3:
                continue
            _, faces = det.detect(np.frombuffer(raw, np.uint8).reshape(dh, dw, 3))
            if faces is not None:
                b = max(faces, key=lambda r: r[2] * r[3]); pts.append(((b[0] + b[2] / 2) * k, (b[1] + b[3] / 2) * k, b[3] * k))
        if not pts:
            sys.exit("לא זוהו פנים ב-" + s["file"])
        cs.append(np.median(np.array(pts), axis=0))
    cs = np.array(cs); mean = cs.mean(axis=0)
    sw, sh = sb.size(rp(SEGS[0]["file"])); cw, ch = ev(sw / Z), ev(sh / Z); mx, my = (sw - cw) // 2, (sh - ch) // 2
    print("מרווח ההיסט בזום %.2f: עד %d פיקסלים לרוחב, %d לגובה" % (Z, mx, my))
    for s, c in zip(SEGS, cs):
        dx, dy = int(round(c[0] - mean[0])), int(round(c[1] - mean[1]))
        flag = "  !! חורג מהמרווח: מגדילים את zoom" if abs(dx) > mx or abs(dy) > my else ""
        print("%-24s פנים (%.0f, %.0f) גובה %.0f  ->  \"shift\": [%d, %d]%s" % (s["file"], c[0], c[1], c[2], max(-mx, min(mx, dx)), max(-my, min(my, dy)), flag))
    if cs[:, 2].max() / cs[:, 2].min() > 1.12:
        print("!! גודל הפנים שונה ביותר מ-12% בין הקטעים: המרחק מהמצלמה השתנה, והמעבר יורגש גם אחרי יישור")


def build():
    ins, fc, acat, ext = [], [], "", []
    for i, s in enumerate(SEGS):
        f = rp(s["file"]); sw, sh = sb.size(f)
        cw, ch = ev(sw / Z), ev(sh / Z); x0, y0 = (sw - cw) // 2, (sh - ch) // 2
        dx, dy = s.get("shift", [0, 0])
        cx, cy = max(0, min(sw - cw, x0 + dx)), max(0, min(sh - ch, y0 + dy))
        a, b = int(s["from"]), int(s["to"])
        ins += ["-i", f]
        va = a - (Hh if i > 0 else 0); vb = b + (Hh if i < n - 1 else 0)      # ידית של חצי מעבר מכל צד
        ext.append(vb - va)
        fc.append("[%d:v]fps=%d,trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,%sformat=yuv422p10le,crop=%d:%d:%d:%d,scale=%d:%d:flags=lanczos,setsar=1,settb=1/%d[v%d]"
                  % (i, FPS, va, vb, TM, cw, ch, cx, cy, OW, OH, FPS, i))
        d = (b - a) / FPS
        fc.append("[%d:a]atrim=start=%.4f:end=%.4f,asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.02,afade=t=out:st=%.4f:d=0.02[a%d]"
                  % (i, a / FPS, b / FPS, d - 0.02, i))
        acat += "[a%d]" % i
    cur, length = "[v0]", ext[0]
    for i in range(1, n):
        off = length - D
        fc.append("%s[v%d]xfade=transition=fade:duration=%.5f:offset=%.5f[x%d]" % (cur, i, D / FPS, off / FPS, i))
        cur, length = "[x%d]" % i, length + ext[i] - D
    fc.append(cur + "format=yuv422p10le[v]")
    fc.append(acat + "concat=n=%d:v=0:a=1[a]" % n)
    mid = rp(J.get("out", "joined") + ".mov")
    sb.run([sb.FFMPEG, "-v", "error", "-y"] + ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
            "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "pcm_s24le", mid])
    joins = [sum(s["to"] - s["from"] for s in SEGS[:k]) / FPS for k in range(1, n)]
    print("joined: %s · פריימים %d (צפוי %d) · חיבורים בשניות: %s" % (mid, sb.frames(mid), length, [round(j, 3) for j in joins]))
    if A.no_final:
        return
    # קידוד סופי: loudnorm דו-שלבי, x264 איטי
    AF = "highpass=f=80,loudnorm=I=%g:TP=-2:LRA=11" % float(J.get("lufs", -14))
    r = sb.run([sb.FFMPEG, "-hide_banner", "-nostats", "-i", mid, "-vn", "-af", AF + ":print_format=json", "-f", "null", "-"])
    m = json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S).group(0))
    AF2 = AF + ":measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true" % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"])
    out = rp(J.get("out", "joined") + ".mp4")
    # בלי in_color_matrix=bt709 פריים ProRes מתפרש כ-bt601 והצבעים יוצאים ורדרדים
    sb.run([sb.FFMPEG, "-v", "error", "-y", "-i", mid, "-vf", "scale=in_color_matrix=bt709:out_color_matrix=bt709,format=yuv420p", "-af", AF2 + ",aresample=48000",
            "-c:v", "libx264", "-preset", "slow", "-crf", str(J.get("crf", 14)), "-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", out])
    print("final: %s  %.1f MB" % (out, os.path.getsize(out) / 1e6))


measure() if A.measure else build()
