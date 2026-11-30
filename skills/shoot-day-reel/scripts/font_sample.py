# -*- coding: utf-8 -*-
"""דוגמת כותרת בשלושה פונטים על פריים חזיתי אמיתי (תמונה סטטית לבחירת המשתמש).
שימוש: font_sample.py [<פריים.png>]  (ברירת מחדל: <תיקיית הצילום>\\פריימים\\front.png). הכותרת: TITLE_SAMPLE ב-reels_config.py."""
import os, sys
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

sys.stdout.reconfigure(encoding="utf-8")
W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, W)
from shoot_common import FONTS, OUT, need_shoot_dir, load_shoot_config  # noqa: E402
os.makedirs(OUT, exist_ok=True)
GOLD = (222, 174, 84)
LINES = load_shoot_config().TITLE_SAMPLE
OPTIONS = [("א", "Frank Ruhl Libre", "FrankRuhlLibre[wght].ttf", 800, 104),
           ("ב", "Suez One", "SuezOne-Regular.ttf", None, 96),
           ("ג", "Heebo", "Heebo[wght].ttf", 900, 98)]


def font(file, wght, size):
    f = ImageFont.truetype(os.path.join(FONTS, file), size)
    if wght:
        f.set_variation_by_axes([wght])
    return f


base = Image.open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(need_shoot_dir(), "פריימים", "front.png")).convert("RGB")
base = ImageEnhance.Contrast(base).enhance(1.25)
base = ImageEnhance.Color(base).enhance(1.2)
label_font = font("Heebo[wght].ttf", 700, 44)
tiles = []
for key, name, file, wght, size in OPTIONS:
    im = base.copy()
    # הכהיה רכה מאחורי אזור הכותרת
    shade = Image.new("L", im.size, 0)
    ImageDraw.Draw(shade).rectangle([0, 1010, 1080, 1420], fill=120)
    shade = shade.filter(ImageFilter.GaussianBlur(90))
    im = Image.composite(Image.new("RGB", im.size, (0, 0, 0)), im, shade)
    d = ImageDraw.Draw(im)
    f = font(file, wght, size)
    y = 1100
    d.rectangle([540 - 170, y - 34, 540 + 170, y - 30], fill=GOLD)       # קו הזהב שממנו הכותרת נחשפת
    for line in LINES:
        space = d.textlength(" ", font=f)
        widths = [d.textlength(w[::-1], font=f) for w, _ in line]
        total = sum(widths) + space * (len(line) - 1)
        x = 540 + total / 2                                              # מתחילים מימין
        for (w, gold), ww in zip(line, widths):
            x -= ww
            d.text((x + 3, y + 3), w[::-1], font=f, fill=(0, 0, 0))
            d.text((x, y), w[::-1], font=f, fill=GOLD if gold else (255, 255, 255))
            x -= space
        y += int(size * 1.25)
    tag = f"{key[::-1]}   {name}"
    d.rectangle([0, 0, 1080, 90], fill=(20, 20, 20))
    d.text((30, 18), name, font=label_font, fill=(255, 255, 255))
    d.text((1080 - 30 - d.textlength(key, font=label_font), 18), key, font=label_font, fill=GOLD)
    tiles.append(im)
    im.save(os.path.join(OUT, f"דוגמת-כותרת-{key}-{name.replace(' ', '-')}.jpg"), quality=90)

sheet = Image.new("RGB", (1080 * 3 + 40, 1920), (20, 20, 20))
for i, t in enumerate(reversed(tiles)):          # א בצד ימין
    sheet.paste(t, (i * 1100, 0))
sheet = sheet.resize((sheet.width // 2, sheet.height // 2))
p = os.path.join(OUT, "דוגמת-כותרת-שלושה-פונטים.jpg")
sheet.save(p, quality=90)
print(p)
