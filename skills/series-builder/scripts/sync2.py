# -*- coding: utf-8 -*-
"""sync2.py <A media> <B media> [B_ss B_t]  ->  offset: B[t] ~ A[t + off]  (off = איפה האפס של B יושב על השעון של A)
קורלציה צולבת של השמע (8kHz, מנורמל מקומית כי המיקרופונים שונים מאוד בעוצמה). conf = גובה השיא ביחס לרעש; מתחת ל-8 בערך לא לסמוך.
משמש כמודול (from sync2 import offset) וגם כפקודה."""
import sys, subprocess, shutil
import numpy as np
SR = 8000
FF = shutil.which("ffmpeg") or "ffmpeg"


def audio(path, ss=None, t=None):
    cmd = [FF, "-v", "error"]
    if ss is not None: cmd += ["-ss", str(ss)]
    if t is not None: cmd += ["-t", str(t)]
    cmd += ["-i", path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    a = np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, dtype=np.float32).astype(np.float64)
    if len(a) == 0:
        sys.exit("אין שמע בקובץ: " + path)
    return a - a.mean()


def norm(a):
    w = SR // 20
    e = np.sqrt(np.convolve(a * a, np.ones(w) / w, mode="same")) + 1e-6
    return a / e


def offset(fa, fb, ss=None, t=None):
    a, b = norm(audio(fa)), norm(audio(fb, ss, t))
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)
    k = int(np.argmax(c))
    lag = k if k < n // 2 else k - n
    return lag / SR, float(c[k] / (np.std(c) + 1e-9))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); sys.exit(0)
    ss = float(sys.argv[3]) if len(sys.argv) > 3 else None
    t = float(sys.argv[4]) if len(sys.argv) > 4 else None
    off, conf = offset(sys.argv[1], sys.argv[2], ss, t)
    print("offset=%.4f conf=%.1f" % (off, conf))
