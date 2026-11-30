# -*- coding: utf-8 -*-
"""make_stops.py <key> [--work <dir>] [--src <video>] [--out <name>]
גרסת "עצירות" של פרק גמור: בכל נקודת עצירה (stops/stops.json, נבנה ב-find_stops.py) נכנס כרטיס מלא על המסך
(שורה עליונה / סוג / טיזר / שורת המשך) לכמה שניות, בלי קול הדובר, עם מוזיקה שקטה, ואחריו הסרטון ממשיך מאותו פריים.
עצירה "בסוף" = אחרי המילה האחרונה, והכרטיס נגמר בהחשכה. דברי הדובר לא משתנים: החיתוך בשקט שבין המילים, וכל מה שנאמר נשאר.
המקור = המאסטר לפי out_name (או --src); הפלט = <out_name><suffix>.mp4 ליד המקור (לא דורס), + עותק Full HD + מפת זמנים .stops.json.
הטקסטים והעיצוב: series.json -> stops: {top, go, tab[], suffix, card_sec, xfade, music, music_vol, bg}; הצבעים מ-theme."""
import json, os, sys, argparse, tempfile, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sb_common as sb

sb.utf8()
ap = argparse.ArgumentParser(description="גרסת עצירות: כרטיס מלא בנקודות שקט בסרטון גמור")
ap.add_argument("key"); ap.add_argument("--work"); ap.add_argument("--src"); ap.add_argument("--out"); ap.add_argument("--fonts")
A = ap.parse_args()
WORK = sb.work_dir(A.work)
ep = sb.ep_dir(WORK, A.key); key = os.path.basename(ep)
S, C = sb.load_ep(WORK, ep)
ST = S.get("stops") or {}
D = sb.load_json(os.path.join(ep, "data.json"))
FPS = int(D.get("fps", 25))
CARD, XF, PADA = float(ST.get("card_sec", 5.5)), float(ST.get("xfade", 0.5)), 0.6     # אורך הכרטיס, משך המעבר, אורך הקפאת הפריים במעבר
END_TAIL = 0.7                          # בעצירה בסוף: כמה אחרי המילה האחרונה עוברים לכרטיס
MUSIC = sb.wp(WORK, ST.get("music") or C.get("music") or S.get("music") or "")
MUSIC_VOL = float(ST.get("music_vol", 0.75))     # 0.42 נמדד שקט מדי (כ-28- LUFS); 0.75 = כ-24- LUFS, כמו פתיחת הפרק
FF = sb.FFMPEG


def probe(f):
    o = json.loads(sb.run([sb.FFPROBE, "-v", "error", "-show_entries", "stream=width,height:format=duration", "-select_streams", "v:0", "-of", "json", f]).stdout)
    return o["streams"][0]["width"], o["streams"][0]["height"], float(o["format"]["duration"])


def frame(src, n, out):
    """פריים מספר n (מ-0) של המקור, בדיוק: קופצים 12 פריימים לפני ובוחרים לפי מספר."""
    sb.run([FF, "-v", "error", "-y", "-ss", "%.4f" % max(0, (n - 12) / FPS), "-i", src, "-vf", "select='eq(n\\,%d)'" % min(n, 12), "-frames:v", "1", "-fps_mode", "passthrough", out])
    if not os.path.exists(out):
        sys.exit("לא חולץ פריים %d" % n)


def card_clip(tmp, i, st, src, n, W, H, end, music_ss, fonts):
    png = os.path.join(tmp, "card%d.png" % i); cj = os.path.join(tmp, "card%d.json" % i)
    sb.save_json(dict(top=ST.get("top", ""), go=ST.get("go", ""), tab=ST.get("tab", []), kind=st.get("kind", ""), teaser=st.get("teaser", ""),
                      theme=S.get("theme") or {}, bg=sb.wp(WORK, ST["bg"]) if ST.get("bg") else None, fonts=fonts), cj)
    r = subprocess.run([sb.node(), os.path.join(sb.GFX, "card_shot.js"), png, cj, str(max(1, round(W / 1920)))], capture_output=True, text=True, encoding="utf-8", errors="replace", env=sb.node_env())
    if r.returncode or not os.path.exists(png):
        print(r.stderr[-1500:]); sys.exit("צילום הכרטיס נכשל")
    a = os.path.join(tmp, "a%d.png" % i); frame(src, n - 1, a)
    mid = CARD - 2 * PADA + 2 * XF
    ins = ["-loop", "1", "-framerate", str(FPS), "-t", "%.2f" % PADA, "-i", a, "-loop", "1", "-framerate", str(FPS), "-t", "%.2f" % mid, "-i", png]
    if end:
        ins += ["-f", "lavfi", "-t", "%.2f" % PADA, "-i", "color=c=black:s=%dx%d:r=%d" % (W, H, FPS)]
    else:
        b = os.path.join(tmp, "b%d.png" % i); frame(src, n, b)
        ins += ["-loop", "1", "-framerate", str(FPS), "-t", "%.2f" % PADA, "-i", b]
    fc = ("[0:v]scale=%d:%d,format=yuv420p,setsar=1[a];[1:v]scale=%d:%d,format=yuv420p,setsar=1[c];[2:v]scale=%d:%d,format=yuv420p,setsar=1[b];"
          "[a][c]xfade=transition=fade:duration=%.2f:offset=%.2f[ac];[ac][b]xfade=transition=fade:duration=%.2f:offset=%.2f,trim=duration=%.2f[v];"
          % (W, H, W, H, W, H, XF, PADA - XF, XF, PADA - XF + mid - XF, CARD))
    if MUSIC and os.path.exists(MUSIC):
        md = sb.duration(MUSIC)                      # נקודת ההתחלה בקטע המוזיקה: שונה לכל כרטיס, ותמיד בתוך אורך הקובץ
        ins += ["-ss", "%.2f" % (music_ss % max(1.0, md - CARD - 1)), "-t", "%.2f" % CARD, "-i", MUSIC]
        fc += "[3:a]volume=%.2f,afade=t=in:d=0.5,afade=t=out:st=%.2f:d=0.7,aresample=48000,aformat=channel_layouts=stereo[m]" % (MUSIC_VOL, CARD - 0.7)
    else:
        ins += ["-f", "lavfi", "-t", "%.2f" % CARD, "-i", "anullsrc=r=48000:cl=stereo"]
        fc += "[3:a]anull[m]"
    out = os.path.join(tmp, "card%d.mov" % i)
    sb.run([FF, "-v", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "[v]", "-map", "[m]"] + sb.venc("master", FPS) + ["-r", str(FPS), "-c:a", "pcm_s16le", "-t", "%.2f" % CARD, out])
    return out


