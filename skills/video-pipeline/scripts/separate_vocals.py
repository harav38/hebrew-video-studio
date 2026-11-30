# -*- coding: utf-8 -*-
"""הפרדת קול הדיבור מהמוזיקה/רעש הרקע עם Demucs (htdemucs) על כרטיס המסך, בסביבת ה-GPU (paths.pyannote_python בהגדרות).
מתי: אירוע שהוקלט עם מוזיקת רקע, שיעור עם רעש מוזיקלי, או כשרוצים "קול נקי" לפני audio_clean.
שימוש: python separate_vocals.py in.mp4 out.mp4 [--keep-video] [--model htdemucs]
פלט: out.mp4 = אותו וידאו עם ערוץ השמע של הקול בלבד (ברירת המחדל), או out.wav אם הסיומת wav.
Demucs 4.1.0 ב-pyannote-venv. הסקריפט מריץ את עצמו מחדש בפייתון של הסביבה אם הופעל מפייתון אחר.
מודל htdemucs (~80MB) יורד לתיקיית torch hub בפעם הראשונה. דקה של שמע ≈ 10-20 שניות על RTX 3060."""
import os, sys, argparse, tempfile, shutil, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
VENV_PY = GPU_PY
if os.path.normcase(sys.executable) != os.path.normcase(VENV_PY) and os.path.isfile(VENV_PY):
    sys.exit(subprocess.call([VENV_PY, "-I", os.path.abspath(__file__), *sys.argv[1:]]))
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out"); ap.add_argument("--model", default="htdemucs")
a = ap.parse_args()
t0 = time.time(); work = tempfile.mkdtemp(prefix="demucs-"); wav = os.path.join(work, "in.wav")
run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-vn", "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", wav])
import torch
dev = "cuda" if torch.cuda.is_available() else "cpu"
r = subprocess.run([sys.executable, "-m", "demucs", "--two-stems=vocals", "-n", a.model, "-d", dev, "-o", os.path.join(work, "sep"), wav],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
voc = os.path.join(work, "sep", a.model, "in", "vocals.wav")
if r.returncode or not os.path.isfile(voc):
    shutil.rmtree(work, ignore_errors=True); raise SystemExit("Demucs נכשל:\n" + (r.stderr or r.stdout)[-2000:])
if a.out.lower().endswith(".wav"):
    shutil.copy(voc, a.out)
else:
    run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-i", voc, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", a.out])
shutil.rmtree(work, ignore_errors=True)
print(f"הפרדת קול: {a.model} על {dev}, {time.time()-t0:.0f} שניות → {a.out}")
