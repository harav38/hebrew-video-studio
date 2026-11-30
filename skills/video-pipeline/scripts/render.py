# -*- coding: utf-8 -*-
"""הרכבה סופית: וידאו + כתוביות ASS (+ מוזיקת רקע עם fade) → MP4 לרשתות (H.264 nvenc, AAC).
שימוש: python render.py in.mp4 out.mp4 [--ass captions.ass] [--music path.mp3 --music-vol 0.12] [--vf "..."] [--cq 19]
                 [--duck] [--cover 1.0] [--draft] [--below-voice 22] [--normalize] [--sample 30-42]
--duck        : המוזיקה יורדת אוטומטית כשיש דיבור ועולה בשקט (sidechaincompress). עם --duck אפשר --music-vol גבוה יותר (0.25).
--cover T     : מצרף תמונת תצוגה (attached_pic) מהפריים בשנייה T, כדי שבדרייב ובסייר רואים פריים עם פנים ולא שחור.
--draft       : טיוטה מהירה לסבב תיקונים: גובה 540, cq 32, preset מהיר. לא למסירה.
--below-voice : (שיטת mix_music של editonny) עוצמת המוזיקה נקבעת *יחסית לקול*: נמדד LUFS של הדיבור ושל
                הרצועה, והמוזיקה מכוונת ל-N dB מתחת לדיבור (20-24 טיפוסי; 28 ומעלה לא נשמע בטלפון). מחליף את --music-vol.
                ההנמכה בזמן דיבור מוגבלת ל---duck-db (8) דרך mix של sidechaincompress, פחות "שאיבה" מדחיסה מלאה.
--normalize   : אחרי ההרכבה: loudnorm דו-שלבי של המיקס הסופי ל-14- LUFS (רק השמע מקודד מחדש, הווידאו מועתק), ובדיקת
                true peak של ה-AAC: אם מעל 1.0- dBTP מורידים ומקודדים שוב (עד 3 פעמים; מקודד AAC מוסיף שיאים בין-דגימתיים).
--sample S-E  : מרנדר רק את הטווח (שניות) עם כל הטיפולים, לדגימה של 8-15 שניות סביב התפר הקשה לפני רינדור מלא.
כל הדגלים כבויים כברירת מחדל: halacha_auto.py לא מושפע."""
import os, sys, argparse, shutil, tempfile, json, re
sys.path.insert(0, os.path.dirname(__file__))
from common import *
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--ass"); ap.add_argument("--music"); ap.add_argument("--music-vol", type=float, default=0.12)
ap.add_argument("--vf", default=""); ap.add_argument("--cq", type=int, default=19); ap.add_argument("--fade", type=float, default=2.0)
ap.add_argument("--duck", action="store_true", help="הנמכת המוזיקה מתחת לדיבור")
ap.add_argument("--duck-ratio", type=float, default=8.0); ap.add_argument("--duck-threshold", type=float, default=0.02)
ap.add_argument("--cover", type=float, default=None, metavar="SEC", help="תמונת תצוגה מהפריים בשנייה זו")
ap.add_argument("--draft", action="store_true", help="טיוטה מהירה 540p")
ap.add_argument("--below-voice", type=float, default=None, metavar="DB", help="מוזיקה N dB מתחת לדיבור (נמדד)")
ap.add_argument("--duck-db", type=float, default=8.0, help="עם --below-voice: כמה dB נוספים המוזיקה יורדת בזמן דיבור")
ap.add_argument("--normalize", action="store_true", help="loudnorm על המיקס הסופי + בדיקת true peak אחרי AAC")
ap.add_argument("--lufs", type=float, default=-14); ap.add_argument("--tp", type=float, default=-1.0)
ap.add_argument("--sample", default=None, metavar="S-E", help="לרנדר רק טווח שניות, למשל 30-42")
ap.add_argument("--progress", nargs="?", const="E8B84A", default=None, metavar="RRGGBB", help="פס התקדמות דק בתחתית לכל אורך הסרטון (רילס משיעור); צבע ברירת מחדל זהב")
ap.add_argument("--behind", default=None, metavar="BASE", help="כותרת מאחורי הדובר: בסיס הקבצים ש-title_auto.py behind יצר (BASE.behind.ass + BASE.behind-mask.mkv + BASE.behind.json). כבוי כברירת מחדל")
a = ap.parse_args()
info = probe(a.inp); dur = info["duration"]
# האורך הקובע הוא של זרם הווידאו (לא של הקובץ): אחרי Demucs השמע יצא ארוך מהווידאו ב-60-250ms ו-verify_output נכשל
try:
    _vd = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", a.inp],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
    if _vd and float(_vd) > 0:
        dur = float(_vd)
except Exception:
    pass
seek = []
if a.sample:
    s0, s1 = [float(x) for x in a.sample.split("-")]
    s1 = min(s1, dur); seek = ["-ss", f"{s0:.3f}", "-to", f"{s1:.3f}"]; dur = s1 - s0
