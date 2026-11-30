# -*- coding: utf-8 -*-
"""דוח על תיקיית work\\: מה ישן, כמה שוקל, ואם התוצר כבר נמסר ל-3-מוכן. **לא מוחק** בלי --apply.
שימוש: python cleanup_work.py [--days 14] [--apply]
--apply מעביר תיקיות ישנות שהתוצר שלהן נמצא ב-3-מוכן לתיקייה work\\_ישן-YYYY-MM-DD\\ (לא מוחק; המשתמש מוחק משם כשרוצה).
"""
import os, sys, argparse, time, shutil, datetime
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("--days", type=int, default=14); ap.add_argument("--apply", action="store_true"); a = ap.parse_args()
now = time.time()
ready = set()
for fmt in ("הלכה יומית", "רילס", "שיעורים", "אירועים"):
    d = os.path.join(DRIVE_ROOT, fmt, "3-מוכן")
    for root, _, files in os.walk(d):
        for f in files:
            ready.add(os.path.splitext(f)[0].lower())
rows, total = [], 0
for name in sorted(os.listdir(WORK_ROOT)):
    p = os.path.join(WORK_ROOT, name)
    if not os.path.isdir(p) or name.startswith("_"):
        continue
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs if os.path.exists(os.path.join(r, f)))
    mtime = max([os.path.getmtime(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs] or [os.path.getmtime(p)])
    age = (now - mtime) / 86400
    mp4s = [os.path.splitext(f)[0].lower() for r, _, fs in os.walk(p) for f in fs if f.lower().endswith(".mp4")]
    delivered = any(m in ready for m in mp4s)
    rows.append((name, size, age, delivered)); total += size
old = [r for r in rows if r[2] > a.days]
old_ok = [r for r in old if r[3]]
print(f"work\\: {len(rows)} תיקיות, {total/2**30:.1f}GB. ישנות מ-{a.days} ימים: {len(old)} ({sum(r[1] for r in old)/2**30:.1f}GB), מהן עם תוצר ב-3-מוכן: {len(old_ok)} ({sum(r[1] for r in old_ok)/2**30:.1f}GB)")
print("\n| תיקייה | GB | גיל (ימים) | נמסר? |\n|---|---|---|---|")
for n, s, g, d in sorted(rows, key=lambda r: -r[1]):
    print(f"| {n} | {s/2**30:.2f} | {g:.0f} | {'כן' if d else 'לא'} |")
if a.apply and old_ok:
    dest = os.path.join(WORK_ROOT, "_ישן-" + datetime.date.today().isoformat()); os.makedirs(dest, exist_ok=True)
    for n, *_ in old_ok:
        shutil.move(os.path.join(WORK_ROOT, n), os.path.join(dest, n))
    print(f"\nהועברו {len(old_ok)} תיקיות ל-{dest} (לא נמחקו)")
elif old_ok:
    print(f"\nלהעברה ל-_ישן (לא מחיקה): python -I scripts\\cleanup_work.py --days {a.days} --apply")
