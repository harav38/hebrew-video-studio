# -*- coding: utf-8 -*-
"""comp.py - מרכיב את שכבת הגרפיקה על הווידאו.

  python comp.py still --scene scene.json --frames <תיקיית הסטילס> --times 1.0,2.5 [--out-dir dir]
      בדיקה בעין: לכל זמן, פריים אחד מהווידאו עם השכבה מעליו (chk-<t>.jpg).
  python comp.py video --scene scene.json --frames <תיקיית הפריימים> --out out.mp4 [--encoder auto|nvenc|x264]
      הווידאו הסופי: בסיס הווידאו (כמו שהוא, מוזז, או בתוך חלון) + רצף ה-PNG השקוף + גרעין עדין אם הסצנה מבקשת.
"""
import argparse
import glob
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # גם כשמריצים עם python -I
import _env  # noqa: E402

SHIFT = 580      # book-page: בכמה פיקסלים (בקנבס התכנון) הווידאו יורד כשכרטיס הפסוק נכנס
SLIDE = 0.55     # משך הירידה בשניות, תואם לכניסת הנייר ב-scenes.js


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def run(cmd, fatal=True):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode and fatal:
        sys.stderr.write(r.stderr[-2500:] + "\n")
        raise SystemExit("ffmpeg נכשל")
    return r


def base(D, still_t=None):
    """שרשרת הפילטרים שמביאה את הווידאו לקנבס [bg] בגודל הפלט."""
    W, H, k = D["w"], D["h"], D["k"]
    lay = D["layout"]
    if lay["mode"] == "window":
        x, y, w, h = [int(round(v * k)) for v in lay["window"]]
        w, h = w // 2 * 2, h // 2 * 2
        fx, fy = lay["focus"]
        return (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-{w})*{fx}:(ih-{h})*{fy},"
                f"pad={W}:{H}:{x}:{y}:black,setsar=1[bg]")
    verse = (D.get("params") or {}).get("verse") if D["scene"] == "book-page" else None
    if verse:
        sh = SHIFT * k
        t0, tout = verse["in"] - 0.15, verse["out"]
        if still_t is not None:
            kk = max(0.0, min(1.0, (still_t - t0) / SLIDE))
            yy = int(sh * (1 - (1 - kk) ** 3)) if still_t < tout else 0
            return f"[0:v]scale={W}:{H},setsar=1,pad={W}:{H}+{int(sh) + 2}:0:{yy}:black,crop={W}:{H}:0:0[bg]"
        return (f"color=black:s={W}x{H}:r={D['fps_str']}[c];[0:v]scale={W}:{H},setsar=1[v0];[c][v0]overlay=x=0:"
                f"y='{sh:.2f}*(1-pow(1-clip((t-{t0:.3f})/{SLIDE},0,1),3))*lt(t,{tout:.3f})':eval=frame:shortest=1[bg]")
    return f"[0:v]scale={W}:{H},setsar=1[bg]"


def ensure_rgba(frames):
    """פריים אטום לגמרי נשמר לפעמים כ-PNG בלי ערוץ שקיפות. שינוי פורמט באמצע הרצף מפיל פריימים,
    לכן ממירים כל פריים כזה ל-RGBA לפני ההרכבה. מחזיר כמה הומרו."""
    fixed = 0
    for p in frames:
        with open(p, "rb") as f:
            head = f.read(26)
        if len(head) >= 26 and head[25] != 6:
            tmp = p + ".rgba.png"
            run([_env.ffmpeg(), "-v", "error", "-y", "-i", p, "-pix_fmt", "rgba", tmp])
            os.replace(tmp, p)
            fixed += 1
    return fixed


def count_frames(path):
    r = run([_env.ffprobe(), "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
             "stream=nb_read_packets", "-of", "csv=p=0", path], fatal=False)
    try:
        return int(r.stdout.strip().split(",")[0])
    except ValueError:
        return -1


