# -*- coding: utf-8 -*-
r"""
radio_reel.py - רילס "שידור" מתוך תוכנית רדיו (הקלטה שהיא שמע עם תמונה קבועה).
במקום face_crop על תמונה דוממת: HyperFrames מרנדר אולפן כהה-חם עם זהב (תמונת הדובר עם זום איטי וזוהר שנושם עם הקול,
לוגו התחנה, תג "מתוך השידור", כותרת מונפשת, גל קול בזהב, כתוביות קריוקי, שורת שם), ואז ffmpeg מוסיף אפקטי פתיחה/סיום
מסונתזים (sfx.py), מוזיקה שקטה מתחת לקול ונרמול (render.py), ובקרת איכות (verify_output.py).

קלט: תיקיית העבודה של השיעור (כמו ב-produce_reels) ומספר רילס. משתמש בקבצים שכבר קיימים:
  reel<n>-audio.mp4 (שמע נקי אחרי הידוק) + reel<n>-tight.transcript.aligned.json (זמני מילים) + קטעים.json (כותרת, סוג).
שימוש: python radio_reel.py <work> --reel N [--photo img] [--logo img] [--program "<שם התוכנית>"] [--station "<שם התחנה>"]
       [--live-text "מתוך השידור"] [--footer-right "שישי 12:00"] [--out <mp4>] [--draft] [--no-music] [--keep]
התבנית: ..\radio-template\index.html (+fonts). התמונה, הלוגו, שם התחנה ושורת השם: מההגדרות (radio.*) או מהדגלים.
בלי לוגו (radio.logo ריק ובלי --logo) הסרטון מופק בלי לוגו; בלי תמונה (radio.photo ריק ובלי --photo) המסגרת מקבלת רקע כהה חלק.
דורש את הסקריפט extract-audio-data.py של הסקיל החיצוני gsap (לא מצורף): radio.extract_audio_script בהגדרות, או הסקיל מותקן
בתיקיית הסקילים של המשתמש. הרינדור בתיקייה ASCII זמנית (HyperFrames נופל על נתיבים עבריים ב-init).
"""
import os, sys, re, json, shutil, argparse, subprocess, tempfile, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FFMPEG, FFPROBE, probe, load_json, nvenc_args, cfg, tool_path, state_dir, MUSIC_DIR, SKILLS_DIR, SPEAKER_NAME

S = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(os.path.dirname(S), "radio-template")
HF_CWD = tool_path("hyperframes")
HF = os.path.join(HF_CWD, "node_modules", ".bin", "hyperframes.cmd")
# ניתוח השמע לגל הקול ולזוהר: סקריפט של הסקיל החיצוני gsap (לא מצורף לחבילה). מחפשים לפי הסדר: radio.extract_audio_script בהגדרות,
# תיקיית הסקילים שבהגדרות, ותיקיית הסקילים של המשתמש.
_EXTRACT_CANDS = [cfg("radio.extract_audio_script", ""),
                  os.path.join(SKILLS_DIR, "gsap", "scripts", "extract-audio-data.py"),
                  os.path.join(os.path.expanduser("~"), ".claude", "skills", "gsap", "scripts", "extract-audio-data.py")]
EXTRACT = next((c for c in _EXTRACT_CANDS if c and os.path.isfile(c)), "")
RENDER_ROOT = state_dir("radio-render")
MUSIC = {"רגוע": ["רגוע\\Heartwarming - Kevin MacLeod.mp3", "רגוע\\Meditation Impromptu 01 - Kevin MacLeod.mp3"],
         "מרומם": ["מרומם\\Inspired - Kevin MacLeod.mp3", "מרומם\\Wholesome - Kevin MacLeod.mp3"],
         "שמח": ["שמח\\Carefree - Kevin MacLeod.mp3"]}
TYPE_MOOD = {"סיפור": "רגוע", "רגש": "רגוע", "משל": "שמח", "הומור": "שמח", "אקטואלי": "מרומם", "נצחי": "מרומם", "שימושי": "מרומם", "מקור": "מרומם"}
PY = sys.executable


