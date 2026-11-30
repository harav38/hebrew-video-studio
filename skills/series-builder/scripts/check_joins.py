# -*- coding: utf-8 -*-
"""check_joins.py <file.stops.json>...
בודק גרסת "עצירות": בכל עצירה הפריים האחרון לפני הכרטיס זהה למקור בנקודת החיתוך, והפריים הראשון אחרי הכרטיס זהה לפריים הבא במקור.
מדפיס את ההבדל הממוצע בפיקסלים (0-255). ערך של יחידות בודדות = זהה (רק קידוד מחדש); עשרות = החיתוך זז."""
import os, subprocess, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
    print(__doc__); sys.exit(0)


def fr(f, n, fps):
    raw = subprocess.run([sb.FFMPEG, "-v", "error", "-ss", "%.4f" % max(0, (n - 10) / fps), "-i", f, "-vf", "select='eq(n\\,%d)',scale=320:180" % min(n, 10), "-frames:v", "1",
                          "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).astype(float)


for J in sys.argv[1:]:
    d = sb.load_json(J); fps = d.get("fps", 25); card = d.get("card_sec", 5.5)
    new = os.path.join(os.path.dirname(J), d["out"]); src = os.path.join(os.path.dirname(J), d["src"])
    for s in d["stops"]:
        c = int(round(s["cut"] * fps)); a = int(round(s["card_at_new"] * fps))
        x, y = fr(new, a - 1, fps), fr(src, c - 1, fps)
        line = "%s | %s: לפני %s" % (os.path.basename(new), s["kind"], "%.1f" % abs(x - y).mean() if len(x) == len(y) and len(x) else "?")
        if c < int(round(d["dur_src"] * fps)) - 30 and (s.get("table") or 0) < d["dur_src"] - 1:
            x, y = fr(new, a + int(round(card * fps)), fps), fr(src, c, fps)
            line += " | אחרי %s" % ("%.1f" % abs(x - y).mean() if len(x) == len(y) and len(x) else "?")
        print(line)
