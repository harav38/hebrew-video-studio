# -*- coding: utf-8 -*-
"""בניית קובץ כתוביות ASS מתמלול (אחרי תיקונים).
סגנונות: lines = שורות קלאסיות (הלכה יומית); karaoke = קבוצות של עד 3 מילים, המילה הנאמרת מודגשת (רילס).
שימוש: python captions.py transcript.json --style karaoke --w 1080 --h 1920 --font Heebo --size 92 --title "כותרת" --out captions.ass
(לפי captions.py של editonny, מותאם לעברית) סגנון karaoke:
  - רוחב הקבוצה נמדד בפונט האמיתי (PIL על קובץ ה-ttf מתיקיית fonts, במשקל Bold, +8% להדגשה), לא בספירת תווים.
  - שבירה קשה: הפסקה של 0.35 שניות, סוף משפט (.?!:), פסיק, או תפר של tighten/cut (cuts בתמלול).
  - מילת קישור עברית (של, את, על, אל, עם, כי, זה, מה, גם, רק...) לא נשארת תלויה בסוף קבוצה: עוברת לקבוצה הבאה.
  - מילה יתומה שסוגרת משפט מושכת מילים מהקבוצה הקודמת; קבוצה של מילה אחת קצרה מ-0.25 שניות מתמזגת עם שכנה.
  - מינימום 40ms למילה ו-70ms להדגשה; הקבוצה נשארת על המסך עד הבאה אם הרווח עד 0.6 שניות, אחרת עוד 0.3.
  - עדיף להעביר תמלול אחרי align_words.py (תחילת כל מילה לפי גל השמע), כך שההדגשה נדלקת כשהמילה נשמעת.
סגנון lines לא שונה (האפיק החי של ההלכה).
לפני בניית הכתוביות, בשני הסגנונות (דולק תמיד):
  - מספר שהתמלול פיצל מתחבר חזרה: "ש" + "-99" + ".9" → "ש-99.9", "100" + ",000" → "100,000", "20" + "%" → "20%".
    בלי זה כל חלק קיבל רווח וכיוון משלו ("000, 100", "5. 3") והמספר נחתך בין שתי כתוביות. תמלול בלי מספר מפוצל יוצא זהה לקודם.
  - מילת היסוס ברורה יורדת מהכתוביות (השמע לא משתנה): "אמ/אממ" תמיד; "אה/אהה" רק עם שלוש נקודות או בלי פיסוק בכלל.
    "אה," ו"אה?" נשארות, כי בדיבור הן לעיתים תוכן ("אמרו, אה, שזה בסדר", "מוזר, אה?"). ביטול: --keep-fillers.
    הרשימה נבדקה על דובר אחד. לא מרחיבים אותה (למשל "כאילו") בלי לבדוק קודם תמלולים של הדובר.
  - --look (רק karaoke, כבוי כברירת מחדל): soft = צל רך במקום קו מתאר; box = רקע כהה מעוגל מאחורי הקבוצה;
    oneword = מילה אחת גדולה עם כניסה קופצת (לפתיחת רילס; לא מומלץ כברירת מחדל, קופצני).
  - --question (כבוי כברירת מחדל): כרטיס שאלה בפתיחה במקום הכותרת; --title-pop-size: גודל הכותרת מ-title_auto.py place."""
