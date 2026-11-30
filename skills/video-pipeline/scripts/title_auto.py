# -*- coding: utf-8 -*-
"""
title_auto.py - כותרת פתיחה שמתמקמת לבד לפי הדובר. שני המצבים הם אפשרות כבויה כברירת מחדל:

  behind : "כותרת מאחורי הדובר". הכותרת הגדולה נצרבת על הרקע, והדובר (ראש וכתפיים, כולל כיסוי ראש, זקן או בגד בהיר) נשאר לפניה. הרעיון מוכר מעריכת
           רילסים; הקוד כאן נכתב מאפס על הכלים של הצינור. מתאים רק לכותרת של 2-3 מילים. מה שקורה:
             1. קוראים את השניות הראשונות של הסרטון, אחרי אותו חיתוך 9:16 שהרינדור ישתמש בו (--vf).
             2. מודל MODNet (חינמי, Apache-2.0, רץ על המעבד, כעשירית שנייה לפריים) מסמן בכל פריים איפה האדם. המסכה מוחלקת בזמן.
             3. מוצאים את קצה הראש, ובוחרים גודל פונט שממלא את הרוחב ונכנס בין קצה המסך לראש, עם חפיפה של 30% מאחורי הראש.
             4. נכתבים שלושה קבצים: <base>.behind.ass (הכותרת, באנימציה של title_fx), <base>.behind-mask.mkv (המסכה), <base>.behind.json.
           render.py --behind <base> מרכיב: רקע + כותרת + האדם מעל. captions.py נקרא בלי --title.
           אם אין מקום מעל הראש (כותרת ארוכה, ראש צמוד לקצה): קוד יציאה 3, ומשתמשים בכותרת הרגילה (pop).
           מה שנמדד: ברילס שנחתך מצילום רוחב יש מקום מעל הראש רק לעיתים רחוקות (1 מתוך 6 כותרות של 3 מילים), וכשיש,
           הכותרת רק מעט גדולה מהרגילה והאפקט חלש. מתאים יותר לצילום אנכי עם מרווח מעל הראש (לא נבדק).
           מודלים שנוסו ונפסלו למסכה: u2net_human_seg ו-PP-HumanSeg (סימנו את המיקרופון במקום את האדם).
  place  : לכותרת הרגילה (pop). מזהה את הפנים (YuNet) בשניות הראשונות ומחזיר --title-bottom ו---title-pop-size כך שהכותרת
           לא תכסה את הפנים, וכותרת קצרה תגדל (עד פי 1.3). מדפיס את הדגלים להעברה ל-captions.py.

שימוש:
  python title_auto.py behind in.mp4 --title "כותרת *לדוגמה*" --out-base reel2 [--vf "crop=..."] [--dur 5]
  python title_auto.py place  in.mp4 --title "..." [--vf "crop=..."]
לא נוגע באפיק הסרטון היומי. המודל: paths.modnet_model בהגדרות, ובלי ערך: <paths.tools_dir>\\models\\modnet\\modnet.onnx
(MODNet, Apache-2.0, כ-25MB; לא מצורף לחבילה, מורידים פעם אחת מ-huggingface.co/Xenova/modnet, הקובץ onnx/model.onnx).
"""
import os, sys, argparse, subprocess, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa: F401,F403
import numpy as np
import title_fx

MODNET = cfg("paths.modnet_model", tool_path("models", "modnet", "modnet.onnx"))   # מודל הפרדת האדם (רק למצב behind)
YUNET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_detection_yunet_2023mar.onnx")
TOP_SAFE = 0.055      # הכותרת לא עולה מעל 5.5% מהגובה (ממשק הרילס)
OVERLAP = 0.30        # כמה מגובה השורה התחתונה מוסתר מאחורי הראש
MIN_SIZE = 0.058      # גודל פונט מינימלי (חלק מהגובה); קטן מזה = אין טעם, חוזרים ל-pop
MAX_SIZE = 0.125
MAX_WIDTH = 0.83      # רוחב הכותרת המקסימלי (כמו side_margin=90 ב-title_fx)


