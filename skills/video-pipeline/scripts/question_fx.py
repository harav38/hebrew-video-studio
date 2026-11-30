# -*- coding: utf-8 -*-
"""
question_fx.py - כרטיס שאלה בפתיחת רילס (אפשרות כבויה כברירת מחדל). כרטיס לבן מעוגל שנכנס בתחילת הרילס עם השאלה, והדובר עונה.
הרעיון מוכר מרילסים של "תגובה מוצמדת"; כאן הוא בנוי מאפס כאירועי ASS (כמו title_fx), בלי תמונת פרופיל ובלי שם משתמש:
לא ממציאים שואל ולא ממציאים שאלה. הטקסט הוא רק מה שהמשתמש אישר.

מבנה: תווית קטנה מימין (ברירת המחדל "שאלה"; הנוסח והצבע מ-captions.question_label / captions.question_accent), ומתחתיה השאלה ב-Heebo מודגש, כהה על לבן, עד 3 שורות מיושרות לימין.
הפריסה מחושבת כאן ב-PIL (רוחב אמיתי), כל שורה אירוע אחד עטוף ב-RLE כך שהפיסוק נשאר בצד הנכון.
שימוש מתוך captions.py: question_events(text, W, H, fonts_dir, t0, dur, label) -> ([שורות Style], [שורות Dialogue], מידע)
צבע התווית: ברירת המחדל אפור חם. צהוב רווי נוסה ונראה גנרי, לכן אינו ברירת המחדל.
"""
import os, glob
from PIL import ImageFont

BS = chr(92)


def _tag(*parts):
    return "{" + "".join(BS + p for p in parts) + "}"


def _rtl(s):
    return "‫" + s + "‬"


def _bgr(hexrgb, alpha="00"):
    return f"&H{alpha}{hexrgb[4:6]}{hexrgb[2:4]}{hexrgb[0:2]}"


def _ts(x):
    x = max(0.0, x); h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _font(fonts_dir, family, size):
    key = family.replace(" ", "").lower()
    for f in glob.glob(os.path.join(fonts_dir, "*.ttf")):
        if os.path.basename(f).replace(" ", "").lower().startswith(key):
            ft = ImageFont.truetype(f, size)
            try:
                ft.set_variation_by_name("Bold")
            except Exception:
                pass
            return ft
    return None


def _round_rect(w, h, r):
    w, h, r = int(w), int(h), int(r)
    return (f"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} "
            f"l {r} {h} b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def question_events(text, W, H, fonts_dir, t0=0.4, dur=5.0, label="שאלה", font="Heebo", top_frac=0.085,
                    card="FFFFFF", ink="161616", accent="E6E1D6", max_lines=3, pos="lower"):
    text = " ".join(text.replace("{", "(").replace("}", ")").split())
    card_w = int(W * 0.86); x0 = (W - card_w) // 2; pad = int(W * 0.042)
    inner = card_w - 2 * pad
    lab_size = int(H * 0.0215)

    def layout(size):
        pil = _font(fonts_dir, font, size)
        asc, desc = pil.getmetrics() if pil else (size, 0)
        sc = size / max(1, asc + desc)

        def ww(t):
            return (pil.getlength(t) if pil else len(t) * size * 0.55) * sc
        lines, cur = [], []
        for w in text.split():
            if cur and ww(" ".join(cur + [w])) > inner:
                lines.append(" ".join(cur)); cur = [w]
            else:
                cur = cur + [w]
        if cur:
            lines.append(" ".join(cur))
        return lines, ww

    size = int(H * 0.035)
    lines, ww = layout(size)
    while len(lines) > max_lines and size > int(H * 0.026):
        size -= 2; lines, ww = layout(size)
    if len(lines) > max_lines:
        raise SystemExit(f"השאלה ארוכה מדי לכרטיס ({len(lines)} שורות גם בפונט הקטן). לקצר עם המשתמש, לא לחתוך לבד.")
    line_h = int(size * 1.22)
    lab_pil = _font(fonts_dir, font, lab_size)
    la, ld = lab_pil.getmetrics() if lab_pil else (lab_size, 0)
    lab_w = (lab_pil.getlength(label) if lab_pil else len(label) * lab_size * 0.55) * lab_size / max(1, la + ld)
    pill_h = int(lab_size * 1.5); pill_w = int(lab_w + lab_size * 1.1)
    gap = int(size * 0.34)
    card_h = pad + pill_h + gap + line_h * len(lines) + int(pad * 0.85)
    # מיקום: lower (ברירת המחדל) = השליש התחתון, התחתית ב-63.5% מהגובה, מעל הכתוביות, כמו הכותרת הרגילה. ברילס משיעור הראש
    # מתחיל ב-14% מהגובה, וכרטיס למעלה מכסה את המצח (נבדק). top = למעלה, רק כשיש מקום מעל הראש (צילום אנכי רחב).
    y0 = int(H * top_frac) if pos == "top" else int(H * 0.635) - card_h
    styles = [f"Style: QCard,{font},{size},{_bgr(ink)},&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1"]
    t1 = t0 + dur; drop = 46 if pos == "top" else -46; in_ms = 260   # למעלה: יורד פנימה; למטה: עולה פנימה
    fade = "fad(140,260)"

    def mv(x, y):
        return f"move({x:.0f},{y - drop:.0f},{x:.0f},{y:.0f},0,{in_ms})"
    ev = []
    # צל רך, ואז הכרטיס
    ev.append(f"Dialogue: 5,{_ts(t0)},{_ts(t1)},QCard,,0,0,0,,"
              + _tag("an7", mv(x0, y0 + 10), fade, "p1", "bord0", "shad0", "blur14", f"1c{_bgr('000000')}", "1a&H9C&") + _round_rect(card_w, card_h, 40))
    ev.append(f"Dialogue: 6,{_ts(t0)},{_ts(t1)},QCard,,0,0,0,,"
              + _tag("an7", mv(x0, y0), fade, "p1", "bord0", "shad0", f"1c{_bgr(card)}", "1a&H06&") + _round_rect(card_w, card_h, 40))
    # התווית מימין
    xr = x0 + card_w - pad
    ev.append(f"Dialogue: 7,{_ts(t0)},{_ts(t1)},QCard,,0,0,0,,"
              + _tag("an7", mv(xr - pill_w, y0 + pad), fade, "p1", "bord0", "shad0", f"1c{_bgr(accent)}") + _round_rect(pill_w, pill_h, pill_h // 2))
    ev.append(f"Dialogue: 8,{_ts(t0)},{_ts(t1)},QCard,,0,0,0,,"
              + _tag("an5", mv(xr - pill_w / 2, y0 + pad + pill_h / 2), fade, f"fs{lab_size}", "bord0", "shad0", f"1c{_bgr(ink)}") + _rtl(label))
    # שורות השאלה, מיושרות לימין
    y = y0 + pad + pill_h + gap
    for i, ln in enumerate(lines):
        ev.append(f"Dialogue: 8,{_ts(t0)},{_ts(t1)},QCard,,0,0,0,,"
                  + _tag("an6", mv(xr, y + i * line_h + line_h / 2), fade, "bord0", "shad0", f"1c{_bgr(ink)}") + _rtl(ln))
    info = {"lines": len(lines), "size": size, "top": y0, "bottom": y0 + card_h}
    return styles, ev, info
