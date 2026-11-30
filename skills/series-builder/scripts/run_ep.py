# -*- coding: utf-8 -*-
"""run_ep.py <key> [--work <dir>] [--novideo | --skipcap] [--procs 4] [--keep] [--no-verify]
מפיק פרק שלם אחרי "series_build.py <key> prep audio": צילום שכבת הגרפיקה (כמה תהליכי node) במקביל לרינדור הווידאו,
בדיקת מספר הפריימים, פסקול, הרכבה, בקרת איכות (verify_output של הצינור) וניקוי.
  --novideo   משתמשים ב-base.mp4 הקיים (שינוי גרפיקה או טקסט בלבד)
  --skipcap   משתמשים בפריימי הגרפיקה הקיימים (דורש ריצה קודמת עם --keep)
  --keep      לא מוחקים בסוף את פריימי הגרפיקה ואת המקטעים
base.mp4 נשמר תמיד, לתיקוני גרפיקה בלי להפיק וידאו מחדש."""
import sys, os, subprocess, argparse, shutil, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="הפקת פרק מקצה לקצה: גרפיקה + וידאו במקביל, פסקול, הרכבה, בקרת איכות")
ap.add_argument("key"); ap.add_argument("--work")
ap.add_argument("--novideo", action="store_true"); ap.add_argument("--skipcap", action="store_true")
ap.add_argument("--procs", type=int, default=4); ap.add_argument("--keep", action="store_true"); ap.add_argument("--no-verify", action="store_true")
ap.add_argument("--fonts")
A = ap.parse_args()

WORK = sb.work_dir(A.work, A.key if os.path.isdir(A.key) else None)
ep = sb.ep_dir(WORK, A.key); key = os.path.basename(ep)
S, C = sb.load_ep(WORK, ep)
if not os.path.exists(os.path.join(ep, "data.json")):
    sys.exit("%s: אין data.json. מריצים קודם: series_build.py %s prep audio" % (key, key))
D = sb.load_json(os.path.join(ep, "data.json"))
N = int(round(D["dur"] * D["fps"]))
SC = C.get("gfx_scale", 2)
fr = os.path.join(ep, "fr%s" % SC)
build = [sys.executable, "-I", "-X", "utf8", os.path.join(sb.HERE, "series_build.py"), ep, "--work", WORK] + (["--fonts", A.fonts] if A.fonts else [])
t_start = time.time()

caps = []
if not A.skipcap:
    if os.path.isdir(fr):
        shutil.rmtree(fr)
    q = (N + A.procs - 1) // A.procs
    env = sb.node_env()
    for i in range(A.procs):
        log = open(os.path.join(ep, "cap%d.log" % i), "w", encoding="utf-8")
        caps.append((subprocess.Popen([sb.node(), os.path.join(sb.GFX, "cap_series.js"), ep, str(SC), "%d-%d" % (i * q, min(N, (i + 1) * q))],
                                      stdout=log, stderr=subprocess.STDOUT, env=env), log))

if A.novideo and os.path.exists(os.path.join(ep, "base.mp4")):
    print("%s: base.mp4 קיים, מדלגים על הווידאו" % key, flush=True)
else:
    r = subprocess.run(build + ["video"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("\n".join(l for l in r.stdout.splitlines() if "!!" in l or l.startswith("video:")), flush=True)
    if r.returncode:
        print(r.stdout[-1500:], r.stderr[-1500:])
        for p, _ in caps:
            p.kill()
        sys.exit(1)

for p, log in caps:
    p.wait(); log.close()
have = len([f for f in os.listdir(fr) if f.endswith(".png")]) if os.path.isdir(fr) else 0
print("%s: פריימי גרפיקה %d / %d" % (key, have, N), flush=True)
if have != N:
    print("%s: מספר הפריימים לא תואם. סוף היומנים:" % key)
    for i in range(A.procs):
        lp = os.path.join(ep, "cap%d.log" % i)
        if os.path.exists(lp):
            print("".join(open(lp, encoding="utf-8", errors="replace").readlines()[-4:]))
    sys.exit(2)
for i in range(A.procs):
    lp = os.path.join(ep, "cap%d.log" % i)
    if os.path.exists(lp) and "FONTS NOT LOADED" in open(lp, encoding="utf-8", errors="replace").read():
        print("%s: !! פונט לא נטען (ראו %s). הגרפיקה צולמה בפונט מערכת" % (key, lp))

r = subprocess.run(build + ["mix", "final"], capture_output=True, text=True, encoding="utf-8", errors="replace")
print("\n".join(r.stdout.splitlines()[-4:]), flush=True)
if r.returncode:
    print(r.stderr[-2000:]); sys.exit(3)

master = os.path.join(ep, C["out_name"] + ".mp4")
if not A.no_verify and os.path.exists(os.path.join(sb.PIPE, "verify_output.py")):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(sb.PIPE, "verify_output.py"), master, "--sheet"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [l for l in (r.stdout + r.stderr).splitlines() if any(k in l for k in ("❌", "תוצאה", "עוצמה", "משך"))]
    print("\n".join(lines) if lines else "בקרת האיכות לא רצה: " + (r.stderr or r.stdout)[-300:], flush=True)
    print("  (הערה: \"פריימים שחורים\" בשבריר השנייה האחרון הוא ההחשכה המכוונת של הסיום)")
if os.path.exists(master) and not A.keep:
    for d in (fr, os.path.join(ep, "seg")):
        if os.path.isdir(d):
            shutil.rmtree(d)
print("%s: הסתיים ב-%d שניות" % (key, time.time() - t_start))
