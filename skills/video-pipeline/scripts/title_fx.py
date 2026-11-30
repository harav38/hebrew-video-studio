# -*- coding: utf-8 -*-
"""
title_fx.py - כותרת פתיחה מונפשת לרילס (הכותרת גדולה ושונה מהכתוביות, עם תנועה חדה; גרסה שקטה יותר נוסתה ונדחתה).

מה זה עושה: הכותרת (3-6 מילים) נבנית כאירועי ASS נפרדים לכל מילה, בפונט תצוגה כבד (Suez One) שונה מפונט הכתוביות (Heebo),
גדולה פי ~1.4 מהכתוביות, בשליש התחתון (מעל הכתוביות). האנימציה:
  1. המילים קופצות פנימה אחת-אחת מימין לשמאל (כל 110ms): מתחילות ב-150% ושקופות, ומתכווצות ל-100% תוך 220ms עם עלייה של 36px.
  2. מילת המפתח (ברירת מחדל: האחרונה, או מילה שמסומנת ב-*כוכביות*) בצהוב המותג FFD400; השאר לבן.
  3. פס צהוב דק נפתח מימין לשמאל מתחת לשורה האחרונה (0.5 שניות אחרי המילה האחרונה).
  4. אחרי title_dur הכל נעלם יחד ב-fade של 350ms עם התכווצות קלה.
הפריסה מחושבת כאן (רוחב בפונט האמיתי דרך PIL), לא על ידי libass, כי libass מערבב סדר מילים בעברית כשיש תגיות באמצע שורה.

שימוש מתוך captions.py: title_events(title, W, H, fonts_dir, ...) -> (style_line, [dialogue_lines])
"""
import os, glob
from PIL import ImageFont

BS = chr(92)  # לוכסן אחורי, נבנה כך כדי שלא ייקרא כתו בריחה


def _tag(*parts):
    return "{" + "".join(BS + p for p in parts) + "}"


def _rtl(s):
    return "‫" + s + "‬"


def _bgr(hexrgb):
    return f"&H00{hexrgb[4:6]}{hexrgb[2:4]}{hexrgb[0:2]}"


def _ts(x):
    x = max(0.0, x); h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _font(fonts_dir, family, size):
    key = family.replace(" ", "").lower()
    for f in glob.glob(os.path.join(fonts_dir, "*.ttf")):
        if os.path.basename(f).replace(" ", "").lower().startswith(key):
            return ImageFont.truetype(f, size)
    return None


