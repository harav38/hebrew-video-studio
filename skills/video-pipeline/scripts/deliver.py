# -*- coding: utf-8 -*-
"""מסירה: מעתיק תוצר לתיקיית 3-מוכן של הפורמט בדרייב (כונן G:), מחכה למזהה הדרייב ומדפיס קישור.
שימוש: python deliver.py <קובץ> --format "<שם תיקיית האפיק>" [--sub "שם-תת-תיקייה"] [--no-wait]"""
import os, sys, argparse, shutil, sqlite3, tempfile, time
sys.path.insert(0, os.path.dirname(__file__))
from common import *
META = os.path.join(google_drivefs_dir(), "metadata_sqlite_db")
ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--format", required=True, choices=list(DRIVE_IDS)); ap.add_argument("--sub", default="")
ap.add_argument("--no-wait", action="store_true"); ap.add_argument("--timeout", type=int, default=1800)
ap.add_argument("--no-verify", action="store_true", help="לדלג על verify_output.py (רק אם המשתמש אישר למסור למרות FAIL)")
ap.add_argument("--transcript", help="תמלול התוצר לבדיקת התפרים ב-verify_output"); a = ap.parse_args()
# סרטון עובר בקרת איכות (verify_output.py) לפני שהוא עולה לדרייב. FAIL = לא מוסרים, אלא אם --no-verify באישור המשתמש.
if a.file.lower().endswith((".mp4", ".mov", ".m4v", ".mkv")) and not a.no_verify:
    import subprocess
    vcmd = [sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_output.py"), a.file]
    if a.transcript:
        vcmd += ["--transcript", a.transcript]
    rv = subprocess.run(vcmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(rv.stdout.strip())
    if rv.returncode != 0:
        raise SystemExit("בקרת האיכות נכשלה; הקובץ לא נמסר. לתקן, או להריץ עם --no-verify אחרי אישור המשתמש.")
dest_dir = os.path.join(DRIVE_ROOT, a.format, "3-מוכן", a.sub) if a.sub else os.path.join(DRIVE_ROOT, a.format, "3-מוכן")
if not os.path.isdir(os.path.join(DRIVE_ROOT, a.format)):
    raise SystemExit(f"התיקייה {os.path.join(DRIVE_ROOT, a.format)} לא זמינה. Google Drive Desktop רץ ומחובר לחשבון הנכון?")
if not DRIVE_IDS.get(a.format):
    raise SystemExit(f'חסר בהגדרות מזהה הדרייב של התיקייה "{a.format}" (drive_ids.*)')
os.makedirs(dest_dir, exist_ok=True)
name = os.path.basename(a.file); dest = os.path.join(dest_dir, name)
if os.path.exists(dest) and os.path.getsize(dest) != os.path.getsize(a.file):
    stem, ext = os.path.splitext(name); name = f"{stem}-{time.strftime('%Y-%m-%d-%H%M')}{ext}"; dest = os.path.join(dest_dir, name)
if not os.path.exists(dest):
    shutil.copy2(a.file, dest)
print(f"הועתק ל: {dest}")


def lookup():
    tmp = tempfile.mkdtemp()
    try:
        for s in ("", "-wal", "-shm"):
            if os.path.exists(META + s):
                shutil.copy2(META + s, os.path.join(tmp, "m" + s))
        con = sqlite3.connect(f"file:{os.path.join(tmp, 'm')}?mode=ro", uri=True)
        # הולכים מהקובץ למעלה עד תיקיית הפורמט, כדי לא להתבלבל עם קובץ באותו שם במקום אחר
        rows = con.execute("select i.id, i.file_size, i.stable_id from items i where i.local_title=? and i.trashed=0 and i.is_tombstone=0", (name,)).fetchall()
        for fid, size, sid in rows:
            cur, depth = sid, 0
            while cur and depth < 8:
                p = con.execute("select f.id, f.stable_id from stable_parents p join items f on f.stable_id=p.parent_stable_id where p.item_stable_id=?", (cur,)).fetchone()
                if not p:
                    break
                if p[0] == DRIVE_IDS[a.format]:
                    if size == os.path.getsize(a.file) and fid and not str(fid).startswith("local-"):
                        return fid
                    break
                cur = p[1]; depth += 1
        con.close()
    except sqlite3.Error:
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return None


if a.no_wait:
    print("לא ממתין להעלאה. להריץ שוב בלי --no-wait לקבלת קישור."); raise SystemExit
t0 = time.time(); fid = None
while time.time() - t0 < a.timeout:
    fid = lookup()
    if fid:
        break
    time.sleep(10)
if not fid:
    raise SystemExit("ההעלאה עוד לא הסתיימה (timeout). להריץ שוב מאוחר יותר.")
print(f"קובץ: {name}\nקישור: https://drive.google.com/file/d/{fid}/view?usp=sharing\nתיקייה: https://drive.google.com/drive/folders/{DRIVE_IDS[a.format]}")
