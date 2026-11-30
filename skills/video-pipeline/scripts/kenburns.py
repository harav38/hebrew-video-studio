# -*- coding: utf-8 -*-
"""קן-ברנס: תמונות (של הצוות, מהאירוע) → קליפ וידאו עם זום ותנועה איטיים ומעברי fade. B-roll מתוך החומר עצמו, בלי סטוק זר.
שימוש: python kenburns.py out.mp4 img1.jpg img2.jpg ... [--w 1920 --h 1080] [--dur 4] [--fade 0.7] [--zoom 1.12] [--fps 30]
לאנכי: --w 1080 --h 1920. כל תמונה מקבלת כיוון אחר (פנימה/החוצה, ימינה/שמאלה) לפי הסדר. ffmpeg zoompan + xfade, nvenc, בלי שמע.
"""
import os, sys, argparse, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("images", nargs="+")
ap.add_argument("--w", type=int, default=1920); ap.add_argument("--h", type=int, default=1080)
ap.add_argument("--dur", type=float, default=4.0); ap.add_argument("--fade", type=float, default=0.7)
ap.add_argument("--zoom", type=float, default=1.12); ap.add_argument("--fps", type=int, default=30); a = ap.parse_args()
W, H, F = a.w, a.h, a.fps
frames = int(a.dur * F)
dz = (a.zoom - 1) / frames
moves = [  # (ביטוי zoom, x, y) - ארבעה כיוונים שמתחלפים
    (f"min(zoom+{dz:.6f},{a.zoom})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                       # זום פנימה למרכז
    (f"if(eq(on,1),{a.zoom},max(zoom-{dz:.6f},1.0))", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),      # זום החוצה
    (f"min(zoom+{dz:.6f},{a.zoom})", "(iw-iw/zoom)*on/{n}".format(n=frames), "ih/2-(ih/zoom/2)"),  # פנימה + גלישה ימינה
    (f"min(zoom+{dz:.6f},{a.zoom})", "(iw-iw/zoom)*(1-on/{n})".format(n=frames), "ih/2-(ih/zoom/2)"),  # פנימה + גלישה שמאלה
]
work = tempfile.mkdtemp(prefix="kenburns-")
clips = []
for i, img in enumerate(a.images):
    z, x, y = moves[i % len(moves)]
    clip = os.path.join(work, f"c{i:02d}.mp4")
    # scale פי 2 לפני zoompan מצמצם ריצוד; פי 4 היה איטי מאוד (דקות לתמונה ב-1080x1920, נבדק).
    # zoompan מייצר d פריימים מפריים קלט אחד, לכן הקלט הוא תמונה בודדת (בלי -loop)
    vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={F},format=yuv420p")
    run([FFMPEG, "-v", "error", "-y", "-i", img, "-vf", vf, "-frames:v", str(frames), *nvenc_args(18), "-an", clip])
    clips.append(clip)
if len(clips) == 1:
    shutil.copy(clips[0], a.out)
else:
    cmd = [FFMPEG, "-v", "error", "-y"]
    for c in clips:
        cmd += ["-i", c]
    fc, prev, off = [], "[0:v]", 0.0
    for i in range(1, len(clips)):
        off += a.dur - a.fade
        lab = f"[x{i}]" if i < len(clips) - 1 else "[v]"
        fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={a.fade}:offset={off:.3f}{lab}")
        prev = lab
    cmd += ["-filter_complex", ";".join(fc), "-map", "[v]", *nvenc_args(18), "-an", a.out]
    run(cmd)
shutil.rmtree(work, ignore_errors=True)
o = probe(a.out); print(f"קן-ברנס: {len(a.images)} תמונות → {o['width']}x{o['height']}, {o['duration']:.1f}s → {a.out}")
