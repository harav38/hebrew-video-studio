# -*- coding: utf-8 -*-
"""ניקוי שמע: סינון רעש קבוע (afftdn), highpass, ועוצמה אחידה לתקן הרשתות (loudnorm דו-שלבי, -14 LUFS).
שימוש: python audio_clean.py in.mp4 out.mp4 [--noise -25] [--lufs -14] [--no-denoise] [--rnnoise [sh|bd|std]]
--auto : בוחר לבד לפי מדידה של ההקלטה (noise_check של editonny): יחס דיבור/רעש 30 dB ומעלה = בלי ניקוי;
           20-30 = afftdn עם רצפת רעש נמדדת (nf = רעש+3; ברירת המחדל -50 של afftdn מבטלת את הפרופיל בשקט); מתחת ל-20 = RNNoise.
           מדפיס גם אבחון קליפינג והד. דגל מפורש (--rnnoise / --no-denoise / --noise) גובר על הבחירה האוטומטית.
--rnnoise: במקום afftdn, ניקוי רעש דיבור עם רשת RNNoise (פילטר arnndn של ffmpeg, מודלים ב-tools\\models\\rnnoise).
           מודלים: bd = ברירת המחדל (רצפת הרעש הנמוכה ביותר בבדיקה: -30.5 dBFS מול -25.3 של afftdn), sh = דיבור, std = רעש קבוע.
           כבוי כברירת מחדל: halacha_auto.py לא מושפע. ההשהיה של arnndn נמדדה (+15ms) ומפוצה.
--deepfilter [dB]: ניקוי רעש דיבור עם DeepFilterNet 0.5.6 (קובץ הרצה ב-tools\\deepfilter, רץ על המעבד, כ-10% מזמן אמת).
           המספר = תקרת ההנמכה ב-dB (ברירת מחדל 18: משאיר מעט אווירת חדר; 100 = ניקוי מלא, עלול להישמע "סטרילי").
           נמדד על הקלטת אירוע אמיתית: רצפת רעש -37 במקור, -51 RNNoise, -53.3 עם 18, -71.3 עם 100; היסט 0ms (דגל -D של הכלי).
           כבוי כברירת מחדל ולא נבחר ב---auto: halacha_auto.py לא מושפע. לא נבדק בהאזנה."""
import os, sys, argparse, json, re, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from common import *
RNNOISE_DIR = tool_path("models", "rnnoise")
ap = argparse.ArgumentParser(); ap.add_argument("inp"); ap.add_argument("out")
ap.add_argument("--noise", type=float, default=-25); ap.add_argument("--lufs", type=float, default=-14)
ap.add_argument("--no-denoise", action="store_true")
ap.add_argument("--rnnoise", nargs="?", const="bd", default=None, metavar="MODEL")
ap.add_argument("--rnnoise-mix", type=float, default=0.9); ap.add_argument("--auto", action="store_true")
ap.add_argument("--deepfilter", nargs="?", const=18.0, default=None, type=float, metavar="DB"); a = ap.parse_args()
DEEPFILTER = tool_path("deepfilter", "deep-filter.exe")
DF_TMP = None
pre = ["highpass=f=80"]
CWD = None
a.inp = os.path.abspath(a.inp); a.out = os.path.abspath(a.out)
auto_note = ""
if a.auto:
    import audiowave as aw
    audio, sr, db, th, _ = aw.analyze(a.inp)
    noise, snr, verdict = aw.noise_profile(db, th)
    clip = aw.clipping_report(audio); echo = aw.echo_report(db, th)
    explicit = a.rnnoise or a.no_denoise or a.noise != -25 or a.deepfilter is not None
    if not explicit:
        if snr >= 30:
            a.no_denoise = True
        elif snr >= 20:
            a.noise = max(-80, min(-20, round(noise + 3)))
        else:
            a.rnnoise = "bd"
    auto_note = (f"אבחון: דיבור {th['loud']} dBFS, רעש {noise} ({verdict}, יחס {snr} dB); קליפינג: {clip['verdict']}; הד: {echo['verdict']}"
                 + (f" (זנב {echo['tail']}s)" if echo.get("tail") else "") + ("; בחירה: " + ("בלי ניקוי" if a.no_denoise else f"RNNoise {a.rnnoise}" if a.rnnoise else f"afftdn nf={a.noise}") if not explicit else "; דגל ידני גובר"))
    print(auto_note)
    if clip["verdict"] == "קליפינג":
        print("  שים לב: ההקלטה קלופה (עברה את התקרה); אי אפשר לשחזר, ניקוי לא יעזור לזה. לציין למשתמש.")
