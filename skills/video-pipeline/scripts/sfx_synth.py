# -*- coding: utf-8 -*-
"""מנוע אפקטי הסאונד של sfx.py: ארבעה צלילים קצרים שמסונתזים ב-numpy (בלי דגימות), ורצועה שמניחה אותם בזמנים שביקשו.
נכתב כאן מאפס. הסוגים: whoosh (מעבר), click (לחיצה), pop (משהו מופיע), chime (כותרת, פתיחה, סיום).
build_track(events, total, path): events = [{"k": סוג, "t": שנייה}], כותב wav מונו 48kHz בשיא PEAK."""
import wave

import numpy as np

RATE = 48000
PEAK = 0.16          # שיא הרצועה (לינארי); נמוך בכוונה, האפקטים יושבים מתחת לקול
MIN_GAP = 0.12       # שני אירועים קרובים מזה: נשאר הראשון


def _t(sec):
    return np.arange(int(RATE * sec)) / RATE


def _shape(n, attack, decay):
    """מעטפת: עלייה לינארית קצרה ואז דעיכה מעריכית."""
    env = np.exp(-np.arange(n) / max(1.0, decay * RATE))
    a = max(1, int(attack * RATE))
    env[:a] *= np.linspace(0.0, 1.0, a)
    return env


def _whoosh():
    """רעש מסונן שהמרכז שלו מטפס, עם מעטפת פעמון."""
    n = int(RATE * 0.45)
    noise = np.random.default_rng(7).standard_normal(n)
    out = np.zeros(n)
    lp = 0.0
    for i in range(n):                      # מסנן מעביר נמוכים עם מקדם שגדל לאורך הצליל
        k = 0.02 + 0.30 * (i / n) ** 2
        lp += k * (noise[i] - lp)
        out[i] = lp
    return out * np.hanning(n)


def _click():
    """נקישה יבשה: פרץ רעש קצר מאוד ועוד טון גבוה שדועך מהר."""
    t = _t(0.035)
    noise = np.random.default_rng(11).standard_normal(len(t))
    return (0.6 * noise + np.sin(2 * np.pi * 2100 * t)) * _shape(len(t), 0.0005, 0.006)


def _pop():
    """בועה: טון שיורד מהר בתדר."""
    t = _t(0.11)
    freq = 620 * np.exp(-t * 16) + 190
    return np.sin(2 * np.pi * np.cumsum(freq) / RATE) * _shape(len(t), 0.002, 0.03)


def _chime():
    """פעמון רך: שני תווים בהפרש קווינטה, כל אחד עם שני צלילים עיליים."""
    t = _t(1.1)
    out = np.zeros(len(t))
    for delay, base in ((0.0, 880.0), (0.09, 1318.5)):
        m = t >= delay
        tt = t[m] - delay
        tone = np.sin(2 * np.pi * base * tt) + 0.35 * np.sin(2 * np.pi * base * 2.01 * tt) + 0.12 * np.sin(2 * np.pi * base * 3.02 * tt)
        out[m] += tone * _shape(len(tt), 0.004, 0.28)
    return out


SOUNDS = {"whoosh": _whoosh, "click": _click, "pop": _pop, "chime": _chime}


def _norm(x):
    """נרמול לשיא 1."""
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return x / m if m > 0 else x


def build_track(events, total, path):
    """מניח את האירועים על רצועה באורך total שניות וכותב אותה ל-path (wav 16 ביט מונו)."""
    track = np.zeros(int(RATE * max(0.1, total)))
    last = {}
    for e in sorted(events, key=lambda x: x["t"]):
        k, t = e["k"], float(e["t"])
        if k not in SOUNDS or t < 0 or (k in last and t - last[k] < MIN_GAP):
            continue
        last[k] = t
        s = _norm(SOUNDS[k]())
        i = int(t * RATE)
        if i >= len(track):
            continue
        s = s[:len(track) - i]
        track[i:i + len(s)] += s
    m = float(np.max(np.abs(track)))
    if m > 0:
        track = np.tanh(track / m * 1.2) / np.tanh(1.2) * PEAK     # מגביל רך כששני צלילים נופלים זה על זה
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    return path