def main():
    ap = argparse.ArgumentParser(description="מרכיב את שכבת הגרפיקה על הווידאו")
    ap.add_argument("mode", choices=["still", "video"])
    ap.add_argument("--scene", required=True)
    ap.add_argument("--frames", required=True, help="תיקיית ה-PNG ש-cap.js יצר")
    ap.add_argument("--times", help="still: זמנים בשניות מתחילת הקטע, מופרדים בפסיק (כמו שניתנו ל-cap.js)")
    ap.add_argument("--out-dir", help="still: לאן לכתוב את תמונות הבדיקה (ברירת מחדל: תיקיית הפריימים)")
    ap.add_argument("--out", help="video: קובץ הפלט")
    ap.add_argument("--encoder", default="auto", choices=["auto", "nvenc", "x264"])
    ap.add_argument("--quality", type=int, default=22, help="cq / crf (נמוך = איכותי יותר)")
    ap.add_argument("--no-audio-fade", action="store_true", help="בלי דהיית שמע קצרה בתחילת הקטע ובסופו")
    a = ap.parse_args()
    _env.common()
    D = load(a.scene)
    ff = _env.ffmpeg()
    src = D["video"]

    if a.mode == "still":
        if not a.times:
            raise SystemExit("still דורש --times")
        od = a.out_dir or a.frames
        os.makedirs(od, exist_ok=True)
        for s in a.times.split(","):
            t = float(s)
            png = os.path.join(a.frames, f"still-{s}.png")
            if not os.path.isfile(png):
                raise SystemExit(f"חסר {png}. מריצים קודם: node cap.js --scene ... --out ... --stills {a.times}")
            out = os.path.join(od, f"chk-{s}.jpg")
            sc = "scale=540:-2" if D["w"] < D["h"] else "scale=960:-2"
            run([ff, "-v", "error", "-y", "-ss", f"{D['a'] + t:.3f}", "-i", src, "-i", png,
                 "-filter_complex", base(D, t) + f";[bg][1:v]overlay=0:0,{sc}", "-frames:v", "1", "-q:v", "3", out])
            print(out)
        return

    if not a.out:
        raise SystemExit("video דורש --out")
    frames = sorted(glob.glob(os.path.join(glob.escape(a.frames), "[0-9][0-9][0-9][0-9][0-9].png")))
    expect = D.get("frames") or int(D["dur"] * D["fps"] + 0.5)
    if len(frames) != expect:
        raise SystemExit(f"בתיקיית הפריימים יש {len(frames)} קבצים, וצריך {expect}. מצלמים מחדש עם cap.js.")
    fixed = ensure_rgba(frames)
    if fixed:
        print(f"הומרו ל-RGBA: {fixed} פריימים אטומים")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    g = int(D.get("grain") or 0)
    grain = f",noise=alls={g}:allf=t" if g else ""
    has_audio = bool(run([_env.ffprobe(), "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=index",
                          "-of", "csv=p=0", src], fatal=False).stdout.strip())
    dur = D["dur"]
    head = [ff, "-v", "error", "-y", "-ss", f"{D['a']:.3f}", "-t", f"{dur:.3f}", "-i", src,
            "-framerate", D["fps_str"], "-i", os.path.join(a.frames, "%05d.png"),
            "-filter_complex", base(D) + f";[bg][1:v]overlay=0:0:shortest=1{grain},format=yuv420p[v]", "-map", "[v]"]
    if has_audio:
        head += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "192k"]
        if not a.no_audio_fade and dur > 1:
            head += ["-af", f"afade=t=in:d=0.08,afade=t=out:st={dur - 0.25:.3f}:d=0.25"]
    tail = ["-r", D["fps_str"], "-t", f"{dur:.3f}", "-movflags", "+faststart", a.out]
    encs = {"nvenc": ["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", str(a.quality), "-b:v", "0"],
            "x264": ["-c:v", "libx264", "-preset", "medium", "-crf", str(a.quality)]}
    order = ["nvenc", "x264"] if a.encoder == "auto" else [a.encoder]
    used = None
    for name in order:
        r = run(head + encs[name] + tail, fatal=(name == order[-1]))
        if r.returncode == 0:
            used = name
            break
    got = count_frames(a.out)
    note = "" if abs(got - expect) <= 1 else "  <- לא תואם, לבדוק"
    print(f"מקודד: {used} | פריימים בפלט: {got} (צפוי {expect}){note}")
    print(a.out)


if __name__ == "__main__":
    main()