work = tempfile.mkdtemp(prefix="render-")  # נתיב ASCII: הפילטר ass לא אוהב נקודתיים ועברית בנתיב
shutil.copytree(FONTS_DIR, os.path.join(work, "fonts"), ignore=shutil.ignore_patterns("*.txt"))
vf = [a.vf] if a.vf else []
behind_note = ""
if a.behind:
    # כותרת מאחורי הדובר: אחרי החיתוך ולפני הכתוביות. הכותרת נצרבת על עותק אחד של התמונה, ועל העותק השני
    # מולבשת מסכת האדם (alphamerge) והוא מונח מעל. אותם פיקסלים מאותו מקור, כך שאין הבדל צבע; אחרי שהכותרת נעלמת השכבה כבויה.
    bj = load_json(a.behind + ".behind.json")
    if a.sample and float(a.sample.split("-")[0]) > 0:
        behind_note = "כותרת מאחורי הדובר דולגה (דגימה שלא מתחילה ב-0)"
    else:
        shutil.copy(a.behind + ".behind.ass", os.path.join(work, "behind.ass")); shutil.copy(a.behind + ".behind-mask.mkv", os.path.join(work, "behind-mask.mkv"))
        vf.append("split[bh_a][bh_b];[bh_a]ass=behind.ass:fontsdir=fonts[bh_t];"
                  f"movie=behind-mask.mkv,scale={bj['w']}:{bj['h']}:flags=bicubic,format=gray[bh_m];[bh_b][bh_m]alphamerge[bh_p];"
                  f"[bh_t][bh_p]overlay=eof_action=pass:enable='lt(t,{bj['until']})'")
        behind_note = f"כותרת מאחורי הדובר ({bj['size']}px)"
if a.ass:
    shutil.copy(a.ass, os.path.join(work, "captions.ass")); vf.append("ass=captions.ass:fontsdir=fonts")
    if a.sample:
        vf[-1] = f"setpts=PTS+{s0:.3f}/TB,ass=captions.ass:fontsdir=fonts,setpts=PTS-STARTPTS"  # הכתוביות לפי הזמן המקורי
if a.progress:
    # פס התקדמות: 0.7% מהגובה, צומח עם הזמן (drawbox מקבל t בביטויים, נבדק ב-ffmpeg 9). לפני הכתוביות כדי שלא יכסה אותן.
    vf.insert(0, f"drawbox=x=0:y=ih-max(8\\,ih*0.007):w='iw*t/{dur:.3f}':h=max(8\\,ih*0.007):color=0x{a.progress}@0.9:t=fill")
if a.draft:
    vf.append("scale=-2:540")
# סדר הארגומנטים: כל הכניסות (-i) קודם, ורק אחר כך filter_complex ומיפוי (אחרת ffmpeg קורא את -i כאפשרות פלט)
cmd = [FFMPEG, "-v", "error", "-y", *seek, "-i", os.path.abspath(a.inp)]
n_in = 1
music_vol = a.music_vol; below_note = ""
if a.music and a.below_voice is not None and info["has_audio"]:
    import audiowave as aw
    Lv = aw.measure_loudness(a.inp)["input_i"]; Lm = aw.measure_loudness(a.music)["input_i"]
    target = Lv - a.below_voice  # LUFS יעד למוזיקה לפני ההנמכה
    music_vol = round(10 ** ((target - Lm) / 20), 4)
    below_note = f"קול {Lv:.1f} LUFS, רצועה {Lm:.1f} → מוזיקה ב-{target:.1f} ({a.below_voice:.0f} dB מתחת לקול), volume={music_vol}"
if a.music:
    cmd += ["-stream_loop", "-1", "-i", os.path.abspath(a.music)]; n_in += 1
cover = None
if a.cover is not None and not a.draft:
    cover = os.path.join(work, "cover.png")
    run([FFMPEG, "-v", "error", "-y", "-ss", f"{min(a.cover, max(0, info['duration'] - 0.1)):.3f}", "-i", os.path.abspath(a.inp),
         "-frames:v", "1", cover])
    cmd += ["-i", cover]; cover_idx = n_in; n_in += 1
if a.music:
    music = (f"[1:a]atrim=0:{dur:.3f},volume={music_vol},afade=t=in:d={a.fade},"
             f"afade=t=out:st={max(0, dur - a.fade - 1):.3f}:d={a.fade + 1}[m]")
    if (a.duck or a.below_voice is not None) and info["has_audio"]:
        if a.below_voice is not None:
            # sidechain לפי mix_music של editonny: סף 30 dB מתחת לקול, יחס 20, attack 15 / release 350, knee 2, RMS;
            # mix מגביל את ההנמכה ל-duck-db (8 dB) במקום דחיסה מלאה
            thr_lin = min(0.5, max(0.000977, 10 ** ((Lv - 30) / 20)))
            mix = 1 - 10 ** (-a.duck_db / 20)
            sc = f"sidechaincompress=threshold={thr_lin:.6f}:ratio=20:attack=15:release=350:knee=2:detection=rms:link=maximum:mix={mix:.4f}"
        else:
            sc = f"sidechaincompress=threshold={a.duck_threshold}:ratio={a.duck_ratio}:attack=40:release=500:makeup=1"
        # המוזיקה (כניסה ראשונה) נדחסת לפי הדיבור (כניסה שנייה); הדיבור עצמו לא משתנה
        # הקול מרופד בשקט לאורך הווידאו (tighten + audio_clean מקצרים את השמע ב-60-85ms, ובקרת האיכות דורשת עד 50ms)
        fc = (f"[0:a]apad=whole_dur={dur:.3f}[vp];[vp]asplit=2[v1][v2];{music};"
              f"[m][v2]{sc}[md];"
              f"[v1][md]amix=inputs=2:duration=first:normalize=0[a0];[a0]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[a]")
    else:
        fc = f"[0:a]apad=whole_dur={dur:.3f}[vp];{music};[vp][m]amix=inputs=2:duration=first:normalize=0[a0];[a0]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[a]"
    cmd += ["-filter_complex", fc, "-map", "0:v", "-map", "[a]"]
