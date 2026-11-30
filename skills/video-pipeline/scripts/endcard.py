# -*- coding: utf-8 -*-
"""כרטיס סיום לרילס מתוך שיעור : 2.5 שניות בסוף עם שם השיעור ו"השיעור המלא ביוטיוב",
על הפריים האחרון של הרילס מטושטש ומוכהה (המשכיות), ואז חיבור לרילס. האורך הכולל גדל ב-dur שניות; התמלול לא משתנה (הסיום אחרי הדיבור).
שימוש: python endcard.py reel.mp4 out.mp4 --title "שם השיעור" [--line "השיעור המלא ביוטיוב"] [--sub "<שם הערוץ>"] [--dur 2.5]
כבוי כברירת מחדל בסקילים; להפעיל רק כשביקשו."""
import os, sys, argparse, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out"); ap.add_argument("--title", required=True)
ap.add_argument("--line", default="השיעור המלא ביוטיוב"); ap.add_argument("--sub", default=""); ap.add_argument("--dur", type=float, default=2.5)
ap.add_argument("--font", default="Secular One"); a = ap.parse_args()
info = probe(a.inp); W, H, fps, dur = info["width"], info["height"], info["fps"], info["duration"]
work = tempfile.mkdtemp(prefix="endcard-"); shutil.copytree(FONTS_DIR, os.path.join(work, "fonts"), ignore=shutil.ignore_patterns("*.txt"))
last = os.path.join(work, "last.png")
run([FFMPEG, "-v", "error", "-y", "-sseof", "-0.2", "-i", os.path.abspath(a.inp), "-frames:v", "1", "-update", "1", last])
RLE, PDF = "‫", "‬"
big = int(H * 0.055); mid = int(H * 0.036); small = int(H * 0.026)
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: T,{a.font},{big},&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,2,5,80,80,0,1
Style: L,Heebo,{mid},&H004AB8E8,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,2,5,80,80,0,1
Style: S,Heebo,{small},&H00DDDDDD,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,1,5,80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:{a.dur:05.2f},T,,0,0,0,,{{\\pos({W//2},{int(H*0.44)})\\fad(250,300)}}{RLE}{a.title}{PDF}
Dialogue: 0,0:00:00.25,0:00:{a.dur:05.2f},L,,0,0,0,,{{\\pos({W//2},{int(H*0.53)})\\fad(250,300)}}{RLE}{a.line}{PDF}
""" + (f"Dialogue: 0,0:00:00.40,0:00:{a.dur:05.2f},S,,0,0,0,,{{\\pos({W//2},{int(H*0.59)})\\fad(250,300)}}{RLE}{a.sub}{PDF}\n" if a.sub else "")
open(os.path.join(work, "e.ass"), "w", encoding="utf-8-sig").write(ass)
card = os.path.join(work, "card.mp4")
r = subprocess.run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-t", str(a.dur), "-i", "last.png", "-f", "lavfi", "-t", str(a.dur), "-i", "anullsrc=r=48000:cl=stereo",
                    "-vf", f"gblur=sigma=22,colorlevels=romax=0.38:gomax=0.38:bomax=0.38,ass=e.ass:fontsdir=fonts,fade=t=in:d=0.25,fade=t=out:st={a.dur-0.4:.2f}:d=0.4,format=yuv420p",
                    "-r", f"{fps:.3f}", *nvenc_args(18), "-c:a", "aac", "-b:a", "192k", "-shortest", card], cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode:
    shutil.rmtree(work, ignore_errors=True); raise SystemExit("כרטיס הסיום נכשל:\n" + r.stderr[-1500:])
# חיבור: הרילס + הכרטיס (קידוד מחדש של שניהם, כדי שלא יהיו הבדלי פרמטרים)
fc = f"[0:v]setpts=PTS-STARTPTS[v0];[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a0];[1:v]scale={W}:{H},setpts=PTS-STARTPTS[v1];[1:a]aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
r = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", os.path.abspath(a.inp), "-i", card, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", *nvenc_args(19), "-c:a", "aac", "-b:a", "192k", os.path.abspath(a.out)],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
shutil.rmtree(work, ignore_errors=True)
if r.returncode:
    raise SystemExit("חיבור כרטיס הסיום נכשל:\n" + r.stderr[-1500:])
o = probe(a.out)
print(f"כרטיס סיום {a.dur}s: «{a.title}» / «{a.line}» · {dur:.1f}s → {o['duration']:.1f}s → {a.out}")