import os, sys, argparse, glob, re
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser()
ap.add_argument("transcript"); ap.add_argument("--style", choices=["lines", "karaoke"], default="lines")
ap.add_argument("--w", type=int, default=1080); ap.add_argument("--h", type=int, default=1920)
ap.add_argument("--font", default="Heebo"); ap.add_argument("--size", type=int, default=0)
ap.add_argument("--color", default="FFFFFF"); ap.add_argument("--highlight", default="FFD400")
ap.add_argument("--outline", type=int, default=0); ap.add_argument("--margin-v", type=int, default=0)
ap.add_argument("--max-chars", type=int, default=0); ap.add_argument("--group", type=int, default=3, help="מקסימום מילים בקבוצה (karaoke)")
ap.add_argument("--title", default=""); ap.add_argument("--title-font", default="Secular One"); ap.add_argument("--title-size", type=int, default=0)
ap.add_argument("--title-color", default="FFFFFF"); ap.add_argument("--title-box", default="1A1A1A")
ap.add_argument("--title-style", choices=["pop", "lower", "box"], default="pop", help="lower = שליש תחתון עם עלייה עדינה בפתיחה ; box = תיבה למעלה (הישן)")
ap.add_argument("--title-dur", type=float, default=5.0, help="כמה שניות הכותרת נשארת (pop/lower)")
ap.add_argument("--title-bottom", type=float, default=0.60, help="pop: איפה התחתית של הכותרת, כחלק מהגובה (0.60 = שליש תחתון, לפי הערות הצוות; 0.21 = מעל הראש)")
ap.add_argument("--title-pop-size", type=int, default=0, help="pop: גודל הכותרת בפיקסלים (0 = 6.2%% מהגובה). הערך המומלץ מגיע מ-title_auto.py place")
ap.add_argument("--question", default="", help="כרטיס שאלה בפתיחה: כרטיס לבן מעוגל עם השאלה, מחליף את הכותרת. רק נוסח שהמשתמש אישר, לא ממציאים שאלה. כבוי כברירת מחדל")
ap.add_argument("--question-at", type=float, default=0.4); ap.add_argument("--question-dur", type=float, default=5.0)
ap.add_argument("--question-label", default=cfg("captions.question_label", "שאלה"), help="התווית הקטנה בראש כרטיס השאלה (captions.question_label בהגדרות)")
ap.add_argument("--question-accent", default=cfg("captions.question_accent", "E6E1D6"), metavar="RRGGBB", help="צבע הרקע של התווית בכרטיס השאלה (captions.question_accent בהגדרות)")
ap.add_argument("--question-pos", choices=["lower", "top"], default="lower", help="lower = שליש תחתון במקום הכותרת (ברירת המחדל; לא מכסה את הראש); top = למעלה, רק כשיש מקום מעל הראש")
ap.add_argument("--out", required=True); ap.add_argument("--offset", type=float, default=0.0)
ap.add_argument("--side-margin", type=int, default=90, help="שוליים מכל צד (karaoke), כמו האזור הבטוח של 9:16")
ap.add_argument("--keywords", default="", help="מילות מפתח מופרדות בפסיק שנשארות בצבע ההדגשה גם כשלא נאמרות (karaoke); תחילית אחת מותרת")
ap.add_argument("--look", choices=["classic", "soft", "box", "oneword"], default="classic", help="עיצוב לקריוקי (כבוי כברירת מחדל): soft = צל רך, box = רקע כהה מעוגל, oneword = מילה אחת גדולה (קופצני, לא מומלץ כברירת מחדל)")
ap.add_argument("--keep-fillers", action="store_true", help="להשאיר מילות היסוס (אה..., אממ) בכתוביות")
a = ap.parse_args()
t = load_json(a.transcript); words = [w for w in t["words"] if w["text"]]

# ---------- ניקוי לפני בניית הכתוביות: חיבור מספרים מפוצלים והורדת מילות היסוס ----------
FILL_ALWAYS = {"אמ", "אממ", "אמממ"}; FILL_SOFT = {"אה", "אהה", "אההה"}
PUNCT = '",.;:!?()…'


def _is_filler(x):
    core = x.strip(PUNCT)
    if core in FILL_ALWAYS:
        return True
    return core in FILL_SOFT and (x == core or "..." in x or "…" in x)


