# -*- coding: utf-8 -*-
"""כותרת פתיחה של "פורמט יום צילום": חשיפה שקטה מתוך קו זהב דק, באזור החזה, נעלמת אחרי כ-5 שניות.
מוציא רצף PNG שקוף (1080 x גובה הפס) להנחה מעל הווידאו ב-ffmpeg overlay.
שימוש: title_reveal.py <תיקיית-פלט> "שורה 1|שורה 2" [--gold "מילה,מילה"] [--size 98] [--hold 5.0] [--y 1010]
הדפסה: y של הפס ומספר הפריימים. עברית: בלי raqm ב-PIL, לכן כל מילה נהפכת ומונחת מימין לשמאל."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shoot_common import FONTS  # noqa: E402
from PIL import Image, ImageDraw, ImageFont, ImageFilter

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("out"); ap.add_argument("text")
ap.add_argument("--gold", default=""); ap.add_argument("--size", type=int, default=98)
ap.add_argument("--hold", type=float, default=5.0); ap.add_argument("--y", type=int, default=1010)
ap.add_argument("--font", default="Heebo[wght].ttf"); ap.add_argument("--wght", type=int, default=900)
ap.add_argument("--fps", type=int, default=25)
a = ap.parse_args()

GOLD = (222, 174, 84)
W = 1080
font = ImageFont.truetype(os.path.join(FONTS, a.font), a.size)
if a.wght:
    try:
        font.set_variation_by_axes([a.wght])
    except Exception:
        pass
gold = {g.strip() for g in a.gold.split(",") if g.strip()}
lines = [ln.split() for ln in a.text.split("|")]
LH = int(a.size * 1.22)
PAD_TOP, LINE_GAP = 40, 26                       # הקו בראש הפס, הטקסט מתחתיו
H = PAD_TOP + LINE_GAP + LH * len(lines) + 70
os.makedirs(a.out, exist_ok=True)
meas = ImageDraw.Draw(Image.new("RGBA", (10, 10)))


def strip_word(w):
    return w.strip("?!.,:;\"'״׳-")


def line_img(words):
    """שורה שלמה כתמונה שקופה (עם צל רך)."""
    sp = meas.textlength(" ", font=font)
    ws = [meas.textlength(w[::-1], font=font) for w in words]
    total = int(sum(ws) + sp * (len(words) - 1))
    im = Image.new("RGBA", (W, LH + 20), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(im), ImageDraw.Draw(sh)
    x = W / 2 + total / 2
    for w, ww in zip(words, ws):
        x -= ww
        ds.text((x + 2, 6), w[::-1], font=font, fill=(0, 0, 0, 200))
        d.text((x, 2), w[::-1], font=font, fill=(GOLD if strip_word(w) in gold else (255, 255, 255)) + (255,))
        x -= sp
    sh = sh.filter(ImageFilter.GaussianBlur(5))
    return Image.alpha_composite(sh, im), total


imgs = [line_img(ws) for ws in lines]
line_w = min(max(t for _, t in imgs) // 2 + 60, 420)


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def prog(t, start, dur):
    return ease((t - start) / dur)


T_IN, T_OUT = 0.25, a.hold
total_t = T_OUT + 0.75
n = int(total_t * a.fps)
shade_base = Image.new("L", (W, H), 0)
ImageDraw.Draw(shade_base).rectangle([0, PAD_TOP - 10, W, H - 40], fill=105)
shade_base = shade_base.filter(ImageFilter.GaussianBlur(40))
for i in range(n):
    t = i / a.fps
    fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    k_in = prog(t, T_IN, 0.5)
    k_out = 1 - prog(t, T_OUT + 0.3, 0.4)
    k_line = k_in * k_out
    vis = prog(t, T_IN + 0.1, 0.6) * (1 - prog(t, T_OUT, 0.45))
    if vis > 0:
        sh = shade_base.point(lambda v: int(v * vis))
        fr.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), sh)
    for j, (im, _) in enumerate(imgs):
        p_in = prog(t, T_IN + 0.3 + 0.14 * j, 0.6)
        p_out = prog(t, T_OUT + 0.10 * (len(imgs) - 1 - j), 0.4)
        p = p_in * (1 - p_out)
        if p <= 0:
            continue
        y_rest = PAD_TOP + LINE_GAP + j * LH
        y = int(y_rest - (1 - p) * (LH * 0.9))           # מחליק מטה מתוך הקו
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(im, (0, y), im)
        mask = Image.new("L", (W, H), 0)                   # מסכה: נראה רק מתחת לקו
        ImageDraw.Draw(mask).rectangle([0, PAD_TOP + 8, W, H], fill=int(255 * min(1.0, p * 1.4)))
        fr.paste(layer, (0, 0), Image.composite(layer.split()[3], Image.new("L", (W, H), 0), mask).point(
            lambda v, m=min(1.0, p * 1.4): int(v * m)))
    if k_line > 0:
        hw = int(line_w * k_line)
        ImageDraw.Draw(fr).rectangle([W // 2 - hw, PAD_TOP, W // 2 + hw, PAD_TOP + 4], fill=GOLD + (255,))
    fr.save(os.path.join(a.out, f"{i:04d}.png"))
print(f"frames={n} strip_h={H} overlay_y={a.y} dur={total_t:.2f}")
