# -*- coding: utf-8 -*-
"""תמונה ממוזערת ליוטיוב (בלי מודל תמונה ובלי דפדפן): פריים מהסרטון + כותרת עברית
של 2-5 מילים עם מילת זהב (*מילה*), 1280x720, JPEG מתחת ל-2MB. הטקסט דרך libass (RTL נכון; כל מילה אירוע נפרד במיקום
מחושב, כמו בכתוביות הקריוקי, כדי שהמילה הזהובה לא תשבור את סדר המילים).
פריסה: הנושא (הדובר) בצד שמאל של הפריים כשאפשר, הכותרת בצד ימין על גרדיאנט כהה; קריאות גם ב-320x180.
שימוש: python thumbnail.py video.mp4 --at 12.5 --title "כותרת *לדוגמה* עם מילה מודגשת" [--kicker "<שם הדובר>"]
       [--sub "<שורת משנה>"] [--out "תמונה-ממוזערת.jpg"] [--face-side left|right|auto]"""
import os, sys, re, argparse, tempfile, shutil, glob
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from PIL import Image, ImageFont
ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("--at", type=float, default=1.0); ap.add_argument("--title", required=True)
ap.add_argument("--kicker", default=""); ap.add_argument("--sub", default=""); ap.add_argument("--out"); ap.add_argument("--face-side", default="auto", choices=["auto", "left", "right"])
ap.add_argument("--font", default="Frank Ruhl Libre"); ap.add_argument("--gold", default="E8B84A"); a = ap.parse_args()
W, H = 1280, 720
out = a.out or os.path.splitext(a.video)[0] + "-תמונה-ממוזערת.jpg"
work = tempfile.mkdtemp(prefix="thumb-"); shutil.copytree(FONTS_DIR, os.path.join(work, "fonts"), ignore=shutil.ignore_patterns("*.txt"))
frame = os.path.join(work, "frame.png")
run([FFMPEG, "-v", "error", "-y", "-ss", f"{a.at:.3f}", "-i", os.path.abspath(a.video), "-frames:v", "1", "-update", "1",
     "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", frame])
# איפה הפנים? כדי לשים את הטקסט בצד השני
side = a.face_side
if side == "auto":
    try:
        import cv2
        im = cv2.imread(frame); det = cv2.FaceDetectorYN.create(os.path.join(os.path.dirname(__file__), "face_detection_yunet_2023mar.onnx"), "", (W, H), 0.6, 0.3, 500)
        _, faces = det.detect(im)
        if faces is not None and len(faces):
            f = max(faces, key=lambda r: r[2] * r[3]); side = "left" if (f[0] + f[2] / 2) < W / 2 else "right"
        else:
            side = "left"
    except Exception:
        side = "left"
text_right = side == "left"  # הפנים משמאל → הטקסט מימין (ברירת המחדל העברית)
# גרדיאנט כהה מצד הטקסט (PIL), מעל הפריים
base = Image.open(frame).convert("RGB")
veil = Image.new("RGBA", (W, H), (0, 0, 0, 0)); px = veil.load()
for x in range(W):
    u = (W - x) / W if text_right else x / W   # 1 בצד הטקסט, 0 בצד הפנים
    alpha = int(235 * max(0.0, min(1.0, (u - 0.25) / 0.6)) ** 1.2)
    for y in range(H):
        px[x, y] = (10, 16, 12, alpha)
base = Image.alpha_composite(base.convert("RGBA"), veil).convert("RGB"); base.save(frame)
# הטקסט: מילה-מילה עם \pos (RTL בטוח גם עם מילת זהב)
words = [w for w in a.title.split() if w]
gold = [bool(re.fullmatch(r"\*[^*]+\*", w)) for w in words]
words = [w.strip("*") for w in words]
font_file = next((f for f in glob.glob(os.path.join(FONTS_DIR, "*.ttf")) if os.path.basename(f).replace(" ", "").lower().startswith(a.font.replace(" ", "").lower())), None)
size = 108
pil = ImageFont.truetype(font_file, size) if font_file else None
if pil is not None:
    try:
        pil.set_variation_by_name("Bold")
    except Exception:
        pass
    asc, desc = pil.getmetrics(); scale = size / max(1, asc + desc)