def _joins_prev(prev, x):
    """האם x הוא המשך של מספר שהתמלול פיצל מהמילה הקודמת."""
    if re.match(r"^-\d", x):  # "ב" + "-90", "24" + "-7", "F" + "-16"
        core = prev.strip('"')
        return bool(re.search(r"[0-9A-Za-z]$", prev)) or (len(core) <= 2 and bool(re.fullmatch(r"[א-ת]+", core)))
    if re.match(r"^[,.]\d", x) or re.fullmatch(r"%[,.;:!?]*", x):  # "100" + ",000", "3" + ".5", "20" + "%"
        return prev[-1:].isdigit()
    return False


n_join = n_fill = 0
clean = []
for w in words:
    x = w["text"].strip()
    if clean and _joins_prev(clean[-1]["text"].strip(), x) and w["start"] - clean[-1]["end"] < 1.0:
        p = dict(clean[-1]); p["text"] = p["text"].rstrip() + x; p["end"] = max(p["end"], w["end"]); clean[-1] = p
        n_join += 1; continue
    if not a.keep_fillers and _is_filler(x):
        # פיסוק של סוף משפט שהיה צמוד למילת ההיסוס עובר למילה שלפניה, כדי שהשבירה לכתוביות לא תשתנה
        if clean and x[-1:] in ".?!" and "..." not in x and clean[-1]["text"][-1:] not in PUNCT:
            p = dict(clean[-1]); p["text"] = p["text"] + x[-1]; clean[-1] = p
        n_fill += 1; continue
    clean.append(w)
words = clean

vertical = a.h > a.w
if a.look != "classic" and a.style != "karaoke":
    print("אזהרה: --look עובד רק בסגנון karaoke; ממשיך בעיצוב הרגיל"); a.look = "classic"
if a.look == "oneword":
    a.group = 1