def main():
    src = sb.wp(WORK, A.src) if A.src else os.path.join(ep, C["out_name"] + ".mp4")
    name = A.out or (C["out_name"] + ST.get("suffix", "-stops"))
    allst = sb.load_json(os.path.join(WORK, "stops", "stops.json"))
    if key not in allst:
        sys.exit("%s: אין נקודות עצירה ב-stops/stops.json (מריצים find_stops.py)" % key)
    stops = allst[key]["stops"]
    if any(s.get("cut") is None for s in stops):
        sys.exit("%s: יש עצירה שהביטוי שלה לא נמצא. מתקנים את stops_def.json ומריצים שוב find_stops.py" % key)
    fonts, _ = sb.resolve_fonts(WORK, S, A.fonts)
    W, H, dur = probe(src)
    tmp = tempfile.mkdtemp(prefix="stops-%s-" % key)
    fade = float(D.get("fade_out", 0.7))
    # גבולות הקטעים בפריימים
    segs, clips, t0 = [], [], 0
    for i, st in enumerate(stops):
        end = st["cut"] == "end"
        # בסוף: לא להיכנס להחשכה המקורית של הפרק, אחרת התמונה מתחשכת לפני הכרטיס
        c = min(st["speech_end"] + END_TAIL, dur - fade - 0.12) if end else st["cut"]
        nfr = int(round(c * FPS))
        segs.append((t0, nfr))
        clips.append(card_clip(tmp, i, st, src, nfr, W, H, end, 20 + 37 * i, fonts))
        t0 = None if end else nfr
        if end:
            break
    if t0 is not None:
        segs.append((t0, int(round(dur * FPS))))
    # הרכבה: קטעי המקור (עם fade של 12ms בשמע בכל תפר) וכרטיסים לסירוגין
    ins = ["-i", src]
    for c in clips:
        ins += ["-i", c]
    k = len(segs)
    fc = ["[0:v]split=%d%s;[0:a]asplit=%d%s" % (k, "".join("[v%d]" % j for j in range(k)), k, "".join("[s%d]" % j for j in range(k)))]
    order = []
    for j, (a, b) in enumerate(segs):
        fc.append("[v%d]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,format=yuv420p,setsar=1[sv%d]" % (j, a, b, j))
        fc.append("[s%d]atrim=start=%.4f:end=%.4f,asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.012,afade=t=out:st=%.4f:d=0.012[sa%d]"
                  % (j, a / FPS, b / FPS, (b - a) / FPS - 0.012, j))
        order.append("[sv%d][sa%d]" % (j, j))
        if j < len(clips):
            fc.append("[%d:v]format=yuv420p,setsar=1[cv%d];[%d:a]aresample=48000,aformat=channel_layouts=stereo[ca%d]" % (j + 1, j, j + 1, j))
            order.append("[cv%d][ca%d]" % (j, j))
    fc.append("".join(order) + "concat=n=%d:v=1:a=1[v][a]" % len(order))
    out = os.path.join(os.path.dirname(src), name + ".mp4")
    sb.run([FF, "-v", "error", "-y"] + ins + ["-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]"] + sb.venc("master", FPS) +
           ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", out])
    _, _, nd = probe(out)
    if max(W, H) >= 3000:
        hd = os.path.join(os.path.dirname(src), name + "-FullHD.mp4"); kb = sb.hd_kbps(nd, float(S.get("hd_target_mb", 58)))
        sb.run([FF, "-v", "error", "-y", "-i", out, "-vf", "scale=1920:1080:flags=lanczos" if W > H else "scale=1080:1920:flags=lanczos"] + sb.venc("hd", FPS, kb) +
               ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", hd])
        print("FullHD: %s  %.1f MB" % (os.path.basename(hd), os.path.getsize(hd) / 1e6))
    # מפת הזמנים: איפה כל כרטיס בגרסה החדשה
    shift, rep = 0.0, []
    for j, st in enumerate(stops[:len(clips)]):
        cut = segs[j][1] / FPS
        rep.append(dict(kind=st.get("kind"), teaser=st.get("teaser"), table=st.get("table"), cut=round(cut, 2), card_at_new=round(cut + shift, 2)))
        shift += CARD
    sb.save_json(dict(src=os.path.basename(src), out=os.path.basename(out), fps=FPS, card_sec=CARD, dur_src=round(dur, 2), dur_new=round(nd, 2), stops=rep),
                 os.path.join(os.path.dirname(src), name + ".stops.json"))
    print("%s  %.2f -> %.2f שניות  %.1f MB" % (os.path.basename(out), dur, nd, os.path.getsize(out) / 1e6))


main()