def ww(t, fs):
    return (pil.font_variant(size=fs).getlength(t) * scale) if pil else len(t) * fs * 0.5
col_w = int(W * 0.56); margin = 60
x_right = W - margin if text_right else col_w + margin
# שבירת שורות לפי רוחב העמודה (עד 3 שורות; אם לא נכנס מקטינים)
def layout(fs):
    lines, cur, cw = [], [], 0.0
    sp = ww(" ", fs)
    for i, wd in enumerate(words):
        w_ = ww(wd, fs)
        if cur and cw + sp + w_ > col_w:
            lines.append(cur); cur, cw = [], 0.0
        cur.append(i); cw += (sp if cw else 0) + w_
    if cur:
        lines.append(cur)
    return lines
while True:
    lines = layout(size)
    if len(lines) <= 3 or size <= 64:
        break
    size -= 8
line_h = int(size * 1.08)
block_h = len(lines) * line_h + (int(H * 0.08) if a.kicker else 0) + (int(H * 0.07) if a.sub else 0)
y0 = (H - block_h) // 2 + (int(H * 0.08) if a.kicker else 0)
def bgr(h): return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}"
RLE, PDF = "‫", "‬"
ev = []
if a.kicker:
    ev.append(f"Dialogue: 0,0:00:00.00,0:00:01.00,K,,0,0,0,,{{\\an{'6' if text_right else '4'}\\pos({x_right if text_right else x_right - col_w},{y0 - int(H*0.06)})}}{RLE}{a.kicker}{PDF}")
for li, line in enumerate(lines):
    y = y0 + li * line_h + line_h // 2
    sp = ww(" ", size); cum = 0.0
    for i in line:  # מימין לשמאל: המילה הראשונה בלוגית הכי ימנית
        w_ = ww(words[i], size); cx = x_right - cum - w_ / 2; cum += w_ + sp
        ev.append(f"Dialogue: 0,0:00:00.00,0:00:01.00,T,,0,0,0,,{{\\an5\\pos({cx:.0f},{y})\\fs{size}{'\\c' + bgr(a.gold) if gold[i] else ''}}}{RLE}{words[i]}{PDF}")
if a.sub:
    ev.append(f"Dialogue: 0,0:00:00.00,0:00:01.00,S,,0,0,0,,{{\\an{'6' if text_right else '4'}\\pos({x_right if text_right else x_right - col_w},{y0 + len(lines) * line_h + int(H*0.04)})}}{RLE}{a.sub}{PDF}")
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{a.font},{size},&H00DCF6FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,3,5,0,0,0,1
Style: K,Rubik,{int(H*0.05)},&H00121710,&H00FFFFFF,{bgr(a.gold)},{bgr(a.gold)},-1,0,0,0,100,100,0,0,3,10,0,5,0,0,0,1
Style: S,Heebo,{int(H*0.045)},&H00C6DFE9,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ev) + "\n"
open(os.path.join(work, "t.ass"), "w", encoding="utf-8-sig").write(ass)
png = os.path.join(work, "thumb.png")
r = subprocess.run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-t", "0.1", "-i", "frame.png", "-vf", "ass=t.ass:fontsdir=fonts", "-frames:v", "1", "-update", "1", png],
                   cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode:
    shutil.rmtree(work, ignore_errors=True); raise SystemExit("התמונה הממוזערת נכשלה:\n" + r.stderr[-1500:])
img = Image.open(png).convert("RGB")
for q in (92, 86, 80, 72, 60):
    img.save(out, "JPEG", quality=q, optimize=True)
    if os.path.getsize(out) < 2 * 1024 * 1024:
        break
shutil.rmtree(work, ignore_errors=True)
print(f"תמונה ממוזערת: {W}x{H}, {os.path.getsize(out)//1024}KB, {len(lines)} שורות בגודל {size}, הפנים ב{'שמאל' if side == 'left' else 'ימין'} → {out}\n  לבדוק קריאות גם בקטן (320x180).")