AIN = ["-i", a.inp]          # קלט השמע לשני המעברים
MAPS = []                    # מיפוי במעבר השני (ריק = ברירת המחדל של ffmpeg, כמו תמיד)
if a.deepfilter is not None:
    if not os.path.isfile(DEEPFILTER):
        raise SystemExit(f"DeepFilterNet לא נמצא: {DEEPFILTER}")
    # הכלי מקבל WAV 48kHz וכותב קובץ באותו שם לתיקיית פלט. -D מפצה על ההשהיה שלו (נמדד: היסט 0ms).
    # הפלט קצר ב-30ms מהמקור (הפריים החלקי בסוף), ולכן apad משלים שקט עד אורך המקור
    DF_TMP = tempfile.mkdtemp(prefix="dfclean_")
    raw = os.path.join(DF_TMP, "a.wav")
    rx = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", a.inp, "-vn", "-ar", "48000", "-c:a", "pcm_s16le", raw],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if rx.returncode:
        raise SystemExit("חילוץ שמע ל-DeepFilterNet נכשל:\n" + rx.stderr[-1500:])
    rd = subprocess.run([DEEPFILTER, "-D", "-a", str(a.deepfilter), "-o", os.path.join(DF_TMP, "out"), raw],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    dfwav = os.path.join(DF_TMP, "out", "a.wav")
    if rd.returncode or not os.path.isfile(dfwav):
        shutil.rmtree(DF_TMP, ignore_errors=True)
        raise SystemExit("DeepFilterNet נכשל:\n" + (rd.stderr or rd.stdout or "")[-1500:])
    dur = probe(a.inp)["duration"]
    AIN = ["-i", dfwav]
    MAPS = ["-map", "1:v?", "-map", "0:a"]
    pre += [f"apad=whole_dur={dur:.3f}"]
elif a.rnnoise:
    model = os.path.join(RNNOISE_DIR, a.rnnoise + ".rnnn")
    if not os.path.isfile(model):
        raise SystemExit(f"מודל RNNoise לא נמצא: {model}")
    # arnndn דורש 48kHz. נתיב מלא עם C: שובר את מחרוזת הפילטר (גם עם בריחה \:, נבדק),
    # ולכן ffmpeg רץ מתוך תיקיית המודלים ומקבל שם קובץ יחסי. mix<1 משאיר קצת מהמקור כדי שהקול לא יישמע "מתכתי"
    CWD = RNNOISE_DIR
    # arnndn של ffmpeg 9 מוציא NaN ב-480 הדגימות האחרונות (10ms, הפריים החלקי בסיום; נבדק) וה-AAC נכשל על זה,
    # לכן חותכים 20ms מהסוף מיד אחריו
    dur = probe(a.inp)["duration"]
    pre += ["aresample=48000", f"arnndn=m={a.rnnoise}.rnnn:mix={a.rnnoise_mix}", f"atrim=0:{max(0.1, dur - 0.02):.3f}"]
elif not a.no_denoise:
    pre += [f"afftdn=nf={a.noise}:nr=12:tn=1"]
chain1 = ",".join(pre + [f"loudnorm=I={a.lufs}:TP=-1.5:LRA=11:print_format=json"])
r = subprocess.run([FFMPEG, "-hide_banner", *AIN, "-af", chain1, "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CWD)
m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
if not m:
    raise SystemExit("מדידת loudnorm נכשלה:\n" + r.stderr[-1500:])
j = json.loads(m.group(0))
ln = (f"loudnorm=I={a.lufs}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
      f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true:print_format=summary")
# afftdn/loudnorm מאחרים את השמע ב-~25ms יחסית לווידאו (נמדד בקורלציה מול המקור, קבוע לאורך הסרטון);
# קיצוץ 25ms מתחילת השמע מחזיר לאפס (adelay הכפיל את האיחור ל-50ms, נבדק)
# עם RNNoise השמע יוצא 15ms *מוקדם* יותר מאשר עם afftdn (נמדד בקורלציה מול המקור: עם קיצוץ 25ms הפלט הקדים
# ב-15.2ms, עם 40ms הקדים ב-30.2ms), ולכן איתו חותכים רק 10ms
# עם DeepFilterNet אין afftdn ולכן אין מה לקצץ (נמדד: עם קיצוץ 25ms השמע הקדים ב-25ms; loudnorm לבדו לא מאחר)
# גם ב---no-denoise אין afftdn: עד היום נחתכו שם 25ms והשמע הקדים ב-25ms (נמדד); עכשיו 0
lead = 0.0 if (DF_TMP or (a.no_denoise and not a.rnnoise)) else 0.010 if a.rnnoise else 0.025
chain2 = ",".join(pre + [ln, "aresample=48000", f"atrim=start={lead:.3f}", "asetpts=PTS-STARTPTS"])
VIN = ["-i", a.inp] if DF_TMP else []   # עם DeepFilterNet: קלט 0 = השמע הנקי, קלט 1 = המקור (לווידאו)
r2 = subprocess.run([FFMPEG, "-v", "error", "-y", *AIN, *VIN, *MAPS, "-af", chain2, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", a.out],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CWD)
if DF_TMP:
    shutil.rmtree(DF_TMP, ignore_errors=True)
if r2.returncode:
    raise SystemExit("ניקוי שמע נכשל:\n" + r2.stderr[-2000:])
mode = f"DeepFilterNet (תקרה {a.deepfilter:g} dB)" if DF_TMP else f"RNNoise ({a.rnnoise})" if a.rnnoise else ("בלי ניקוי רעש" if a.no_denoise else "afftdn")
print(f"שמע: נמדד {float(j['input_i']):.1f} LUFS → יעד {a.lufs} LUFS; {mode} → {a.out}")
