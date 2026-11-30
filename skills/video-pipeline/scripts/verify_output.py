# -*- coding: utf-8 -*-
"""בקרת איכות מספרית של סרטון מוכן, לפני מסירה (לפי quality_gate/verify_cut של editonny).
שימוש: python verify_output.py final.mp4 [--sheet] [--faces] [--tight] [--json] [--transcript t.json] [--no-sheet-open]
בדיקות (PASS/FAIL/הערה):
  משך     ערוץ שמע מול וידאו (עד 0.12 שניות הפרש; סף של 0.05 היה מחמיר מדי, כי ריפוד מקודד ה-AAC מוסיף 40-90ms בקצה ולא נשמע), ושהקובץ נפתח
  עוצמה   LUFS משולב מול -14 (סטייה עד 1.5 LU), true peak עד -1.0 dBTP (נמדד גם ב-loudnorm, כי ebur128 מעגל)
  קליפינג דגימות מעל 0.999 (יותר מ-2 = דגל)
  שחור    blackdetect: קטע שחור מ-0.1 שניות (חוץ מ-0.1 הראשונות)
  תמונה   פריים זר בודד (שונה משני שכניו הדומים) = FAIL; הבזק של פריים בודד וקפיאה של 3 שניות ומעלה = הערה
  אוויר מת שקט של 0.7 שניות ומעלה באמצע הסרטון (הערה; עם --tight גם שקט של 0.25 ומעלה, אחרי הידוק)
  תפרים   עם --transcript שיש בו cuts (מ-tighten.py): קליק בתפר (קפיצת דגימה חריגה ב-±10ms) ודיבור צמוד לתפר
  פנים    עם --faces: YuNet על 8 פריימים; דגל אם פס הכתוביות (27% מהתחתית) או הכותרת (12% מלמעלה) נופלים על עיניים-פה
  דף פריימים  עם --sheet: 12 פריימים (ו-2 סביב כל תפר) עם מלבן האזור הבטוח באדום → <final>.sheet.jpg, לפתוח ולהסתכל
קוד יציאה 0 = PASS, 1 = FAIL. deliver.py מריץ את זה לפני העתקה לדרייב (אלא אם --no-verify)."""
import os, sys, re, argparse, json, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from common import *
import numpy as np
import audiowave as aw

ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("--sheet", action="store_true"); ap.add_argument("--faces", action="store_true")
ap.add_argument("--tight", action="store_true", help="אחרי הידוק: גם שקט ≥0.25 נחשב הערה"); ap.add_argument("--json", action="store_true")
ap.add_argument("--transcript", help="תמלול התוצר (עם cuts מ-tighten) לבדיקת תפרים"); ap.add_argument("--lufs", type=float, default=-14)
ap.add_argument("--caption-band", type=float, default=0.27, help="מרכז פס הכתוביות, חלק מהגובה מהתחתית"); ap.add_argument("--title-band", type=float, default=0.12)
a = ap.parse_args()
inp = os.path.abspath(a.inp)
checks = []  # (name, status, detail)  status: PASS / FAIL / NOTE


def add(name, ok, detail, note=False):
    checks.append((name, "NOTE" if note else ("PASS" if ok else "FAIL"), detail))


# --- משך וזרמים
r = run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", inp])
pi = json.loads(r.stdout)
vs = [s for s in pi["streams"] if s["codec_type"] == "video" and s.get("disposition", {}).get("attached_pic", 0) == 0]
as_ = [s for s in pi["streams"] if s["codec_type"] == "audio"]
if not vs or not as_:
    add("זרמים", False, f"וידאו: {len(vs)}, שמע: {len(as_)}")
    print("\n".join(f"{s} · {n}: {d}" for n, s, d in checks)); raise SystemExit(1)
v, au = vs[0], as_[0]
vdur = float(v.get("duration") or pi["format"]["duration"]); adur = float(au.get("duration") or pi["format"]["duration"])
W, H = int(v["width"]), int(v["height"])
n, d = v["r_frame_rate"].split("/"); fps = float(n) / float(d or 1)
add("משך", abs(vdur - adur) <= 0.12, f"וידאו {vdur:.2f}s, שמע {adur:.2f}s, {W}x{H}, {fps:.3g} fps, {v.get('codec_name')}/{au.get('codec_name')}")

# --- עוצמה ושיאים
L = aw.measure_loudness(inp)
tp = max(L["input_tp"], L["tp_ebur"])
add("עוצמה", abs(L["input_i"] - a.lufs) <= 1.5, f"{L['input_i']:.1f} LUFS (יעד {a.lufs}), LRA {L['lra_ebur']:.1f}")
add("true peak", tp <= -1.0, f"{tp:.2f} dBTP (מותר עד -1.0)")
audio, sr = aw.load_mono(inp)
over = int((np.abs(audio) > 0.999).sum())
# קליפינג אמיתי = הרבה דגימות בתקרה *וגם* true peak גבוה. כמה עשרות דגימות בפיצוץ אחד (פ' נפיצה) עם TP של -1.3 הן הערה, לא כישלון
if over > 50 and tp >= -0.5:
    add("קליפינג", False, f"{over} דגימות מעל 0.999")
