# -*- coding: utf-8 -*-
"""sync_one.py <clip media> <expected sec> [--search 90] [--use 40] [--work <dir>]
מוצא איפה השמע של קליפ מצלמה יושב בתוך ההקלטה הרציפה (series.json -> lapel), סביב זמן משוער בציר הרציף.
שימוש אופייני: פעם אחת ליום צילום, על קליפ ארוך אחד, כדי למדוד את אפס ההקלטה על שעון המצלמה (lapel_zero_clock):
  lapel_zero_clock = (שעת תחילת הקליפ בשניות מחצות) - lapel_pos
השיטה: קורלציה של מעטפת העוצמה (10ms, לוגריתמית), עמידה להבדלי מיקרופון. margin נמוך = התאמה לא ודאית."""
import sys, os, subprocess, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

SR = 8000


def load(path, ss=None, t=None):
    cmd = [sb.FFMPEG, "-v", "error"]
    if ss is not None: cmd += ["-ss", "%.3f" % ss]
    if t is not None: cmd += ["-t", "%.3f" % t]
    cmd += ["-i", path, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True).stdout, dtype=np.float32)


def env(x, hop=80):  # מעטפת RMS של 10ms, לוגריתמית
    n = len(x) // hop
    e = np.log(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12) + 1e-5)
    return (e - e.mean()) / (e.std() + 1e-9)


def sync(work, parts, clip, expect, search=90.0, use=40.0):
    c = load(clip)[: int(use * SR)]
    t0 = max(0.0, expect - search)
    part = max((p for p in parts if float(p.get("base", 0)) <= t0), key=lambda p: float(p.get("base", 0)), default=parts[0])
    base = float(part.get("base", 0))
    l = load(sb.wp(work, part["file"]), max(0.0, t0 - base), 2 * search + len(c) / SR)
    ec, el = env(c), env(l)
    if len(el) <= len(ec):
        sys.exit("החלון בהקלטה הרציפה קצר מהקליפ; מגדילים את --search")
    cc = np.correlate(el, ec, mode="valid") / len(ec)
    k = int(cc.argmax())
    return max(base, t0) + k * 0.01, float(cc[k]), float(cc[k] - np.percentile(cc, 99))


if __name__ == "__main__":
    sb.utf8()
    ap = argparse.ArgumentParser(description="מיקום קליפ מצלמה בתוך ההקלטה הרציפה")
    ap.add_argument("clip"); ap.add_argument("expect", type=float); ap.add_argument("--search", type=float, default=90.0)
    ap.add_argument("--use", type=float, default=40.0); ap.add_argument("--work")
    A = ap.parse_args()
    WORK = sb.work_dir(A.work); parts = sb.load_series(WORK).get("lapel") or []
    if not parts:
        sys.exit("ב-series.json חסר lapel")
    pos, score, margin = sync(WORK, parts, A.clip, A.expect, A.search, A.use)
    print("lapel_pos=%.2f score=%.3f margin=%.3f delta_vs_expected=%.2f" % (pos, score, margin, pos - A.expect))
