# -*- coding: utf-8 -*-
"""בונה את דוח המיון והתמלולים המתוקנים של יום צילום (HTML) ומעתיק תמלול מתוקן לכל תיקיית טייק.
הנושאים: TOPICS ב-reels_config.py של הצילום. הפלט: shoot_day.out_dir."""
import html, json, os, re, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shoot_common import OUT, takes_dir, transcripts_dir, load_shoot_config  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
TR = transcripts_dir()
T = takes_dir()
os.makedirs(OUT, exist_ok=True)

# נושא, קליפ ראשי, טווח הדיבור לרילס (שניות), הערת התוכנית, שאלות על מילים לא ברורות: מ-reels_config.py של הצילום
_C = load_shoot_config()
TOPICS = _C.TOPICS
SHOOT = getattr(_C, "SHOOT", {})
STAMP = SHOOT.get("date", "")

TS = re.compile(r"^\[(\d+):(\d+)\]\s*(.*)$")


def lines_of(clip, a, b):
    p = os.path.join(TR, clip, f"{clip}.transcript.fixed.txt")
    out = []
    for ln in open(p, encoding="utf-8").read().splitlines():
        m = TS.match(ln.strip())
        if not m:
            continue
        t = int(m.group(1)) * 60 + int(m.group(2))
        if a <= t <= b:
            out.append((f"{int(m.group(1))}:{m.group(2)}", m.group(3).replace("‫", "").replace("‬", "")))
    return out


sync = {r["cam1"]: r for r in json.load(open(os.path.join(T, "מפת-סנכרון.json"), encoding="utf-8"))}
plan = json.load(open(os.path.join(T, "מפת-טייקים.json"), encoding="utf-8"))

sections = []
for title, clip, a, b, note, qs in TOPICS:
    ls = lines_of(clip, a, b)
    row = next(r for r in plan if r["cam1"] == clip)
    d = os.path.join(T, row["topic"], *row["take"].split("/"))
    shutil.copy2(os.path.join(TR, clip, f"{clip}.transcript.fixed.txt"), os.path.join(d, "תמלול-מתוקן.txt"))
    dur = (ls[-1][0], ls[0][0])
    body = "".join(f'<p><span class="t">{html.escape(t)}</span>{html.escape(x)}</p>' for t, x in ls)
    q = "".join(f"<li>{html.escape(x)}</li>" for x in qs)
    s = sync[clip]
    sections.append(f"""
<section>
  <h2>{html.escape(title)}</h2>
  <div class="meta">{html.escape(note)}<br>קבצים: מצלמה 1 {clip} · מצלמה 2 {s['cam2']} · מצלמה 2 מתחילה {s['cam2_starts_at_cam1_sec']:+.2f} שניות ביחס למצלמה 1</div>
  <div class="q"><b>מילים לבדיקה שלך ({len(qs)})</b><ul>{q}</ul></div>
  <div class="tx">{body}</div>
</section>""")

rows = "".join(
    f"<tr><td>{html.escape(r['topic'])}</td><td>{html.escape(r['take'] or '-')}</td><td>{r['cam1'] or '-'}</td><td>{r['cam2'] or '-'}</td><td>{html.escape(r['note'])}</td></tr>"
    for r in plan)

doc = f"""<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(SHOOT.get("label", "יום צילום"))} - מיון ותמלולים</title>
<style>
:root{{--bg:#fbf8f2;--card:#fff;--ink:#22201c;--mut:#6d665b;--acc:#9a6b12;--line:#e7dfd0;--warn:#fff4d6}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:18px/1.7 Heebo,Assistant,Arial,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:20px 16px 60px}}
h1{{font-size:30px;margin:8px 0 4px}}h2{{font-size:23px;margin:0 0 6px;color:var(--acc)}}
.box,section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:16px 0}}
.meta{{color:var(--mut);font-size:15px;margin-bottom:10px}}
.q{{background:var(--warn);border-radius:10px;padding:10px 14px;margin:10px 0;font-size:16px}}.q ul{{margin:6px 0 0;padding-inline-start:20px}}
.tx p{{margin:2px 0}}.t{{display:inline-block;min-width:48px;color:var(--mut);font-size:13px;direction:ltr}}
table{{width:100%;border-collapse:collapse;font-size:14px}}td,th{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:right;vertical-align:top}}
.scroll{{overflow-x:auto}}ol{{padding-inline-start:22px}}
</style></head><body><main>
<h1>{html.escape(SHOOT.get("label", "יום צילום"))} {html.escape(STAMP)}: מיון טייקים ותמלולים מתוקנים</h1>
<div class="box"><b>בקיצור</b>
<ol>
<li>{len(plan)} שורות במפת הטייקים, {len(TOPICS)} נושאים עם טייק טוב. הכל מסודר בתיקיות, והטייקים שנפסלו בתיקיית "נפסלו" בתוך כל נושא.</li>
<li>{html.escape(SHOOT.get("cameras_note", ""))}</li>
<li>למטה הטקסט המתוקן של הטייקים הטובים. בכל נושא מסומנות מילים שלא פוענחו בוודאות.</li>
</ol>
<b>מה אני צריך ממך:</b> לעבור על "מילים לבדיקה" בכל נושא ולכתוב לי מה נכון. לא צורבים כתוביות לפני האישור שלך.
</div>
{''.join(sections)}
<div class="box"><h2>מפת הקבצים המלאה</h2><div class="scroll"><table><tr><th>נושא</th><th>תיקייה</th><th>מצלמה 1</th><th>מצלמה 2</th><th>הערה</th></tr>{rows}</table></div></div>
</main></body></html>"""
p = os.path.join(OUT, f"מיון-ותמלולים-יום-צילום-{STAMP or 'דוח'}.html")
open(p, "w", encoding="utf-8").write(doc)
print(p, len(doc))
