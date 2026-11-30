# -*- coding: utf-8 -*-
"""כרטיס פתיחה לסרטון אירוע: שם האירוע + תאריך עברי (בולט) + תאריך לועזי (קטן), על רקע תמונה מטושטשת או צבע.
שימוש: python title_card.py out.mp4 --title "<כותרת האירוע>" --date 2026-12-15 [--bg photo.jpg] [--w 1920 --h 1080] [--dur 3.5]"""
import os, sys, argparse, tempfile, shutil, datetime
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from pyluach import dates
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--title", required=True); ap.add_argument("--date", required=True)
ap.add_argument("--bg"); ap.add_argument("--w", type=int, default=1920); ap.add_argument("--h", type=int, default=1080); ap.add_argument("--dur", type=float, default=3.5)
ap.add_argument("--font", default="Secular One"); ap.add_argument("--color", default="1A1A1A"); ap.add_argument("--subtitle", default="")
a = ap.parse_args()
y, m, d = (int(x) for x in a.date.split("-")); g = datetime.date(y, m, d)
heb = dates.GregorianDate(y, m, d).to_heb().hebrew_date_string()
loaz = f"{d}.{m}.{y}"
def bgr(h): return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}"
RLE, PDF = "‫", "‬"
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {a.w}
PlayResY: {a.h}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{a.font},{int(a.h*0.09)},{bgr(a.color)},&H00FFFFFF,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,80,80,0,1
Style: H,Heebo,{int(a.h*0.055)},{bgr(a.color)},&H00FFFFFF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,80,80,0,1
Style: L,Heebo,{int(a.h*0.032)},&H00666666,&H00FFFFFF,&H00FFFFFF,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:{a.dur:05.2f},T,,0,0,0,,{{\\pos({a.w//2},{int(a.h*0.40)})\\fad(300,300)}}{RLE}{a.title}{PDF}
Dialogue: 0,0:00:00.30,0:00:{a.dur:05.2f},H,,0,0,0,,{{\\pos({a.w//2},{int(a.h*0.56)})\\fad(300,300)}}{RLE}{heb}{PDF}
Dialogue: 0,0:00:00.50,0:00:{a.dur:05.2f},L,,0,0,0,,{{\\pos({a.w//2},{int(a.h*0.65)})\\fad(300,300)}}{RLE}{a.subtitle + ' · ' if a.subtitle else ''}{loaz}{PDF}
"""
work = tempfile.mkdtemp(prefix="title-"); shutil.copytree(FONTS_DIR, os.path.join(work, "fonts"), ignore=shutil.ignore_patterns("*.txt"))
open(os.path.join(work, "t.ass"), "w", encoding="utf-8-sig").write(ass)
if a.bg:
    shutil.copy(a.bg, os.path.join(work, "bg" + os.path.splitext(a.bg)[1]))
    src = ["-loop", "1", "-t", str(a.dur), "-i", "bg" + os.path.splitext(a.bg)[1]]
    vf = f"scale={a.w}:{a.h}:force_original_aspect_ratio=increase,crop={a.w}:{a.h},gblur=sigma=18,colorlevels=rimax=0.6:gimax=0.6:bimax=0.6,drawbox=c=white@0.78:t=fill,ass=t.ass:fontsdir=fonts,fade=t=out:st={a.dur-0.4:.2f}:d=0.4"
else:
    src = ["-f", "lavfi", "-t", str(a.dur), "-i", f"color=c=0xF4F1EA:s={a.w}x{a.h}:r=30"]
    vf = f"ass=t.ass:fontsdir=fonts,fade=t=out:st={a.dur-0.4:.2f}:d=0.4"
cmd = [FFMPEG, "-v", "error", "-y", *src, "-f", "lavfi", "-t", str(a.dur), "-i", "anullsrc=r=48000:cl=stereo", "-vf", vf, "-r", "30", *nvenc_args(18), "-c:a", "aac", "-shortest", os.path.abspath(a.out)]
r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace"); shutil.rmtree(work, ignore_errors=True)
if r.returncode: raise SystemExit("כרטיס פתיחה נכשל:\n" + r.stderr[-1500:])
print(f"כרטיס פתיחה {a.dur}s: {a.title} | {heb} | {loaz} → {a.out}")
