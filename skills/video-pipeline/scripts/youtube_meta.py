# -*- coding: utf-8 -*-
"""פרקים והגדרות יוטיוב לשיעור מלא, מהתמלול .
שימוש: python youtube_meta.py lecture.transcript.json --chapters chapters.txt --title "..." [--desc desc.txt] [--tags "א,ב,ג"]
       [--out "הגדרות-יוטיוב.md"] [--video "שם הקובץ.mp4"] [--playlist "..."]
chapters.txt: שורה לכל פרק: "ביטוי כפי שנאמר | כותרת הפרק" (10-16 פרקים לשיעור; הפרק הראשון תמיד מ-0:00).
  הביטוי נמצא בתמלול עם anchor.py (מונוטוני: כל פרק אחרי הקודם). ביטוי שלא נמצא = שגיאה מפורשת, לא ניחוש.
בדיקות יוטיוב: כותרת עד 100 תווים, תיאור עד 5000, תגיות עד 500 תווים ביחד, פרק ראשון ב-0:00, כל פרק 10 שניות לפחות
(יוטיוב מתעלם מפרקים קצרים), לפחות 3 פרקים. קטגוריה: Education (27).
פלט: קובץ md להעתק-הדבק (כותרת, תיאור עם רשימת הפרקים, תגיות, הגדרות) + youtube.json ליד."""
import os, sys, argparse, json
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from anchor import find_phrase, context
TITLE_MAX, DESC_MAX, TAGS_MAX, CHAPTER_MIN = 100, 5000, 500, 10
ap = argparse.ArgumentParser(); ap.add_argument("transcript"); ap.add_argument("--chapters", required=True); ap.add_argument("--title", required=True)
ap.add_argument("--desc", help="קובץ טקסט עם התיאור (בלי הפרקים; הם נוספים)"); ap.add_argument("--tags", default="")
ap.add_argument("--out"); ap.add_argument("--video", default=""); ap.add_argument("--playlist", default=""); ap.add_argument("--kids", action="store_true")
a = ap.parse_args()
t = load_json(a.transcript); words = t["words"]; dur = t.get("duration") or max(w["end"] for w in words)


def stamp(sec):
    sec = int(sec); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


chapters, prev, problems = [], 0.0, []
for ln in open(a.chapters, encoding="utf-8"):
    ln = ln.strip()
    if not ln or ln.startswith("#") or "|" not in ln:
        continue
    phrase, title = [x.strip() for x in ln.split("|", 1)]
    if not chapters and phrase in ("0", "0:00", "התחלה", ""):
        chapters.append({"start": 0.0, "title": title, "phrase": phrase}); continue
    hits = find_phrase(words, phrase, prev)
    if not hits:
        raise SystemExit(f"הביטוי של הפרק «{title}» לא נמצא בתמלול אחרי {stamp(prev)}: «{phrase}». להעתיק 2-3 מילים כפי שהן בתמלול.")
    s = hits[0][0]
    if not chapters:
        chapters.append({"start": 0.0, "title": title, "phrase": phrase})
        if s > 1.0:
            problems.append(f"הפרק הראשון «{title}» נמצא ב-{stamp(s)}; יוטיוב דורש פרק ראשון מ-0:00, לכן הוא הוזז ל-0:00")
    else:
        chapters.append({"start": round(s, 2), "title": title, "phrase": phrase})
    prev = s
for i, c in enumerate(chapters):
    c["end"] = chapters[i + 1]["start"] if i + 1 < len(chapters) else dur
    c["said"] = context(words, c["start"]) if c["start"] > 0 else "(תחילת הסרטון)"
if len(chapters) < 3:
    problems.append("פחות מ-3 פרקים: יוטיוב לא מציג פרקים")
short = [c["title"] for c in chapters if c["end"] - c["start"] < CHAPTER_MIN]
if short:
    problems.append(f"פרקים קצרים מ-{CHAPTER_MIN} שניות (יוטיוב מתעלם מהם): {short}")
desc_body = open(a.desc, encoding="utf-8").read().strip() if a.desc else ""
stamps = "\n".join(f"{stamp(c['start'])} {c['title']}" for c in chapters)
desc = (desc_body + "\n\n" if desc_body else "") + "פרקים:\n" + stamps + "\n"
tags = [x.strip() for x in a.tags.split(",") if x.strip()]
if len(a.title) > TITLE_MAX:
    problems.append(f"הכותרת {len(a.title)} תווים, המקסימום {TITLE_MAX}")
if len(desc) > DESC_MAX:
    problems.append(f"התיאור {len(desc)} תווים, המקסימום {DESC_MAX}")
if len(",".join(tags)) > TAGS_MAX:
    problems.append(f"התגיות {len(','.join(tags))} תווים ביחד, המקסימום {TAGS_MAX}")
out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.transcript)), "הגדרות-יוטיוב.md")
md = f"""# {a.title} - הגדרות יוטיוב

## קובץ הסרטון
{a.video or '-'}

## כותרת ({len(a.title)}/{TITLE_MAX} תווים)
{a.title}

## תיאור ({len(desc)}/{DESC_MAX} תווים; להעתיק כמו שהוא, כולל הפרקים)
{desc}
## תגיות ({len(','.join(tags))}/{TAGS_MAX} תווים)
{', '.join(tags) if tags else '-'}

## הגדרות
- קטגוריה: Education (חינוך)
- שפת הסרטון והכתוביות: עברית
- מיועד לילדים: {'כן' if a.kids else 'לא'}
- פלייליסט: {a.playlist or '-'}

## טבלת ביקורת: מה נאמר בתחילת כל פרק (לקרוא לפני ההעלאה; ▶ = נקודת הפרק)
| זמן | פרק | מה נאמר שם |
|---|---|---|
""" + "\n".join(f"| {stamp(c['start'])} | {c['title']} | {c['said']} |" for c in chapters) + "\n"
if problems:
    md += "\n## בעיות לתיקון לפני ההעלאה\n" + "\n".join(f"- {p}" for p in problems) + "\n"
open(out, "w", encoding="utf-8").write(md)
save_json({"title": a.title, "description": desc, "tags": tags, "category_id": 27, "language": "he", "audience_kids": a.kids,
           "playlist": a.playlist, "video": a.video, "chapters": chapters}, os.path.splitext(out)[0] + ".json")
print(f"פרקים: {len(chapters)} · {out}" + ("\nבעיות: " + "; ".join(problems) if problems else "\nכל מגבלות יוטיוב בסדר"))