elif info["has_audio"]:
    # גם בלי מוזיקה השמע מרופד לאורך הווידאו (לא רק בענף המוזיקה)
    cmd += ["-filter_complex", f"[0:a]apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},asetpts=PTS-STARTPTS[a]", "-map", "0:v", "-map", "[a]"]
elif cover:
    cmd += ["-map", "0:v", "-map", "0:a?"]
if cover:
    cmd += ["-map", f"{cover_idx}:v"]
if vf:
    cmd += ["-vf", ",".join(vf)]
enc = nvenc_args(32 if a.draft else a.cq)
if a.draft:
    enc = [("p1" if x == "p5" else x) for x in enc]
if cover:
    # הקידוד וה-pix_fmt רק לזרם הווידאו הראשי; התמונה המצורפת נשארת PNG
    enc = [("-c:v:0" if x == "-c:v" else "-pix_fmt:v:0" if x == "-pix_fmt" else x) for x in enc]
    enc += ["-c:v:1", "png", "-disposition:v:1", "attached_pic"]
# -shortest רק בלי תמונת תצוגה: זרם התמונה הוא פריים אחד, ו--shortest היה קוצץ את כל הסרטון ל-0 שניות (נבדק).
# עם מוזיקה המוזיקה ממילא נחתכת לאורך הסרטון (atrim + amix duration=first).
cmd += [*enc, "-c:a", "aac", "-b:a", "192k", *([] if cover else ["-shortest"]), os.path.abspath(a.out)]
r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode:
    shutil.rmtree(work, ignore_errors=True)
    raise SystemExit("רינדור נכשל:\n" + r.stderr[-2000:] + "\nהפקודה: " + " ".join(cmd))

norm_note = ""
if a.normalize and info["has_audio"]:
    import audiowave as aw
    out_abs = os.path.abspath(a.out); tmp_out = os.path.join(work, "norm" + os.path.splitext(a.out)[1])
    gain = 0.0
    for attempt in range(3):
        L = aw.measure_loudness(out_abs)
        ln = (f"loudnorm=I={a.lufs}:TP={a.tp - 0.5}:LRA=11:measured_I={L['input_i']}:measured_TP={L['input_tp']}:measured_LRA={L['input_lra']}"
              f":measured_thresh={L['input_thresh']}:offset={L['target_offset']}:linear=true")
        af = (f"volume={gain:.2f}dB," if gain else "") + ln + ",aresample=48000"
        # רק השמע: הווידאו (וכל זרם נוסף, כמו תמונת התצוגה) מועתק
        r2 = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", out_abs, "-map", "0", "-c", "copy", "-c:a", "aac", "-b:a", "192k", "-af", af, tmp_out],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r2.returncode:
            norm_note = " (הנרמול נכשל: " + r2.stderr[-300:].strip() + ")"; break
        L2 = aw.measure_loudness(tmp_out); tp = max(L2["input_tp"], L2["tp_ebur"])
        norm_note = f"; נרמול: {L['input_i']:.1f} → {L2['input_i']:.1f} LUFS, true peak {tp:.2f} dBTP"
        if tp <= a.tp + 0.05:
            shutil.move(tmp_out, out_abs); break
        gain += (a.tp - tp) - 0.15  # ה-AAC הוסיף שיאים: להוריד עוד קצת ולקודד שוב
        if attempt == 2:
            shutil.move(tmp_out, out_abs); norm_note += " (עדיין מעל היעד אחרי 3 ניסיונות)"
shutil.rmtree(work, ignore_errors=True)
o = probe(a.out)
extras = [x for x, on in ((behind_note, behind_note), ("טיוטה", a.draft), ("דגימה " + (a.sample or ""), a.sample), ("פס התקדמות", a.progress), ("מוזיקה יורדת מתחת לדיבור", (a.duck or a.below_voice is not None) and a.music), ("תמונת תצוגה", cover)) if on]
print(f"רינדור: {o['width']}x{o['height']}, {o['duration']:.1f}s, {os.path.getsize(a.out)//1048576}MB"
      + (f" ({', '.join(extras)})" if extras else "") + (f"; {below_note}" if below_note else "") + norm_note + f" → {a.out}")
