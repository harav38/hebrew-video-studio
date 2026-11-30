# -*- coding: utf-8 -*-
"""למידה מתיקונים ידניים: כל תיקון "שגוי => נכון" שהמשתמש אישר לסרטון נכנס לקובץ הלקחים של תיקון התמלול
(video-pipeline\\transcript-lessons.txt), ומשם להוראת המערכת של Claude בתיקון האוטומטי של הסרטונים הבאים.
כך המודל "לומד" מכל יום: שגיאה שתוקנה ידנית פעם אחת לא אמורה לחזור.

שימוש: python learn_fixes.py <קובץ-תיקונים> [--title "<כותרת הסרטון>"] [--dry-run]
- halacha_auto.py קורא לזה לבד בכל ריצה עם --extra-fixes.
- בסשן ידני (apply_fixes.py ישירות): להריץ ידנית אחרי אישור המשתמש.
- רק תיקון של מילה בודדת נכנס לבד ככלל. מילה בודדת שנראית כמו צורה אחרת של מילה תקינה (קיצור או הארכה של אותה מילה,
  או מילה של עד 3 אותיות) לא נכנסת לבד: כלל גורף כזה מקלקל את המילה התקינה בכל מקום אחר. היא נרשמת כהערה, ומי שבודק
  מנסח אותה כביטוי מלא (המילה עם שכנותיה) לפני שהיא הופכת לכלל.
- שורות @skip / @add אינן לקחים ומדולגות. תיקון שכבר קיים בקובץ (אותו צד שמאל) לא נכנס שוב.
- לפני כל כתיבה: גיבוי של קובץ הלקחים (.bak-<תאריך>, אחד ליום), ואחרי הכתיבה עותק לקובץ משותף,
  אם הוגדר כזה (paths.lessons_shared_copy בהגדרות; ריק = בלי עותק).
"""
import os, sys, argparse, datetime, shutil, re

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import cfg  # noqa: E402
LESSONS = os.path.join(os.path.dirname(HERE), "transcript-lessons.txt")
SHARED_COPY = cfg("paths.lessons_shared_copy", "")   # נתיב מלא לעותק משותף של קובץ הלקחים; ריק = בלי עותק
MAX_LESSON_LINES = 400  # מעבר לזה הוראת המערכת מתארכת מדי; אז מאחדים ידנית (לא אוטומטית)


def norm(s):
    return re.sub(r"\s+", " ", s.strip().strip('"').strip())


def risky_single(l, r):
    """מילה בודדת שכלל גורף עליה מסוכן: הצד השגוי קצר מאוד, או שהוא והתיקון הם אותה מילה בתוספת או בהשמטת אותיות בסוף
    (כנראה צורה תקינה של מילה, שהייתה שגויה רק בהקשר של אותו משפט)."""
    a, b = l.strip('",.;:!?'), r.strip('",.;:!?')
    if len(a) <= 3:
        return True
    return len(r.split()) == 1 and a != b and (a.startswith(b) or b.startswith(a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fixes")
    ap.add_argument("--title", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    pairs = []
    for line in open(a.fixes, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("@"):
            continue
        if "=>" in line:
            l, r = line.split("=>", 1)
            l, r = norm(l), norm(r)
            if l and r and l != r:
                pairs.append((l, r))
    if not pairs:
        print("אין תיקוני 'שגוי => נכון' בקובץ, אין מה ללמוד")
        return 0

    existing = open(LESSONS, encoding="utf-8").read() if os.path.exists(LESSONS) else ""
    known_left = set()
    for m in re.finditer(r'"([^"\n]+)"\s*=>\s*"([^"\n]+)"', existing):
        known_left.add(norm(m.group(1)))
    new = [(l, r) for l, r in pairs if l not in known_left]
    # בלי כפילויות בתוך אותה ריצה
    seen, uniq = set(), []
    for l, r in new:
        if l not in seen:
            seen.add(l); uniq.append((l, r))
    if not uniq:
        print(f"כל {len(pairs)} התיקונים כבר בקובץ הלקחים, אין חדש")
        return 0
    if existing.count("\n") > MAX_LESSON_LINES:
        print(f"קובץ הלקחים ארוך מ-{MAX_LESSON_LINES} שורות; לא נוספו {len(uniq)} תיקונים. צריך איחוד ידני של הקובץ")
        return 2

    today = datetime.date.today().strftime("%d.%m.%Y")
    header = f"# {today}, נלמד אוטומטית מתיקונים ידניים שהמשתמש אישר" + (f' (סרטון "{a.title}")' if a.title else "") + ":"
    # רק תיקון של מילה בודדת (שיבוש של מנוע התמלול: "מדרבל" => "מדרבן") נכנס לבד ככלל להוראת המערכת.
    # תיקון של שתי מילים ומעלה תלוי בדרך כלל בהקשר של אותו סרטון ("באמת באמת" => "באמת", "העביר מיד" => "הביאו מיד"), וככלל גורף
    # הוא מזיק לכל התמלולים הבאים (גם לשיעורים). הוא נרשם כהערה (#) לבדיקת אדם: מי שרוצה שיהפוך לכלל מוריד את ה-# בסשן.
    # מילה בודדת שעלולה להיות מילה תקינה (risky_single) גם היא לא נכנסת לבד: כלל כזה שנלמד פעם אחת היה מקלקל צירוף תקין נפוץ.
    # מנסחים אותה ידנית כביטוי מלא.
    rules = [(l, r) for l, r in uniq if len(l.split()) == 1 and not risky_single(l, r)]
    risky = [(l, r) for l, r in uniq if len(l.split()) == 1 and risky_single(l, r)]
    context = [(l, r) for l, r in uniq if len(l.split()) > 1]
    body = "\n".join([f'- "{l}" => "{r}"' for l, r in rules] +
                     [f'#   (מילה בודדת שעלולה להיות מילה תקינה, לא נכנס להוראה; לנסח כביטוי מלא עם המילים שלידה) "{l}" => "{r}"' for l, r in risky] +
                     [f'#   (תלוי הקשר, לא נכנס להוראה; להפוך לכלל רק אחרי בדיקה) "{l}" => "{r}"' for l, r in context])
    addition = ("" if existing.endswith("\n") or not existing else "\n") + header + "\n" + body + "\n"
    if a.dry_run:
        print("dry-run, היה נוסף:\n" + addition)
        return 0

    if os.path.exists(LESSONS):
        bak = LESSONS + ".bak-" + datetime.date.today().isoformat()
        if not os.path.exists(bak):
            shutil.copy2(LESSONS, bak)
    with open(LESSONS, "a", encoding="utf-8", newline="") as f:
        f.write(addition)
    msg = f"נלמדו {len(uniq)} תיקונים חדשים לקובץ הלקחים" + (f" ({len(pairs) - len(uniq)} כבר היו)" if len(pairs) != len(uniq) else "")
    try:
        if not SHARED_COPY:
            pass
        elif os.path.isdir(os.path.dirname(SHARED_COPY)):
            shutil.copy2(LESSONS, SHARED_COPY)
            msg += "; העותק המשותף עודכן"
        else:
            msg += "; התיקייה המשותפת לא זמינה, העותק לא עודכן"
    except Exception as e:
        msg += f"; העתקה לתיקייה המשותפת נכשלה: {e}"
    print(msg)
    for l, r in uniq:
        print(f'  "{l}" => "{r}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