else:
    add("קליפינג", True, f"{over} דגימות מעל 0.999" + (" (רגעי, לא מפריע)" if over > 2 else ""), note=over > 2)

# --- שחור
r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", inp, "-vf", "scale=180:-2,blackdetect=d=0.08:pic_th=0.97:pix_th=0.10", "-an", "-f", "null", "-"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
blacks = [(float(m.group(1)), float(m.group(2))) for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]
bad_black = [(s, e) for s, e in blacks if e - s >= 0.1 and e > 0.1]
add("פריימים שחורים", not bad_black, ("אין" if not bad_black else ", ".join(f"{s:.1f}-{e:.1f}" for s, e in bad_black[:5])))

# --- תמונה: פריים זר, הבזק, קפיאה (רעיון הבדיקה מ-audit.py של Kinetic Film; הקוד כאן נכתב מאפס וכויל על כ-20 סרטונים)
# שינוי ממוצע בין פריימים בגווני אפור ברוחב 240 (136 באנכי). פריים זר = שונה משני שכניו בעוד שהשכנים כמעט זהים זה לזה
# (שארית מקטע אחר בתפר) → FAIL. הבזק = פריים בודד בהיר ב-25 ומעלה משני שכניו → הערה. קפיאה = 3 שניות ומעלה של תמונה זהה → הערה בלבד,
# כי מקור השיעורים עצמו קופא עד 5 שניות (מצלמה סטטית ודחיסה חזקה), ולכן קפיאה לבדה לא מוכיחה תקלה.
fw = 240 if W >= H else 136; fh = int(round(fw * H / W / 2)) * 2
pv = subprocess.Popen([FFMPEG, "-v", "error", "-nostdin", "-i", inp, "-an", "-vf", f"scale={fw}:{fh}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
win, lums, strays, flashes, freezes = [], [], [], [], []
k, run, d_prev = 0, 0, 0.0
while True:
    b = pv.stdout.read(fw * fh)
    if len(b) < fw * fh:
        break
    f = np.frombuffer(b, np.uint8).astype(np.float32); win = (win + [f])[-3:]; lums.append(float(f.mean()))
    if len(win) >= 2:
        d_cur = float(np.abs(win[-1] - win[-2]).mean())
        if len(win) == 3 and d_prev > 8 and d_cur > 8 and float(np.abs(win[2] - win[0]).mean()) < min(2.0, 0.15 * min(d_prev, d_cur)):
            strays.append((k - 1) / fps)
        if d_cur < 0.05:
            run += 1
        else:
            if run / fps >= 3.0:
                freezes.append(((k - run - 1) / fps, (k - 1) / fps))
            run = 0
        d_prev = d_cur
    k += 1
pv.wait()
if run / fps >= 3.0:
    freezes.append(((k - run - 1) / fps, (k - 1) / fps))
flashes = [i / fps for i in range(1, len(lums) - 1) if lums[i] - max(lums[i - 1], lums[i + 1]) > 25]
add("פריים זר", not strays, ("אין" if not strays else f"{len(strays)}: " + ", ".join(f"{t_:.2f}s" for t_ in strays[:6])))
add("הבזק", not flashes, ("אין" if not flashes else f"{len(flashes)}: " + ", ".join(f"{t_:.2f}s" for t_ in flashes[:6]) + " (לבדוק בעין, אולי מכוון)"), note=bool(flashes))
add("קפיאה ≥3s", not freezes, ("אין" if not freezes else ", ".join(f"{s:.1f}-{e:.1f}" for s, e in freezes[:5]) + " (לבדוק בעין; במקור סטטי זה תקין)"), note=bool(freezes))

# --- אוויר מת ושקט
db = aw.envelope_db(audio, sr); th = aw.thresholds(db)
dead = [(s, e) for s, e in aw.pauses(db, th["thr"], aw.HOP, 0.7) if s > 0.05 and e < vdur - 0.05]
add("אוויר מת ≥0.7s", not dead, ("אין" if not dead else f"{len(dead)}: " + ", ".join(f"{s:.1f}" for s, e in dead[:6])), note=True)
if a.tight:
    rest = [(s, e) for s, e in aw.pauses(db, th["thr"], aw.HOP, 0.25) if s > 0.05 and e < vdur - 0.05]
    add("שקט ≥0.25s (אחרי הידוק)", not rest, ("אין" if not rest else f"{len(rest)}: " + ", ".join(f"{s:.1f}" for s, e in rest[:8])), note=True)

# --- תפרים
cuts = []
if a.transcript and os.path.exists(a.transcript):
    cuts = load_json(a.transcript).get("cuts", [])
    clicks, touching = [], []
    for c in cuts:
        i = int(c * sr); w = int(0.010 * sr); big = int(0.300 * sr)
        if i - big < 0 or i + big >= len(audio):
            continue
        d_near = np.abs(np.diff(audio[i - w:i + w])).max()
        d_ref = np.sqrt((np.diff(audio[i - big:i + big]) ** 2).mean()) + 1e-6
        if d_near / d_ref > 12 and d_near > 0.02:
            clicks.append(c)
        k = int(c / aw.HOP)
        if db[max(0, k - 4):k + 4].max() >= max(th["loud"] - 20, -50, th["floor"] + 15) and db[max(0, k - 4):k + 4].min() >= th["thr"]:
            touching.append(c)
    add("קליקים בתפרים", not clicks, (f"{len(cuts)} תפרים, אין" if not clicks else ", ".join(f"{c:.2f}" for c in clicks[:6])))
    add("תפר בתוך דיבור", not touching, ("אין" if not touching else ", ".join(f"{c:.2f}" for c in touching[:6])))

# --- פנים מול כתוביות/כותרת
if a.faces:
    import cv2
    MODEL = os.path.join(os.path.dirname(__file__), "face_detection_yunet_2023mar.onnx")
    cap = cv2.VideoCapture(inp); det = cv2.FaceDetectorYN.create(MODEL, "", (W, H), 0.7, 0.3, 500)
    cap_band = (H * (1 - a.caption_band) - H * 0.045, H * (1 - a.caption_band) + H * 0.045)
    ttl_band = (H * a.title_band - H * 0.03, H * a.title_band + H * 0.03)
    hits, found = [], 0
    for k in range(8):
        tt = vdur * (k + 0.5) / 8
        cap.set(cv2.CAP_PROP_POS_MSEC, tt * 1000); ok, fr = cap.read()
        if not ok:
            continue
        _, faces = det.detect(fr)
        if faces is None or not len(faces):
            continue
        f = max(faces, key=lambda r_: r_[2] * r_[3])
        if f[3] < 0.06 * H:
            continue
        found += 1
        # ליבה: עיניים עד פה ≈ 20%-80% מגובה התיבה
        core0, core1 = f[1] + 0.2 * f[3], f[1] + 0.8 * f[3]
        if core1 > cap_band[0] and core0 < cap_band[1]:
            hits.append((tt, "כתוביות"))
        if core1 > ttl_band[0] and core0 < ttl_band[1]:
            hits.append((tt, "כותרת"))
    cap.release()
    if not found:
        add("פנים", True, "לא זוהו פנים ב-8 פריימים (לא הוכחה שהמיקום בטוח)", note=True)
    else:
        add("פנים מול טקסט", not hits, (f"{found} פריימים עם פנים, הטקסט לא על הפנים" if not hits else "; ".join(f"{t_:.1f}s: {w}" for t_, w in hits[:6])))

# --- דף פריימים
sheet = None
if a.sheet:
    from PIL import Image, ImageDraw
    times = [vdur * (k + 0.5) / 12 for k in range(12)]
    for c in cuts[:10]:
        times += [max(0, c - 2 / fps), min(vdur - 0.01, c + 2 / fps)]
    times = sorted(set(round(t_, 3) for t_ in times))
    tw = 320; th_ = int(tw * H / W); cols = 6; rows = (len(times) + cols - 1) // cols
    sheet_img = Image.new("RGB", (cols * tw, rows * th_), (20, 20, 20))
    tmp = os.path.splitext(inp)[0] + ".sheet-frame.png"
    for k, t_ in enumerate(times):
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{t_:.3f}", "-i", inp, "-frames:v", "1", "-vf", f"scale={tw}:-2", tmp], capture_output=True)
        if not os.path.exists(tmp):
            continue
        im = Image.open(tmp).convert("RGB").resize((tw, th_)); dr = ImageDraw.Draw(im)
        # אזור בטוח (על 1080x1920: x 140-940, y 230-1530 → יחסי)
        if H > W:
            dr.rectangle([tw * 140 / 1080, th_ * 230 / 1920, tw * 940 / 1080, th_ * 1530 / 1920], outline=(255, 40, 40), width=2)
        else:
            dr.rectangle([tw * 0.05, th_ * 0.08, tw * 0.95, th_ * 0.90], outline=(255, 40, 40), width=2)
        dr.text((6, 4), f"{t_:.1f}s" + (" ✂" if any(abs(t_ - c) < 0.1 for c in cuts) else ""), fill=(255, 255, 0))
        sheet_img.paste(im, ((k % cols) * tw, (k // cols) * th_))
        os.remove(tmp)
    sheet = os.path.splitext(inp)[0] + ".sheet.jpg"; sheet_img.save(sheet, quality=85)

fails = [c for c in checks if c[1] == "FAIL"]
if a.json:
    print(json.dumps({"ok": not fails, "checks": [{"name": n_, "status": s_, "detail": d_} for n_, s_, d_ in checks], "sheet": sheet}, ensure_ascii=False, indent=1))
else:
    for n_, s_, d_ in checks:
        print(f"{'✅' if s_ == 'PASS' else '❌' if s_ == 'FAIL' else 'ℹ️'} {n_}: {d_}")
    if sheet:
        print(f"דף פריימים: {sheet} (לפתוח ולבדוק: כתוביות בתוך המלבן, כיוון עברי, הפנים לא מכוסות)")
    print("תוצאה: " + ("PASS" if not fails else f"FAIL ({len(fails)}: " + ", ".join(c[0] for c in fails) + ")"))
raise SystemExit(0 if not fails else 1)
