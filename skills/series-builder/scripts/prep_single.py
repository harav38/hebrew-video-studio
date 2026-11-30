# -*- coding: utf-8 -*-
"""prep_single.py <ep dir | key> [prep] [video] [--work <dir>]
סרטון ממצלמה אחת בסגנון הסדרה, כשהחיבור כבר נעשה מראש (config["master"]: קובץ ערוך אחד, למשל הפלט של join_takes.py).
prep  -> take.json מהתמלול של המאסטר (config["transcript"]), תיקונים (fixes.txt), voice_raw.wav, plan.json (מקטע אחד, בלי הידוק)
video -> base.mp4: פתיח קפוא מטושטש + המאסטר בקצב הפריימים של הסדרה, מוגדל לגודל הפלט (עם חידוד עדין כשמגדילים)
אחריו כרגיל: series_build.py <key> audio, ואז run_ep.py <key> --novideo.
המאסטר צריך להיות Rec.709 (המרת HDR נעשית ב-join_takes.py). בלי LUT."""
import sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="פרק ממצלמה אחת (מאסטר מחובר מראש) בסגנון הסדרה")
ap.add_argument("ep"); ap.add_argument("stages", nargs="+", choices=["prep", "video"]); ap.add_argument("--work")
A = ap.parse_args()
WORK = sb.work_dir(A.work, A.ep if os.path.isdir(A.ep) else None)
ep = sb.ep_dir(WORK, A.ep)
S, C = sb.load_ep(WORK, ep)
P = lambda *a: os.path.join(ep, *a)
M = sb.wp(WORK, C["master"])
FPS = int(C.get("fps", S.get("fps", 25)))
OP = float(C.get("op", 4.2))
W, H = int(C.get("out_w", 3840)), int(C.get("out_h", 2160))
FF = sb.FFMPEG


def prep():
    tr = C.get("transcript") or (os.path.splitext(M)[0] + ".transcript.json")
    src = sb.load_json(sb.wp(WORK, tr))
    n = int(sb.duration(M) * FPS); total = n / FPS
    words = [dict(id="w%d" % i, text=sb.wtext(w), start=w["start"], end=w["end"], prob=w.get("prob", 1)) for i, w in enumerate(src["words"])]
    sb.save_json(dict(source=C["master"], duration=total, model=src.get("model"), segments=src.get("segments", []), words=words), P("take.json"))
    if not os.path.exists(P("fixes.txt")):
        open(P("fixes.txt"), "w", encoding="utf-8").write("")
    sb.run([sys.executable, "-I", sb.need_pipeline("apply_fixes.py"), P("take.json"), P("fixes.txt"), "--out", P("take.fixed.json")])
    sb.run([FF, "-v", "error", "-y", "-i", M, "-t", "%.4f" % total, "-vn", "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-c:a", "pcm_f32le", P("voice_raw.wav")])
    plan = dict(op=OP, fps=FPS, speech=total, dur=round(OP + total, 4), removals=[], removed=0,
                pieces=[dict(a=0.0, b=total, jump=False, ang="F", var=0, n=n, out=0.0)], snr=None)
    sb.save_json(plan, P("plan.json"))
    print("prep: %d מילים · %d פריימים · משך %.2f (פתיח %.1f)" % (len(words), n, plan["dur"], OP))


def video():
    plan = sb.load_json(P("plan.json"))
    n = plan["pieces"][0]["n"]; nop = int(round(OP * FPS))
    os.makedirs(P("seg"), exist_ok=True)
    sw, sh = sb.size(M)
    up = "scale=%d:%d:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709" % (W, H) + (",unsharp=5:5:0.4:5:5:0" if W > sw * 1.2 else "")
    enc = ["-an"] + sb.venc("seg", FPS) + ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
                                           "-fps_mode", "passthrough", "-video_track_timescale", "12800"]
    lst = []
    if nop > 0:
        sb.run([FF, "-v", "error", "-y", "-i", M, "-frames:v", "1", "-vf", up + ",gblur=sigma=42,eq=brightness=-0.06,format=yuv420p", P("seg", "open.png")])
        sb.run([FF, "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", P("seg", "open.png"), "-frames:v", str(nop),
                "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p,setpts=N/(%d*TB)" % FPS] + enc + [P("seg", "000_open.mp4")])
        lst.append("000_open.mp4")
    sb.run([FF, "-v", "error", "-y", "-i", M, "-vf", "fps=%d,%s,format=yuv420p,setsar=1,setpts=N/(%d*TB)" % (FPS, up, FPS), "-frames:v", str(n)] + enc + [P("seg", "001.mp4")])
    lst.append("001.mp4")
    open(P("seg", "list.txt"), "w", encoding="utf-8").write("".join("file '%s'\n" % x for x in lst))
    sb.run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", P("base.mp4")], cwd=P("seg"))
    print("video: base.mp4 פריימים %d (צפוי %d)" % (sb.frames(P("base.mp4")), nop + n))


for s in A.stages:
    dict(prep=prep, video=video)[s]()
