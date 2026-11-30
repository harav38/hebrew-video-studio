# -*- coding: utf-8 -*-
"""LUT טכני: S-Log3 / S-Gamut3.Cine -> Rec.709 טבעי (נרמול בלבד, בלי "מראה").
קלט ה-LUT: ערכי הקוד כפי שהם בקובץ (0-1 מלא). שימוש: make_lut.py out.cube [exposure_stops] [saturation]"""
import sys
import numpy as np

out = sys.argv[1]
stops = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
sat = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
N = 33

M = np.array([[1.6269474, -0.3540130, -0.2729344],
              [-0.1785155, 1.4179409, -0.2394254],
              [-0.0444361, -0.1959199, 1.2403560]])


def slog3_to_lin(x):
    cv = x * 1023.0
    hi = (10.0 ** ((cv - 420.0) / 261.5)) * (0.18 + 0.01) - 0.01
    lo = (cv - 95.0) * 0.01125 / (171.2102946929 - 95.0)
    return np.where(cv >= 171.2102946929, hi, lo)


def tone(l):
    # עקומה רכה: 18% אפור -> בערך 0.42 בתצוגה, כתף עדינה לאזורים בהירים
    l = np.maximum(l, 0.0)
    w = 12.0
    l = l * (1.0 + l / (w * w)) / (1.0 + l * 0.55)
    l = l / (0.18 * (1 + 0.18 / (w * w)) / (1 + 0.18 * 0.55)) * 0.18
    v = np.where(l < 0.018, 4.5 * l, 1.099 * np.power(np.maximum(l, 1e-9), 0.45) - 0.099)
    return np.clip(v, 0.0, 1.0)


g = np.linspace(0.0, 1.0, N)
b, gg, r = np.meshgrid(g, g, g, indexing="ij")            # סדר cube: R משתנה הכי מהר
rgb = np.stack([r, gg, b], axis=-1).reshape(-1, 3)
lin = slog3_to_lin(rgb) * (2.0 ** stops)
lin = lin @ M.T
y = lin @ np.array([0.2126, 0.7152, 0.0722])
lin = y[:, None] + (lin - y[:, None]) * sat
res = tone(lin)
with open(out, "w", encoding="ascii") as f:
    f.write("LUT_3D_SIZE %d\n" % N)
    for row in res:
        f.write("%.6f %.6f %.6f\n" % tuple(row))
print("LUT:", out, "stops", stops, "sat", sat)