def frames(inp, vf, W, H, seconds, pix="rgb24"):
    """מחזיר (fps כמחרוזת, גנרטור של פריימים) אחרי הפילטר vf ובגודל W x H."""
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", inp],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    fps = (r.stdout.strip().split(",")[0] or "30/1")
    chain = ",".join(x for x in [vf, f"scale={W}:{H}:flags=bicubic", "setsar=1"] if x)
    p = subprocess.Popen([FFMPEG, "-v", "error", "-nostdin", "-t", f"{seconds:.3f}", "-i", inp, "-an", "-vf", chain, "-pix_fmt", pix, "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    n = W * H * (3 if pix != "gray" else 1)

    def gen():
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(H, W, -1)
        p.wait()
    return fps, gen()


def cmd_behind(a):
    import onnxruntime as ort
    if not os.path.exists(MODNET):
        raise SystemExit(f"חסר המודל {MODNET} (MODNet, Apache-2.0). מורידים את onnx/model.onnx מ-huggingface.co/Xenova/modnet, "
                         "שומרים בשם modnet.onnx בנתיב הזה, או ממלאים את paths.modnet_model בקובץ ההגדרות.")
    W, H = a.w, a.h
    T = a.t0 + a.dur + 0.5
    so = ort.SessionOptions(); so.log_severity_level = 3
    sess = ort.InferenceSession(MODNET, sess_options=so, providers=["CPUExecutionProvider"]); iname = sess.get_inputs()[0].name
    s = 512 / max(H, W); nh, nw = max(32, int(H * s) // 32 * 32), max(32, int(W * s) // 32 * 32)
    mw, mh = W // 2 // 2 * 2, H // 2 // 2 * 2   # המסכה נשמרת בחצי רזולוציה; ההגדלה ברינדור מרככת את הקצה
    fps, gen = frames(a.inp, a.vf, W, H, T)
    mask_path = a.out_base + ".behind-mask.mkv"
    enc = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{mw}x{mh}", "-r", fps, "-i", "-",
                            "-c:v", "ffv1", "-pix_fmt", "gray", os.path.abspath(mask_path)], stdin=subprocess.PIPE)
    import cv2
    prev, tops, n = None, [], 0
    for fr in gen:
        x = cv2.resize(fr, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32)
        x = (x / 255.0 - 0.5) / 0.5
        m = sess.run(None, {iname: x.transpose(2, 0, 1)[None]})[0][0, 0]
        m = cv2.resize(m, (mw, mh), interpolation=cv2.INTER_LINEAR)
        if prev is not None:   # החלקה בזמן: בלי זה קצה הדמות מרצד מפריים לפריים
            m = 0.6 * m + 0.4 * prev
        prev = m
        # חיזוק הקצה: ערכים חלשים (דליפה לרקע) יורדים, גוף האדם נשאר מלא
        out = np.clip((m - 0.25) / 0.5, 0, 1)
        enc.stdin.write((out * 255).astype(np.uint8).tobytes())
        rows = (out > 0.5).sum(axis=1)
        hit = np.nonzero(rows > 0.04 * mw)[0]
        if len(hit):
            tops.append(hit[0] / mh)
        n += 1
    enc.stdin.close(); enc.wait()
    if n == 0 or len(tops) < n * 0.6:
        print(f"כותרת מאחורי הדובר: לא זוהה אדם ברוב הפריימים ({len(tops)}/{n}). להשתמש בכותרת הרגילה.")
        sys.exit(3)
    head_top = float(np.median(tops)); head_hi = float(np.percentile(tops, 10))
    one, two = title_fx.measure(a.title, FONTS_DIR)   # רוחב לכל פיקסל של גודל פונט
    room = (head_top - TOP_SAFE) * H

    def fit(n_lines, wpp):
        by_w = MAX_WIDTH * W / max(1e-6, wpp)
        by_h = room / (n_lines * 1.08 - OVERLAP)
        return min(by_w, by_h, MAX_SIZE * H)

    s1, s2 = fit(1, one), fit(2, two)
    n_words = len([w for w in a.title.split() if w])
    lines, size = (1, s1)
    if n_words >= 2 and s2 > s1 * 1.15:   # שתי שורות רק אם זה נותן כותרת גדולה משמעותית
        lines, size = 2, s2
    size = int(size)
    if size < MIN_SIZE * H:
        print(f"כותרת מאחורי הדובר: אין מספיק מקום מעל הראש (קצה הראש ב-{head_top * 100:.0f}% מהגובה, גודל אפשרי {size}px, "
              f"מינימום {int(MIN_SIZE * H)}px). להשתמש בכותרת הרגילה.")
        sys.exit(3)
    bottom = head_top * H + OVERLAP * size
    style, ev = title_fx.title_events(a.title, W, H, FONTS_DIR, size=size, bottom_frac=bottom / H, t0=a.t0, dur=a.dur,
                                      style_name="TitleBehind", bar=False, n_lines=lines, side_margin=int(W * (1 - MAX_WIDTH) / 2) - 4)
    hdr = ("[Script Info]\nScriptType: v4.00+\n" + f"PlayResX: {W}\nPlayResY: {H}\n" + "WrapStyle: 0\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
           "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n" + style +
           "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    with open(a.out_base + ".behind.ass", "w", encoding="utf-8-sig") as f:
        f.write(hdr + "\n".join(ev) + "\n")
    info = {"title": a.title, "size": size, "lines": lines, "head_top": round(head_top, 4), "head_top_highest": round(head_hi, 4),
            "bottom": round(bottom / H, 4), "top": round((bottom - lines * 1.08 * size) / H, 4), "until": round(a.t0 + a.dur + 0.1, 2),
            "frames": n, "fps": fps, "w": W, "h": H, "mask": os.path.basename(mask_path), "ass": os.path.basename(a.out_base + ".behind.ass")}
    save_json(info, a.out_base + ".behind.json")
    print(f"כותרת מאחורי הדובר: גודל {size}px ({size / H * 100:.1f}% מהגובה, הרגילה 6.2%), {lines} שורות, קצה הראש ב-{head_top * 100:.0f}% מהגובה, "
          f"הכותרת בין {info['top'] * 100:.0f}% ל-{info['bottom'] * 100:.0f}%, {n} פריימים → {a.out_base}.behind.json")
    print(f"הרינדור: render.py ... --behind {a.out_base}   (ו-captions.py בלי --title)")


def cmd_place(a):
    import cv2
    W, H = a.w, a.h
    fps, gen = frames(a.inp, a.vf, W, H, a.t0 + a.dur, pix="bgr24")
    det = cv2.FaceDetectorYN.create(YUNET, "", (W, H), 0.7, 0.3, 500)
    boxes, k = [], 0
    for fr in gen:
        if k % 6 == 0:
            _, faces = det.detect(np.ascontiguousarray(fr))
            if faces is not None and len(faces):
                f = max(faces, key=lambda r: r[2] * r[3])
                if f[3] >= 0.06 * H:
                    boxes.append((f[1], f[1] + f[3]))
        k += 1
    base = int(H * 0.062); one, two = title_fx.measure(a.title, FONTS_DIR)
    max_w = W - 180
    # גודל לפי אורך: כותרת קצרה (שורה אחת צרה מ-70% מהרוחב) גדלה עד פי 1.3; כותרת של 3 שורות קטנה עד שנכנסת בשתיים
    size = base
    if one * base < 0.70 * max_w:
        size = int(min(base * 1.3, 0.80 * max_w / max(1e-6, one)))
    elif one * base > 2 * max_w * 0.92 and two * base > max_w:
        size = int(max(base * 0.8, max_w * 0.98 / two))
    n_lines = 1 if one * size <= max_w else (2 if two * size <= max_w else 3)
    block = n_lines * int(size * 1.08)
    bottom, note = 0.60, "ברירת המחדל"
    if boxes:
        face_bottom = float(np.percentile([b[1] for b in boxes], 90))   # קצה הפנים התחתון (מתחתיו יש רק צוואר ובגד, מותר לכסות)
        need_top = face_bottom + 0.012 * H
        if 0.60 * H - block < need_top:
            bottom = min(0.66, (need_top + block) / H)   # לא יורדים מתחת ל-66%: שם הכתוביות
            note = f"הורדה כדי לא לכסות את הפנים (סנטר ב-{face_bottom / H * 100:.0f}%)"
            if bottom * H - block < need_top:
                shrink = max(0.8, (bottom * H - need_top) / block)
                size = int(size * shrink); note += f", הקטנה ל-{size}px"
    else:
        note = "לא זוהו פנים, ברירת המחדל"
    print(f"מיקום כותרת: {n_lines} שורות, גודל {size}px (ברירת המחדל {base}px), תחתית ב-{bottom * 100:.0f}% ({note})")
    print(f"--title-bottom {bottom:.3f} --title-pop-size {size}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("mode", choices=["behind", "place"]); ap.add_argument("inp")
    ap.add_argument("--title", required=True); ap.add_argument("--vf", default="", help="אותו פילטר חיתוך שהרינדור מקבל (הפלט של face_crop.py --expr-only)")
    ap.add_argument("--out-base", default=None, help="behind: בסיס שמות הקבצים (למשל reel2)")
    ap.add_argument("--w", type=int, default=1080); ap.add_argument("--h", type=int, default=1920)
    ap.add_argument("--t0", type=float, default=0.35); ap.add_argument("--dur", type=float, default=5.0)
    a = ap.parse_args()
    if a.mode == "behind":
        a.out_base = a.out_base or os.path.splitext(a.inp)[0]
        cmd_behind(a)
    else:
        cmd_place(a)
