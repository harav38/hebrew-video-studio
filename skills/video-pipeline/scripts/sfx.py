# -*- coding: utf-8 -*-
"""אפקטי סאונד עדינים מסונתזים ב-numpy, בלי דגימות ובלי רישיון (המנוע ב-sfx_synth.py).
סוגים: whoosh (מעבר), click (לחיצה), pop (משהו מופיע), chime (כותרת/פתיחה/סיום).
מתי: צליל פתיחה עדין לכרטיס הפתיחה של סרטון אירוע. לא לרילסים ולא לסרטון היומי (ברירת מחדל; כל ארגון מחליט).
שימוש: python sfx.py out.wav --total 60 --event chime@0.3 --event whoosh@3.5 [--peak 0.16]
       ואז ב-render.py: עוד כניסה (-i out.wav) שמתערבבת מתחת לקול, או ידנית: ffmpeg -i video -i out.wav -filter_complex "[0:a][1:a]amix=inputs=2:normalize=0"
       python sfx.py --preview chime.wav   (קובץ של צליל אחד, להשמעה)"""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(__file__))
from common import *
import numpy as np, wave
import sfx_synth as S
ap = argparse.ArgumentParser(); ap.add_argument("out", nargs="?"); ap.add_argument("--total", type=float, default=0)
ap.add_argument("--event", action="append", default=[], help="סוג@שנייה, למשל chime@0.3"); ap.add_argument("--peak", type=float, default=S.PEAK)
ap.add_argument("--preview", help="לכתוב צליל אחד (whoosh/click/pop/chime) לקובץ wav")
a = ap.parse_args()
if a.preview:
    kind = os.path.splitext(os.path.basename(a.preview))[0]
    if kind not in S.SOUNDS:
        raise SystemExit(f"סוג לא מוכר: {kind}. יש: {', '.join(S.SOUNDS)}")
    x = S._norm(S.SOUNDS[kind]()) * a.peak
    with wave.open(a.preview, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(S.RATE); w.writeframes((x * 32767).astype("<i2").tobytes())
    print(f"צליל {kind}: {len(x)/S.RATE:.2f} שניות → {a.preview}"); raise SystemExit
if not a.out or not a.event:
    raise SystemExit("צריך out.wav ולפחות --event סוג@שנייה (או --preview)")
events = []
for e in a.event:
    kind, _, t = e.partition("@")
    if kind not in S.SOUNDS:
        raise SystemExit(f"סוג לא מוכר: {kind}. יש: {', '.join(S.SOUNDS)}")
    events.append({"k": kind, "t": float(t or 0)})
total = a.total or max(e["t"] for e in events) + 3
S.PEAK = a.peak
S.build_track(events, total, a.out)
print(f"רצועת אפקטים: {len(events)} אירועים, {total:.1f} שניות, שיא {a.peak} → {a.out}")
