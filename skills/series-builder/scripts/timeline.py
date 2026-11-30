# -*- coding: utf-8 -*-
"""timeline.py [--work <dir>] [--cam1 raw/xml1] [--cam2 raw/xml2]
בונה את ציר הזמן של יום הצילום ומזווג קליפים בין שתי המצלמות לפי השעון: <work>/timeline.json.
מקור הזמנים: קובצי ה-XML שמצלמות סוני כותבות ליד כל קליפ (CreationDate, Duration). כשאין XML בתיקייה,
נקראים קובצי הווידאו עצמם (creation_time ומשך דרך ffprobe; לא נבדק על חומר אמיתי).
שעוני המצלמות לא מכוונים זה לזה (לפעמים בימים שונים): ההפרש נמצא לפי החפיפה המרבית בין כל הקליפים, לא לפי השעה."""
import re, json, glob, os, sys, argparse, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="ציר זמן וזיווג קליפים בין שתי מצלמות לפי השעון")
ap.add_argument("--work"); ap.add_argument("--cam1", default="raw/xml1"); ap.add_argument("--cam2", default="raw/xml2")
ap.add_argument("--long", type=float, default=200, help="קליפ 'ארוך' (שניות) שמשמש עוגן ראשוני להפרש השעונים")
ap.add_argument("--search", type=int, default=600, help="טווח החיפוש סביב העוגן, בשניות")
A = ap.parse_args()
WORK = sb.work_dir(A.work)


def read(folder):
    rows, d = [], sb.wp(WORK, folder)
    xmls = sorted(glob.glob(os.path.join(d, "*.XML")) + glob.glob(os.path.join(d, "*.xml")))
    for p in sorted(set(xmls)):
        t = open(p, encoding="utf-8", errors="replace").read()
        m = re.search(r'<Duration value="(\d+)"', t); cd = re.search(r'<CreationDate value="([^"]+)"', t)
        if not (m and cd):
            continue
        fps = re.search(r'captureFps="([\d.]+)', t); fps = float(fps.group(1)) if fps else 25.0
        px = re.search(r'pixel="(\d+)"[^>]*numOfVerticalLine="(\d+)"', t)
        rows.append(dict(name=re.sub(r"M01\.XML$", "", os.path.basename(p), flags=re.I), start=dt.datetime.fromisoformat(cd.group(1)).replace(tzinfo=None),
                         dur=int(m.group(1)) / fps, res=(px.group(1) + "x" + px.group(2)) if px else "?"))
    if not rows:
        for p in sorted(glob.glob(os.path.join(d, "*.*"))):
            if os.path.splitext(p)[1].lower() not in (".mp4", ".mov", ".mxf"):
                continue
            o = json.loads(sb.run([sb.FFPROBE, "-v", "error", "-show_entries", "format=duration:format_tags=creation_time:stream=width,height", "-select_streams", "v:0", "-of", "json", p]).stdout)
            ct = (o["format"].get("tags") or {}).get("creation_time")
            if not ct:
                continue
            rows.append(dict(name=os.path.splitext(os.path.basename(p))[0], start=dt.datetime.fromisoformat(ct.replace("Z", "+00:00")).replace(tzinfo=None),
                             dur=float(o["format"]["duration"]), res="%sx%s" % (o["streams"][0]["width"], o["streams"][0]["height"])))
    for r in rows:
        r["end"] = r["start"] + dt.timedelta(seconds=r["dur"])
    return rows


c1, c2 = read(A.cam1), read(A.cam2)
if not c1 or not c2:
    sys.exit("לא נמצאו קליפים: %s (%d), %s (%d)" % (A.cam1, len(c1), A.cam2, len(c2)))


def overlap(off):
    d = dt.timedelta(seconds=off); tot = 0.0
    for a in c1:
        for b in c2:
            s = max(a["start"], b["start"] - d); e = min(a["end"], b["end"] - d)
            if e > s:
                tot += (e - s).total_seconds()
    return tot


a0 = next((r for r in c1 if r["dur"] > A.long), max(c1, key=lambda r: r["dur"]))
b0 = next((r for r in c2 if r["dur"] > A.long), max(c2, key=lambda r: r["dur"]))
base = int((b0["start"] - a0["start"]).total_seconds())
off = max(range(base - A.search, base + A.search + 1), key=overlap)
print("שעון מצלמה 2 פחות שעון מצלמה 1 (שניות): %d · חפיפה כוללת %d שניות" % (off, overlap(off)))
d = dt.timedelta(seconds=off)
out, used = [], set()
print("%-24s %-9s %7s  %-12s %7s %6s" % ("cam1", "start", "dur", "cam2", "dur", "ovl"))
for a in c1:
    m, mo = None, 0
    for b in c2:
        o = (min(a["end"], b["end"] - d) - max(a["start"], b["start"] - d)).total_seconds()
        if o > mo:
            m, mo = b, o
    if m:
        used.add(m["name"])
    print("%-24s %-9s %7.1f  %-12s %7s %6s" % (a["name"], a["start"].strftime("%H:%M:%S"), a["dur"], m["name"] if m else "-", ("%.1f" % m["dur"]) if m else "", ("%.0f" % mo) if m else ""))
    out.append(dict(cam1=a["name"], start=a["start"].isoformat(), dur=round(a["dur"], 2), res=a["res"],
                    cam2=m["name"] if m else None, cam2_dur=round(m["dur"], 2) if m else None, overlap=round(mo, 1)))
for b in c2:
    if b["name"] not in used:
        print("רק במצלמה 2:", b["name"], (b["start"] - d).strftime("%H:%M:%S"), round(b["dur"], 1))
        out.append(dict(cam1=None, cam2=b["name"], start=(b["start"] - d).isoformat(), dur=round(b["dur"], 2)))
print("סה\"כ דקות: מצלמה 1 %.1f · מצלמה 2 %.1f" % (sum(r["dur"] for r in c1) / 60, sum(r["dur"] for r in c2) / 60))
sb.save_json(dict(cam2_minus_cam1=off, clips=out), os.path.join(WORK, "timeline.json"))