def title_events(title, W, H, fonts_dir, font="Suez One", size=None, color="FFFFFF", accent="FFD400", outline="101010",
                 bottom_frac=0.60, side_margin=90, t0=0.35, dur=5.0, stagger=0.11, pop_ms=220, accent_word=None, style_name="TitlePop",
                 bar=True, n_lines=None):
    """מחזיר (שורת Style, רשימת Dialogue). bottom_frac = איפה התחתית של הכותרת (חלק מהגובה), מעל הכתוביות.
    (לכותרת מאחורי הדובר ב-title_auto.py) bar=False = בלי הפס הצהוב; n_lines=1/2 = מספר שורות כפוי (2 = חלוקה מאוזנת).
    ברירות המחדל לא השתנו: בלי הפרמטרים החדשים הפלט זהה לקודם."""
    size = size or int(H * 0.062)   # 1920 → 119px (כתוביות 86px)
    words = [w for w in title.split() if w]
    # מילת מפתח: *מילה* מסומנת, אחרת האחרונה
    key_idx = len(words) - 1
    for i, w in enumerate(words):
        if "*" in w and w.count("*") >= 1:   # *מילה* או *מילה*? (קלוד שם לפעמים את הכוכבית לפני סימן השאלה)
            key_idx = i
    words = [w.replace("*", "") for w in words]
    if accent_word:
        for i, w in enumerate(words):
            if w.strip("?,.!") == accent_word.strip("?,.!"):
                key_idx = i
    pil = _font(fonts_dir, font, size)
    asc, desc = pil.getmetrics() if pil else (size, 0)
    scale = size / max(1, asc + desc)   # libass מודד גודל פונט כגובה שורה; PIL כגודל em

    def ww(txt):
        return (pil.getlength(txt) if pil else len(txt) * size * 0.55) * scale

    space = ww(" ") or size * 0.25
    max_w = W - 2 * side_margin
    # שבירה לשורות: חמדני, ואם יצאו 2 שורות מאזנים אותן
    lines, cur = [], []
    for w in words:
        cand = cur + [w]
        if cur and sum(ww(x) for x in cand) + space * (len(cand) - 1) > max_w:
            lines.append(cur); cur = [w]
        else:
            cur = cand
    if cur:
        lines.append(cur)
    if n_lines == 1:
        lines = [words]
    elif n_lines == 2 and len(words) >= 2:
        lines = [words[:1], words[1:]]   # החלוקה המאוזנת נבחרת מיד למטה
    if len(lines) == 2:
        best = None
        for k in range(1, len(words)):
            a, b = words[:k], words[k:]
            wa = sum(ww(x) for x in a) + space * (len(a) - 1); wb = sum(ww(x) for x in b) + space * (len(b) - 1)
            if wa <= max_w and wb <= max_w:
                d = abs(wa - wb)
                if best is None or d < best[0]:
                    best = (d, a, b)
        if best:
            lines = [best[1], best[2]]
    line_h = int(size * 1.08)
    bottom = int(H * bottom_frac)
    outline_w = max(4, size // 16)
    style = (f"Style: {style_name},{font},{size},{_bgr(color)},&H00FFFFFF,{_bgr(outline)},&HA0000000,0,0,0,0,100,100,0,0,1,{outline_w},3,5,0,0,0,1")
    ev = []
    t_end = t0 + dur
    fade_out = 350
    idx = 0
    last_line_geom = None
    for li, line in enumerate(lines):
        y_c = bottom - (len(lines) - 1 - li) * line_h - line_h // 2
        widths = [ww(w) for w in line]
        total = sum(widths) + space * (len(line) - 1)
        x_right = (W + total) / 2
        cum = 0.0
        centers = []
        for wd in widths:
            centers.append(x_right - cum - wd / 2); cum += wd + space
        last_line_geom = (x_right, x_right - total, y_c + line_h // 2)
        for w, xc in zip(line, centers):
            start = t0 + idx * stagger
            col = accent if (idx == key_idx) else color
            # כניסה: 150%→100% + עלייה 36px + fade; יציאה: fade + 100%→94%
            hold_end_ms = int((t_end - start) * 1000)
            tags = _tag("an5", f"move({xc:.0f},{y_c + 36:.0f},{xc:.0f},{y_c:.0f},0,{pop_ms})", f"fad(120,{fade_out})",
                        "fscx150", "fscy150", f"t(0,{pop_ms},0.6,{BS}fscx100{BS}fscy100)",
                        f"t({max(0, hold_end_ms - fade_out)},{hold_end_ms},{BS}fscx94{BS}fscy94)",
                        "blur0.6", f"1c{_bgr(col)}")
            ev.append(f"Dialogue: 2,{_ts(start)},{_ts(t_end)},{style_name},,0,0,0,,{tags}{_rtl(w)}")
            idx += 1
    # פס צהוב מתחת לשורה האחרונה, נפתח מימין לשמאל
    if last_line_geom and bar:
        xr, xl, yb = last_line_geom
        bar_h = max(6, size // 14)
        bar_y = int(yb + bar_h * 0.6)
        bar_w = int(xr - xl)
        bar_start = t0 + (idx - 1) * stagger + pop_ms / 1000 + 0.08
        open_ms = 420
        hold_end_ms = int((t_end - bar_start) * 1000)
        shape = f"m 0 0 l {bar_w} 0 l {bar_w} {bar_h} l 0 {bar_h}"
        tags = _tag("an6", f"pos({xr:.0f},{bar_y})", "p1", f"1c{_bgr(accent)}", "bord0", "shad0", "fscx0", "fscy100",
                    f"t(0,{open_ms},0.5,{BS}fscx100)", f"fad(0,{fade_out})", f"t({max(0, hold_end_ms - fade_out)},{hold_end_ms},{BS}fscx94)")
        ev.append(f"Dialogue: 1,{_ts(bar_start)},{_ts(t_end)},{style_name},,0,0,0,,{tags}{shape}")
    return style, ev


def measure(title, fonts_dir, font="Suez One", ref=100):
    """רוחב הכותרת ביחידות "לכל פיקסל של גודל פונט": (רוחב שורה אחת, הרוחב של השורה הרחבה בחלוקה המאוזנת לשתיים).
    משמש את title_auto.py לבחירת גודל שממלא את הרוחב. אותה מדידה כמו ב-title_events (PIL + תיקון גובה השורה של libass)."""
    words = [w.replace("*", "") for w in title.split() if w]
    pil = _font(fonts_dir, font, ref)
    if not pil or not words:
        n = sum(len(w) for w in words) + max(0, len(words) - 1)
        return n * 0.55, n * 0.55 / 2
    asc, desc = pil.getmetrics(); scale = ref / max(1, asc + desc)
    ww = [pil.getlength(w) * scale for w in words]; sp = pil.getlength(" ") * scale
    one = sum(ww) + sp * (len(ww) - 1)
    two, best = one, None
    for k in range(1, len(ww)):   # אותו כלל כמו ב-title_events: החלוקה עם ההפרש הקטן ביותר בין השורות
        a = sum(ww[:k]) + sp * (k - 1); b = sum(ww[k:]) + sp * (len(ww) - k - 1)
        if best is None or abs(a - b) < best:
            best = abs(a - b); two = max(a, b)
    return one / ref, two / ref
