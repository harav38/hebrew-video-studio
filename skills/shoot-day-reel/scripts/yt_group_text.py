# -*- coding: utf-8 -*-
"""yt_group_text.py - לכל רילס של יום הצילום: הטקסט הסופי של הכתוביות, ביו לרשתות (write_bio.py של הצינור), והודעה לקבוצה
(כותרת + ביו + תמלול הכתוביות + הוראת תיקון). לא שולח כלום: רק כותב קבצים לתיקיית העבודה (shoot_day.render_dir)\\<מפתח>\\ (final-text.txt, bio.txt, group-msg.txt).
שימוש: python -I yt_group_text.py [מפתח ...] [--no-bio]"""
import os, sys, re, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shoot_common import WORK as ROOT, LABEL as SHOOT_LABEL, load_shoot_config  # noqa: E402
_C = load_shoot_config()
REELS = _C.REELS

ORDER = list(getattr(_C, "ORDER", None) or REELS)
LABEL = {k: r.get("label", k) for k, r in REELS.items()}
HOWTO = ("✏️ מצאתם טעות בכתוביות? משיבים (ריפליי) על ההודעה הזו וכותבים:\n"
         "המילים השגויות => המילים הנכונות\n"
         "אפשר כמה תיקונים, כל אחד בשורה משלו. גם הערה על התיאור אפשר לכתוב כאן.")


def reel_text(key):
    d = json.load(open(os.path.join(ROOT, key, "final.transcript.json"), encoding="utf-8"))
    words = [w for w in d["words"] if not w.get("drop") and not w.get("removed")]
    txt = " ".join((w.get("text") or w.get("word") or "").strip() for w in words)
    txt = re.sub(r"\s+", " ", txt).strip()
    # פסקה חדשה אחרי סוף משפט, כדי שיהיה קל לקרוא ולצטט בוואטסאפ
    sents = re.split(r"(?<=[.?!])\s+", txt)
    paras, cur = [], ""
    for s in sents:
        cur = (cur + " " + s).strip()
        if len(cur) > 220:
            paras.append(cur); cur = ""
    if cur:
        paras.append(cur)
    return "\n\n".join(paras)


def reel_lines(key):
    """שורות ממוספרות כמו באפיק הסרטון היומי: שורה נגמרת בסוף משפט, או בפסיק אחרי 6 מילים, או אחרי 12 מילים.
    מחזיר [(טקסט, [מזהי מילים])]; נשמר ב-lines.json כדי שתיקון לפי מספר שורה יידע אילו מילים להחליף."""
    d = json.load(open(os.path.join(ROOT, key, "final.transcript.json"), encoding="utf-8"))
    lines, cur = [], []
    for w in d["words"]:
        t = (w.get("text") or "").strip()
        if not t:
            continue
        cur.append((t, w.get("id")))
        if t[-1] in ".?!" or (t[-1] in ",;:" and len(cur) >= 6) or len(cur) >= 12:
            lines.append(cur); cur = []
    if cur:
        lines.append(cur)
    return [(" ".join(t for t, _ in l), [i for _, i in l]) for l in lines]


LINES_HOWTO = ("✏️ לתיקון כתוביות: משיבים (ריפליי) על ההודעה הזו עם מספר השורה והנוסח הנכון, למשל:\n"
               "3. הנוסח הנכון של השורה\n"
               "או: המילים השגויות => המילים הנכונות")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_bio = "--no-bio" in sys.argv
    keys = args or ORDER
    for key in keys:
        rcfg = REELS[key]
        title = rcfg["title"].replace("|", " ")
        work = os.path.join(ROOT, key)
        text = reel_text(key)
        open(os.path.join(work, "final-text.txt"), "w", encoding="utf-8").write(text)
        bio_path = os.path.join(work, "bio.txt")
        bio = open(bio_path, encoding="utf-8").read().strip() if os.path.exists(bio_path) else ""
        if not bio and not no_bio:
            from write_bio import write_bio
            bio = (write_bio(text, title, SHOOT_LABEL + ", " + str(getattr(_C, "SHOOT", {}).get("date", ""))) or "").strip()
            if bio:
                open(bio_path, "w", encoding="utf-8").write(bio)
        msg = f"*{title}*\n{LABEL[key]}\n\n" + (bio + "\n\n" if bio else "") + "-----\n📝 *הכתוביות ברילס:*\n\n" + text + "\n\n" + HOWTO
        open(os.path.join(work, "group-msg.txt"), "w", encoding="utf-8").write(msg)
        ln = reel_lines(key)
        json.dump([{"n": i + 1, "text": t, "ids": ids} for i, (t, ids) in enumerate(ln)],
                  open(os.path.join(work, "lines.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        open(os.path.join(work, "group-lines.txt"), "w", encoding="utf-8").write(
            f"📝 *תמלול הכתוביות: {title}*\n{LABEL[key]}\n\n" + "\n".join(f"{i + 1}. {t}" for i, (t, _) in enumerate(ln)) + "\n\n" + LINES_HOWTO)
        print(f"{key}: טקסט {len(text)} תווים, ביו {len(bio)} תווים", flush=True)


if __name__ == "__main__":
    main()
