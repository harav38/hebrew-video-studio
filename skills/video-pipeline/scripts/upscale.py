# -*- coding: utf-8 -*-
"""הגדלה ושיפור איכות של וידאו עם Real-ESRGAN (ncnn-vulkan, על כרטיס המסך, בלי פייתון-torch).
לסרטוני נייד ישנים או מטושטשים לפני רילס. איטי: כל פריים ~0.5-1 שנייה, כלומר רילס של 60 שניות ≈ 15-30 דקות. לא לשיעור שלם.
שימוש: python upscale.py in.mp4 out.mp4 [--scale 2|4] [--model realesrgan-x4plus|realesr-animevideov3-x2] [--height 1920]
--height: אחרי ההגדלה מקטינים חזרה לגובה הזה (ברירת המחדל: לא מקטינים). השמע מועתק כמו שהוא.
הכלי: <paths.tools_dir>\\realesrgan\\realesrgan-ncnn-vulkan.exe"""
import os, sys, argparse, tempfile, shutil, time
sys.path.insert(0, os.path.dirname(__file__))
from common import *
EXE = tool_path("realesrgan", "realesrgan-ncnn-vulkan.exe")
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--scale", type=int, default=4, choices=(2, 3, 4)); ap.add_argument("--model", default="realesrgan-x4plus")
ap.add_argument("--height", type=int, default=None); a = ap.parse_args()
if not os.path.isfile(EXE):
    raise SystemExit(f"Real-ESRGAN לא נמצא: {EXE}")
info = probe(a.inp); fps = info["fps"]
work = tempfile.mkdtemp(prefix="upscale-"); fin = os.path.join(work, "in"); fout = os.path.join(work, "out"); os.makedirs(fin); os.makedirs(fout)
t0 = time.time()
run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-qscale:v", "1", os.path.join(fin, "f%06d.png")])
n = len(os.listdir(fin))
r = subprocess.run([EXE, "-i", fin, "-o", fout, "-n", a.model, "-s", str(a.scale), "-f", "png"], capture_output=True, text=True, errors="replace", cwd=os.path.dirname(EXE))
if r.returncode or len(os.listdir(fout)) != n:
    shutil.rmtree(work, ignore_errors=True); raise SystemExit("Real-ESRGAN נכשל:\n" + (r.stderr or r.stdout)[-1500:])
vf = [f"scale=-2:{a.height}"] if a.height else []
cmd = [FFMPEG, "-v", "error", "-y", "-framerate", f"{fps:.4f}", "-i", os.path.join(fout, "f%06d.png"), "-i", a.inp,
       "-map", "0:v", "-map", "1:a?", *(["-vf", ",".join(vf)] if vf else []), *nvenc_args(18), "-c:a", "copy", "-shortest", a.out]
run(cmd)
shutil.rmtree(work, ignore_errors=True)
o = probe(a.out); print(f"הגדלה: {info['width']}x{info['height']} → {o['width']}x{o['height']}, {n} פריימים ב-{time.time()-t0:.0f} שניות → {a.out}")
