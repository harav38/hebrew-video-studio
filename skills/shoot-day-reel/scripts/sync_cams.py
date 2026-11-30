# -*- coding: utf-8 -*-
"""סנכרון שתי המצלמות לכל טייק לפי קורלציה של השמע. פלט: טייקים/מפת-סנכרון.json
offset = כמה שניות אחרי תחילת קליפ מצלמה 1 מתחיל קליפ מצלמה 2 (שלילי = מצלמה 2 התחילה קודם)."""
import glob, json, os, subprocess, sys
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, W)
from shoot_common import takes_dir  # noqa: E402
T = takes_dir()
SR = 8000


def audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    return a - a.mean()


def norm(a):
    # מעטפת מנורמלת מקומית: המיקרופונים שונים מאוד בעוצמה
    w = SR // 20
    e = np.sqrt(np.convolve(a * a, np.ones(w) / w, mode="same")) + 1e-6
    return a / e


out = []
plan = json.load(open(os.path.join(T, "מפת-טייקים.json"), encoding="utf-8"))
for row in plan:
    if not (row["cam1"] and row["cam2"]):
        continue
    d = os.path.join(T, row["topic"], *row["take"].split("/")) if row["take"] else os.path.join(T, row["topic"])
    f1 = glob.glob(os.path.join(d, row["cam1"] + "*.MP4"))[0]
    f2 = glob.glob(os.path.join(d, row["cam2"] + "*.MP4"))[0]
    a, b = norm(audio(f1)), norm(audio(f2))
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    k = int(np.argmax(c))
    lag = k if k < n // 2 else k - n          # דגימות: a[t+lag] ~ b[t]
    peak = c[k] / (np.std(c) + 1e-9)
    off = lag / SR
    res = dict(topic=row["topic"], take=row["take"], cam1=row["cam1"], cam2=row["cam2"],
               cam2_starts_at_cam1_sec=round(off, 3), frames_25fps=round(off * 25, 1),
               dur1=round(len(a) / SR, 2), dur2=round(len(b) / SR, 2), confidence=round(float(peak), 1))
    out.append(res)
    print(row["cam1"], row["cam2"], f"היסט {off:+.3f}s", f"ביטחון {peak:.0f}")
json.dump(out, open(os.path.join(T, "מפת-סנכרון.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