def sh(cmd, cwd=None, ok=(0,), timeout=3600):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if r.returncode not in ok:
        raise RuntimeError(f"{os.path.basename(str(cmd[0]))} נכשל ({r.returncode}):\n" + (r.stdout[-1500:] + "\n" + r.stderr[-1500:]).strip())
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work"); ap.add_argument("--reel", type=int, required=True)
    ap.add_argument("--photo", default=cfg("radio.photo", ""), help="תמונת הדובר (ברירת מחדל: radio.photo בהגדרות; ריק = רקע כהה בלי תמונה)")
    ap.add_argument("--logo", default=cfg("radio.logo", ""), help="לוגו התחנה או הערוץ, png/svg/jpg (ברירת מחדל: radio.logo בהגדרות; ריק = בלי לוגו)")
    ap.add_argument("--focus", default="0.5,0.35", help="נקודת המיקוד בחיתוך התמונה, x,y באחוזים (0-1); ברירת מחדל מרכז-למעלה")
    ap.add_argument("--program", default=cfg("radio.program", ""), help="שם התוכנית")
    ap.add_argument("--station", default=cfg("radio.station", ""), help="שם התחנה")
    ap.add_argument("--live-text", default=cfg("radio.live_text", "מתוך השידור"))
    ap.add_argument("--footer-name", default=cfg("radio.footer_name", SPEAKER_NAME))
    ap.add_argument("--footer-right", default="")
    ap.add_argument("--title", default=None, help="לדרוס את הכותרת מקטעים.json")
    ap.add_argument("--out", default=None); ap.add_argument("--draft", action="store_true")
    ap.add_argument("--no-music", action="store_true"); ap.add_argument("--keep", action="store_true", help="לא למחוק את תיקיית הרינדור")
    ap.add_argument("--below-voice", default="24"); ap.add_argument("--sfx-peak", default="0.13")
    a = ap.parse_args()

    work = os.path.abspath(a.work); n = a.reel; b = f"reel{n}"
    audio_src = os.path.join(work, b + "-audio.mp4")
    aligned = os.path.join(work, b + "-tight.transcript.aligned.json")
    for p in (audio_src, aligned):
        if not os.path.exists(p):
            raise SystemExit(f"חסר: {p}")
    segs = load_json(os.path.join(work, "קטעים.json"))["segments"]
    seg = segs[n - 1] if n - 1 < len(segs) else {}
    title = a.title or seg.get("title", "")
    typ = (seg.get("type") or "").split("/")[0].strip()
    tr = load_json(aligned)
    dur = float(tr.get("duration") or probe(audio_src)["duration"])
    dur = round(min(dur, float(probe(audio_src)["duration"])), 3)
    words = [{"text": w["text"], "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3), **({"speaker": w["speaker"]} if w.get("speaker") in ("host",) else {})}
             for w in tr["words"] if w.get("text", "").strip()]

    # תיקיית רינדור ASCII
    os.makedirs(RENDER_ROOT, exist_ok=True)
    rd = os.path.join(RENDER_ROOT, f"r{int(time.time())}-{n}")
    shutil.copytree(TEMPLATE, rd)
    # משך הקומפוזיציה: HyperFrames קורא את data-duration מה-HTML עצמו (לא מ-JS), לכן כותבים אותו לקובץ
    ih = os.path.join(rd, "index.html"); html = open(ih, encoding="utf-8").read()
    html = html.replace('data-duration="60"', f'data-duration="{dur}"')
    open(ih, "w", encoding="utf-8").write(html)
    # התמונה: חיתוך מראש ליחס המסגרת (940x1000) בגודל כפול, JPEG. PNG של 3840x2160 יצא פסיפס משובש ברינדור.
    # בלי תמונה (radio.photo ריק ובלי --photo): המסגרת מקבלת רקע כהה חלק, והכותרת, גל הקול והכתוביות נשארים כרגיל.
    src_photo = a.photo
    if src_photo and not os.path.isfile(src_photo):
        raise SystemExit(f"קובץ התמונה לא נמצא: {src_photo} (radio.photo בהגדרות או --photo; להשאיר ריק כדי להפיק בלי תמונה)")
    os.makedirs(os.path.join(rd, "assets"), exist_ok=True)
    # הלוגו: מועתק לתיקיית הרינדור ונכנס ל-HTML; בלי לוגו התבנית נשארת עם מקום ריק
    logo_rel = ""
    if a.logo:
        if not os.path.isfile(a.logo):
            raise SystemExit(f"קובץ הלוגו לא נמצא: {a.logo} (radio.logo בהגדרות או --logo; להשאיר ריק כדי להפיק בלי לוגו)")
        logo_rel = "assets/logo" + os.path.splitext(a.logo)[1].lower()
        shutil.copy2(a.logo, os.path.join(rd, logo_rel.replace("/", os.sep)))
        html = html.replace('<span class="logo-slot" id="logo"></span>', f'<img class="logo" id="logo" src="{logo_rel}" alt="" />')
        open(ih, "w", encoding="utf-8").write(html)
    fx, fy = (float(x) for x in a.focus.split(","))
    pw, ph = 1880, 2000
    if not src_photo:
        print("אין תמונת דובר בהגדרות (radio.photo) ולא הועבר --photo: הרילס מופק עם רקע כהה בלי תמונה")
        sh([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x1a2030:s={pw}x{ph}:d=1", "-vf", "vignette=PI/4", "-frames:v", "1", "-q:v", "2",
            os.path.join(rd, "assets", "photo.jpg")])
    else:
        sh([FFMPEG, "-v", "error", "-y", "-i", src_photo, "-vf",
            f"scale={pw}:{ph}:force_original_aspect_ratio=increase:flags=lanczos,crop={pw}:{ph}:(iw-{pw})*{fx}:(ih-{ph})*{fy},unsharp=5:5:0.5", "-q:v", "2",
            os.path.join(rd, "assets", "photo.jpg")])
    # שמע: m4a לקומפוזיציה (HyperFrames מקודד אותו לתוך ה-MP4) + wav לניתוח
    voice = os.path.join(rd, "voice.m4a"); wav = os.path.join(rd, "voice.wav")
    sh([FFMPEG, "-v", "error", "-y", "-i", audio_src, "-t", str(dur), "-vn", "-c:a", "aac", "-b:a", "192k", voice])
    sh([FFMPEG, "-v", "error", "-y", "-i", audio_src, "-t", str(dur), "-vn", "-ac", "1", "-ar", "44100", wav])
    if not EXTRACT:
        raise SystemExit("חסר הסקריפט extract-audio-data.py של הסקיל gsap (ניתוח השמע לגל הקול). מה עושים: מתקינים את הסקיל gsap כך "
                         "שהקובץ יהיה ב-%USERPROFILE%\\.claude\\skills\\gsap\\scripts\\extract-audio-data.py, "
                         "או ממלאים את הנתיב המלא שלו ב-radio.extract_audio_script בקובץ ההגדרות.")
    sh([PY, "-I", EXTRACT, wav, "-o", os.path.join(rd, "audio-data.json"), "--fps", "30", "--bands", "16"])
    audio_data = json.load(open(os.path.join(rd, "audio-data.json"), encoding="utf-8"))
    program_html = ""
    if a.program:
        program_html = f"<b>{a.program}</b> · {a.station}" if a.station else f"<b>{a.program}</b>"
    elif a.station:
        program_html = a.station
    data = {"duration": dur, "title": title, "words": words, "programHtml": program_html, "footerName": a.footer_name,
            "footerRight": a.footer_right, "liveText": a.live_text, "photo": "assets/photo.jpg", "logo": logo_rel}
    with open(os.path.join(rd, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.RADIO = " + json.dumps(data, ensure_ascii=False) + ";\nwindow.AUDIO_DATA = " + json.dumps(audio_data) + ";\n")

    # רינדור HyperFrames
    t0 = time.time()
    hf_out = os.path.join(rd, "hf.mp4")
    cmd = [HF, "render", "--output", hf_out, "--fps", "30", "--quality", "draft" if a.draft else "high"]
    lint = subprocess.run([HF, "lint"], cwd=rd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if lint.returncode:
        print("lint:", (lint.stdout + lint.stderr)[-1200:])
    out = sh(cmd, cwd=rd, timeout=5400)
    if not os.path.exists(hf_out):
        raise SystemExit("הרינדור לא יצר קובץ:\n" + out[-2000:])
    info = probe(hf_out)
    print(f"HyperFrames: {info['width']}x{info['height']}, {info['duration']:.1f}s, {time.time()-t0:.0f} שניות")

    # אפקטי פתיחה/סיום מסונתזים: "כוונון" (whoosh) ואז צליל עדין כשהלוגו נכנס, וצליל רך בסיום
    sfx = os.path.join(rd, "sfx.wav")
    sh([PY, "-I", os.path.join(S, "sfx.py"), sfx, "--total", str(dur), "--event", "whoosh@0.05", "--event", "chime@0.55",
        "--event", f"chime@{max(1.0, dur - 1.3):.2f}", "--peak", a.sfx_peak])
    mixed = os.path.join(rd, "hf-sfx.mp4")
    sh([FFMPEG, "-v", "error", "-y", "-i", hf_out, "-i", sfx, "-filter_complex", "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]",
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", mixed])

    # מוזיקה מתחת לקול + נרמול (render.py), ושם קובץ כמו ברילס רגיל
    date = time.strftime("%Y-%m-%d")
    slug = os.path.basename(work)
    slug = re.sub(r"^שיעור-", "", slug); slug = re.sub(r"-\d{4}-\d{2}-\d{2}$", "", slug)
    short = "-".join(re.sub(r"[*?!,.:\"']", "", title).split()[:4])
    out_name = a.out or os.path.join(work, f"{slug}-{n}-{short}-רדיו-{date}.mp4")
    rargs = [PY, "-I", os.path.join(S, "render.py"), mixed, out_name, "--normalize"]
    if not a.no_music:
        mood = TYPE_MOOD.get(typ, "מרומם")
        music = random.Random(n * 7 + len(title)).choice(MUSIC[mood])
        if os.path.isfile(os.path.join(MUSIC_DIR, music)):
            rargs += ["--music", os.path.join(MUSIC_DIR, music), "--below-voice", a.below_voice]
        else:
            print(f"קובץ המוזיקה לא נמצא בתיקיית המוזיקה ({music}): הרילס מופק בלי מוזיקה"); music = ""
    else:
        music = ""
    rout = sh(rargs, cwd=work)
    print(rout.strip().splitlines()[-1][:160] if rout.strip() else "render.py: בלי פלט")

    # בקרת איכות (בלי --faces: אין וידאו פנים, התמונה קבועה)
    ver = subprocess.run([PY, "-I", os.path.join(S, "verify_output.py"), out_name], cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    vline = ver.stdout.strip().splitlines()[-1] if ver.stdout.strip() else ver.stderr.strip()[-200:]
    print("בקרת איכות:", vline)
    open(os.path.join(work, b + "-radio-final-text.txt"), "w", encoding="utf-8").write("\n".join(s["text"] for s in tr["segments"]) + "\n")
    meta = {"n": n, "file": out_name, "title": title.replace("*", ""), "type": typ, "duration": dur, "music": music, "format": "radio",
            "render_dir": rd if a.keep else "", "verify": vline, "hf_seconds": round(time.time() - t0)}
    rj = os.path.join(work, "reels-radio.json")
    allm = load_json(rj) if os.path.exists(rj) else {"reels": []}
    allm["reels"] = [x for x in allm["reels"] if x.get("n") != n] + [meta]
    allm["reels"].sort(key=lambda x: x["n"])
    json.dump(allm, open(rj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if not a.keep:
        shutil.rmtree(rd, ignore_errors=True)
    print("→", out_name)


if __name__ == "__main__":
    main()