size = a.size or (int(a.h * (0.085 if a.look == "oneword" else 0.045)) if a.style == "karaoke" else int(a.h * 0.032))
outline = a.outline or max(3, size // 14)
margin_v = a.margin_v or int(a.h * (0.27 if vertical else 0.08))
max_chars = a.max_chars or (34 if vertical else 42)
title_size = a.title_size or int(a.h * 0.038)


def bgr(hexrgb):  # RRGGBB -> &HAABBGGRR
    return f"&H00{hexrgb[4:6]}{hexrgb[2:4]}{hexrgb[0:2]}"


def ts(x):
    x = max(0.0, x + a.offset); h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def esc(s):
    return s.replace("{", "(").replace("}", ")")


def rtl(s):
    # עוטפים כל שורה ב-RLE..PDF כדי שפיסוק בסוף שורה יישאר בצד שמאל (libass מניח כיוון LTR)
    return "‫" + s + "‬"


hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {a.w}
PlayResY: {a.h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{a.font},{size},{bgr(a.color)},{bgr(a.highlight)},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},1,2,60,60,{margin_v},1
Style: Title,{a.title_font},{title_size},{bgr(a.title_color)},&H00FFFFFF,{bgr(a.title_box)},{bgr(a.title_box)},0,0,0,0,100,100,0,0,3,14,0,8,80,80,{int(a.h*0.12)},1
Style: TitleLower,{a.title_font},{int(title_size*1.25)},{bgr(a.title_color)},&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,{max(3, int(title_size*0.09))},3,2,70,70,{int(a.h*0.40)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
ev = []
pop_style = ""
if a.title and a.title_style == "pop":
    # כותרת מונפשת : Suez One, גדולה, מילה-מילה, מילת מפתח בצהוב, פס צהוב. הפירוט ב-title_fx.py
    import title_fx
    pop_style, pop_ev = title_fx.title_events(a.title, a.w, a.h, FONTS_DIR, dur=a.title_dur, bottom_frac=a.title_bottom, size=a.title_pop_size or None)
    ev.extend(pop_ev)
elif a.title and a.title_style == "box":
    end = t.get("duration") or (words[-1]["end"] + 1 if words else 5)
    ev.append(f"Dialogue: 1,{ts(0)},{ts(end)},Title,,0,0,0,,{rtl(esc(a.title))}")
elif a.title:
    # כותרת בשליש התחתון (התחתית ב-60% מהגובה, מעל הכתוביות), עולה 40px ונכנסת ב-fade של 0.4 שניות, נעלמת אחרי title-dur.
    # בלי תיבה: טקסט לבן עם קו מתאר דק וצל רך. הכותרת עולה בתחילת הסרטון בשליש התחתון באנימציה עדינה.
    y = a.h - int(a.h * 0.40); x = a.w // 2
    t0, t1 = 0.3, 0.3 + a.title_dur
    BS = chr(92)  # לוכסן אחורי: נבנה כך כדי שלא יתפרש כתו בריחה (\a = פעמון)
    tags = "{" + BS + "an2" + BS + "move(%d,%d,%d,%d,0,600)" % (x, y + 40, x, y) + BS + "fad(400,500)}"
    ev.append("Dialogue: 1,%s,%s,TitleLower,,0,0,0,,%s%s" % (ts(t0), ts(t1), tags, rtl(esc(a.title))))

if a.style == "lines":
    cue, cue_start, prev_end = [], None, None

    def flush(end):
        if cue:
            ev.append(f"Dialogue: 0,{ts(cue_start)},{ts(end)},Sub,,0,0,0,,{rtl(esc(' '.join(cue)))}")

    for w in words:
        txt = w["text"]; cand = " ".join(cue + [txt])
        gap = (w["start"] - prev_end) if prev_end is not None else 0
        ends_sentence = bool(cue) and cue[-1][-1:] in ".?!:"
        if cue and (len(cand) > max_chars or gap > 1.2 or ends_sentence or (w["start"] - cue_start) > 5.0):
            flush(min(prev_end + 0.25, w["start"])); cue, cue_start = [], None
        if not cue:
            cue_start = w["start"]
        cue.append(txt); prev_end = w["end"]
    flush(prev_end + 0.6 if prev_end is not None else 0)
else:
    # ---------- karaoke ----------
    PAUSE_BREAK, HOLD_GAP, TAIL_HOLD, MIN_WORD, MIN_HL, SHORT_GROUP = 0.35, 0.6, 0.3, 0.04, 0.07, 0.25
    WEAK = {"של", "את", "על", "אל", "עם", "כי", "זה", "זו", "זאת", "מה", "אם", "גם", "רק", "כל", "אז", "יש", "אין", "או", "אבל",
            "עד", "בין", "לפי", "כמו", "מי", "כבר", "עוד", "פה", "שם", "הרי", "אפילו", "ממש", "שלא", "שזה", "ש", "ה"}
    cuts = t.get("cuts", [])
    # מדידת רוחב בפונט האמיתי
    from PIL import ImageFont
    font_file = None
    key = a.font.replace(" ", "").lower()
    for f in glob.glob(os.path.join(FONTS_DIR, "*.ttf")):
        if os.path.basename(f).replace(" ", "").lower().startswith(key):
            font_file = f; break
    pil = None
    if font_file:
        try:
            pil = ImageFont.truetype(font_file, size)
            try:
                pil.set_variation_by_name("Bold")  # הסגנון Sub הוא Bold
            except Exception:
                pass
        except Exception:
            pil = None
    if pil is None:
        print(f"אזהרה: הפונט {a.font} לא נמצא ב-{FONTS_DIR}; הרוחב מוערך לפי תווים")
    # libass מגדיר "גודל פונט" כגובה השורה (ascent+descent), ו-PIL כגודל ה-em; ב-Heebo 86px של libass = 0.67 של PIL (נמדד:
    # ascent 91 + descent 37 = 128). בלי התיקון הרווחים בין המילים יצאו גדולים פי 2.5.
    ass_scale = 1.0
    if pil is not None:
        asc, desc = pil.getmetrics(); ass_scale = size / max(1, asc + desc)

    def width(txts):
        s = " ".join(txts)
        if pil is not None:
            return pil.getlength(s) * ass_scale * 1.08
        return len(s) * size * 0.5 * 1.08
    max_w = a.w - 2 * a.side_margin

    # 1. זמנים: מונוטוניים, מינימום 40ms למילה (whisper מחזיר לפעמים מילה שמתחילה לפני קודמתה; נבדק בפריים 0:55)
    for k, w in enumerate(words):
        if k and w["start"] < words[k - 1]["end"]:
            mid = (w["start"] + words[k - 1]["end"]) / 2
            words[k - 1]["end"] = round(max(words[k - 1]["start"] + MIN_WORD, mid), 3); w["start"] = words[k - 1]["end"]
        if w["end"] < w["start"] + MIN_WORD:
            w["end"] = round(w["start"] + MIN_WORD, 3)

    def hard_break(prev, cur):
        """סוף משפט, הפסקה או תפר: אף פעם לא באותה קבוצה."""
        if prev["text"][-1:] in ".?!:":
            return True
        if cur["start"] - prev["end"] >= PAUSE_BREAK:
            return True
        return any(prev["end"] - 0.02 <= c <= cur["start"] + 0.02 for c in cuts)

    def soft_break(prev, cur):
        """פסיק: שוברים רק אם כבר יש בקבוצה שתי מילים (בדיבור עברי מתומלל יש פסיק כמעט בכל נשימה; שבירה בכל פסיק = קבוצות של מילה אחת)."""
        return prev["text"][-1:] == ","

    # 2. קיבוץ חמדני עם שבירות קשות, רוחב אמיתי ומילות קישור
    groups, g = [], []
    k = 0
    while k < len(words):
        w = words[k]
        if g and (hard_break(g[-1], w) or (len(g) >= 2 and soft_break(g[-1], w)) or len(g) >= a.group or width([x["text"] for x in g] + [w["text"]]) > max_w):
            # מילת קישור בסוף הקבוצה עוברת לקבוצה הבאה (אם אין אחריה שבירה קשה ויש בקבוצה עוד מילה)
            if len(g) >= 2 and g[-1]["text"].strip('"') in WEAK and not hard_break(g[-1], w):
                w = g.pop(); groups.append(g); g = [w]; continue
            groups.append(g); g = []
        g.append(w); k += 1
    if g:
        groups.append(g)
    # 3. מילה יתומה שסוגרת משפט מושכת מילים מהקבוצה הקודמת (אם הרוחב מאפשר ואין ביניהן שבירה קשה)
    for i in range(1, len(groups)):
        cur, prev = groups[i], groups[i - 1]
        if len(cur) == 1 and cur[0]["text"][-1:] in ".?!" and len(prev) >= 2 and not hard_break(prev[-1], cur[0]):
            while len(prev) >= 2 and len(cur) < a.group and width([x["text"] for x in [prev[-1]] + cur]) <= max_w:
                cur.insert(0, prev.pop())
    # 4. קבוצה של מילה אחת מתמזגת עם הקודמת (גם מעבר לפסיק, לא מעבר לסוף משפט/הפסקה/תפר) אם יש מקום;
    #    מילה בודדת קצרה מ-0.25 שניות שאי אפשר לצרף אחורה מצטרפת קדימה
    merged = []
    for grp in groups:
        if merged and len(grp) == 1 and len(merged[-1]) < a.group and not hard_break(merged[-1][-1], grp[0]) \
                and width([x["text"] for x in merged[-1]] + [grp[0]["text"]]) <= max_w:
            merged[-1].extend(grp)
        else:
            merged.append(grp)
    groups = merged; merged = []
    i = 0
    while i < len(groups):
        grp = groups[i]
        if len(grp) == 1 and grp[0]["end"] - grp[0]["start"] < SHORT_GROUP and i + 1 < len(groups) and not hard_break(grp[0], groups[i + 1][0]) \
                and len(groups[i + 1]) < a.group and width([grp[0]["text"]] + [x["text"] for x in groups[i + 1]]) <= max_w:
            groups[i + 1].insert(0, grp[0]); i += 1; continue
        merged.append(grp); i += 1
    groups = [g for g in merged if g]
    # 5. אירועים: מילה-מילה בתוך הקבוצה, החזקה עד הקבוצה הבאה.
    # כל מילה = אירוע Dialogue נפרד עם \pos מחושב, לא שורה אחת עם תגיות באמצע: libass מריץ bidi לכל run בנפרד
    # (תגיות ההדגשה חותכות את השורה ל-3 runs) ומניח את ה-runs משמאל לימין, ולכן סדר המילים התהפך ("עושה בדיקת דם," הוצג
    # "בדיקת דם, עושה") והפיסוק קפץ לצד הלא נכון. לכן הפריסה מימין לשמאל מחושבת כאן,
    # כל מילה עטופה בעצמה ב-RLE/PDF (הפיסוק נשאר צמוד לה), והמילה המודגשת גדלה סביב המרכז שלה בלי להזיז את השכנות.
    hl = bgr(a.highlight); base = bgr(a.color)
    KEYS = set(k.strip() for k in a.keywords.split(",") if k.strip())

    def is_key(txt):
        c = txt.strip('",.;:!?()')
        return bool(KEYS) and (c in KEYS or (c[:1] in "ולהבמשכ" and c[1:] in KEYS))

    def word_w(txt, fs):
        if pil is not None:
            f = pil if fs == size else pil.font_variant(size=fs)
            return f.getlength(txt) * ass_scale
        return len(txt) * fs * 0.5

    y_c = a.h - margin_v - size * 0.5  # \an5: y = מרכז השורה; margin_v הוא התחתית כמו בסגנון Sub
    for i, grp in enumerate(groups):
        nxt_start = groups[i + 1][0]["start"] if i + 1 < len(groups) else None
        texts = [esc(g2["text"]) for g2 in grp]
        fs = size
        space = word_w(" ", fs) or fs * 0.25
        widths = [word_w(t_, fs) for t_ in texts]
        total = sum(widths) + space * (len(texts) - 1)
        if total > max_w:  # קבוצה רחבה מדי (נדיר אחרי מדידה): מקטינים את הפונט לקבוצה הזו
            fs = max(int(size * max_w / total), int(size * 0.6))
            space = word_w(" ", fs) or fs * 0.25
            widths = [word_w(t_, fs) for t_ in texts]
            total = sum(widths) + space * (len(texts) - 1)
        # המילה הראשונה בלוגית = הכי ימנית. מרכז כל מילה מימין לשמאל.
        x_right = (a.w + total) / 2
        centers, cum = [], 0.0
        for wd in widths:
            centers.append(x_right - cum - wd / 2); cum += wd + space
        fs_tag = f"\\fs{fs}" if fs != size else ""
        spans = []
        for k, w in enumerate(grp):
            start = w["start"]
            if k + 1 < len(grp):
                end = max(grp[k + 1]["start"], start + MIN_HL)
            else:
                end = w["end"] + TAIL_HOLD
                if nxt_start is not None:
                    end = nxt_start if nxt_start - w["end"] <= HOLD_GAP else min(end, nxt_start)
                end = max(end, start + MIN_HL)
            spans.append((start, end))
        if a.look == "box":
            # רקע כהה מעוגל מאחורי כל הקבוצה, מצויר ב-\p1 לפי הרוחב שנמדד; אירוע אחד לכל זמן הקבוצה
            px, bh, r = fs * 0.34, fs * 1.28, fs * 0.30
            x0, x1 = (a.w - total) / 2 - px, (a.w + total) / 2 + px
            y0, y1 = y_c - bh / 2, y_c + bh / 2
            path = ("m %d %d l %d %d b %d %d %d %d %d %d l %d %d b %d %d %d %d %d %d l %d %d b %d %d %d %d %d %d l %d %d b %d %d %d %d %d %d" % (
                x0 + r, y0, x1 - r, y0, x1, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1, y1, x1 - r, y1,
                x0 + r, y1, x0, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0, x0, y0, x0 + r, y0))
            ev.append(f"Dialogue: 0,{ts(spans[0][0])},{ts(spans[-1][1])},Sub,,0,0,0,,{{\\an7\\pos(0,0)\\bord0\\shad0\\1c&H141414&\\1a&H30&\\p1}}{path}")
        for k, w in enumerate(grp):
            start, end = spans[k]
            for j, txt in enumerate(texts):
                style = ("\\c" + hl + "\\fscx108\\fscy108") if j == k else ("\\c" + (hl if is_key(txt) else base))
                pos = f"\\an5\\pos({centers[j]:.0f},{y_c:.0f}){fs_tag}"
                if a.look == "soft":
                    # צל רך: שכבה תחתונה שחורה ומטושטשת (קו מתאר מטושטש), ומעליה הטקסט נקי בלי קו מתאר
                    grow = "\\fscx108\\fscy108" if j == k else ""
                    ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Sub,,0,0,0,,{{\\an5\\pos({centers[j]:.0f},{y_c + fs * 0.05:.0f}){fs_tag}{grow}\\bord{fs * 0.07:.1f}\\blur{fs * 0.10:.1f}\\shad0\\1c&H000000&\\3c&H000000&\\1a&H30&\\3a&H30&}}{rtl(txt)}")
                    ev.append(f"Dialogue: 1,{ts(start)},{ts(end)},Sub,,0,0,0,,{{{pos}\\bord0\\shad0{style}}}{rtl(txt)}")
                elif a.look == "box":
                    ev.append(f"Dialogue: 1,{ts(start)},{ts(end)},Sub,,0,0,0,,{{{pos}\\bord0\\shad0{style}}}{rtl(txt)}")
                elif a.look == "oneword":
                    style = "\\c" + (hl if is_key(txt) else base) + "\\fscx82\\fscy82\\t(0,90,\\fscx100\\fscy100)"
                    ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Sub,,0,0,0,,{{{pos}{style}}}{rtl(txt)}")
                else:
                    ev.append(f"Dialogue: 0,{ts(start)},{ts(end)},Sub,,0,0,0,,{{\\an5\\pos({centers[j]:.0f},{y_c:.0f}){fs_tag}{style}}}{rtl(txt)}")
q_note = ""
if a.question:
    # כרטיס שאלה: הפירוט ב-question_fx.py. הזמן לפי --offset כמו שאר האירועים של הכותרת (לא מוזז).
    import question_fx
    if a.title and a.question_pos == "lower" and a.title_style in ("pop", "lower") and a.title_bottom > 0.4:
        raise SystemExit("כרטיס השאלה והכותרת יושבים באותו מקום (שליש תחתון). הכרטיס מחליף את הכותרת: להריץ בלי --title, או עם כותרת מאחורי הדובר.")
    q_styles, q_ev, q_info = question_fx.question_events(a.question, a.w, a.h, FONTS_DIR, t0=a.question_at, dur=a.question_dur,
                                                         label=a.question_label, pos=a.question_pos, accent=a.question_accent)
    ev.extend(q_ev); pop_style = "\n".join([s for s in [pop_style] + q_styles if s])
    q_note = f", כרטיס שאלה ({q_info['lines']} שורות, {q_info['size']}px)"
if pop_style:
    hdr = hdr.replace("\n[Events]", "\n" + pop_style + "\n\n[Events]", 1)
with open(a.out, "w", encoding="utf-8-sig") as f:
    f.write(hdr + "\n".join(ev) + "\n")
print(f"כתוביות: {len(ev)} אירועים, סגנון {a.style}, פונט {a.font} {size}px" + (f", {len(groups)} קבוצות" if a.style == "karaoke" else "")
      + (f", חוברו {n_join} חלקי מספר" if n_join else "") + (f", ירדו {n_fill} מילות היסוס" if n_fill else "") + q_note + f" → {a.out}")
