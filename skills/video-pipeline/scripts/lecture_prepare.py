# -*- coding: utf-8 -*-
"""
lecture_prepare.py - קליטת שיעור ארוך עד שלב הבחירה (פורמט 3). השלב האוטומטי של האפיק "רילסים מתוך שיעור":

  מקור (קובץ ב-"שיעורים\\1-מקור", קובץ .txt עם קישור, או קישור יוטיוב)
  → תיקיית עבודה work\\שיעור-<שם>-<תאריך>\\
  → תמלול מקומי על ה-GPU (transcribe.py)
  → תיקון תמלול בקלוד במנות (claude_fix.py, עם קובץ הלקחים המשותף)
  → קטעים מועמדים (highlight_candidates.py)
  → תמלול.txt + מועמדים.md [+ העתק ל-"3-מוכן\\<שם>\\" עם --deliver]

מכאן והלאה זה שלב הבחירה (קלוד בסשן + אישור אנושי), ואז ההפקה דרך reel-maker. הסקריפט לא חותך ולא מרנדר.

שימוש: python lecture_prepare.py <קובץ וידאו | קובץ .txt עם קישור | קישור> [--name "פרשת-נח"] [--no-fix] [--deliver]
       [--min 40 --max 95] [--chunk 40 --parallel 3]
"""
import os, sys, re, shutil, argparse, datetime, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DRIVE_ROOT, WORK_ROOT, FOLDERS, GPU_PY, FFMPEG, probe, load_json, cfg  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
SRC_DIR = os.path.join(DRIVE_ROOT, FOLDERS["long_recordings"], "1-מקור")
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp", ".mp3", ".m4a", ".wav")
URL_RE = re.compile(r"https?://\S+")


def run(cmd, label):
    print(f"> {label}")
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip()
    if out:
        print("  " + out.replace("\n", "\n  ")[-1500:])
    if r.returncode != 0:
        print((r.stderr or "")[-1500:])
        raise SystemExit(f"נכשל: {label} (קוד {r.returncode})")
    print(f"  ({time.time()-t0:.0f} שניות)")
    return out


def resolve_source(src):
    """מחזיר ('url', קישור) או ('file', נתיב). קובץ .txt = הקישור הראשון שבו. שם חשוף = קובץ ב-1-מקור."""
    if URL_RE.match(src.strip()):
        return "url", src.strip()
    p = src if os.path.exists(src) else os.path.join(SRC_DIR, src)
    if not os.path.exists(p):
        raise SystemExit(f"המקור לא נמצא: {src} (גם לא ב-{SRC_DIR})")
    if p.lower().endswith(".txt"):
        m = URL_RE.search(open(p, encoding="utf-8", errors="replace").read())
        if not m:
            raise SystemExit(f"בקובץ הטקסט אין קישור: {p}")
        return "url", m.group(0)
    return "file", p


def main():
    ap = argparse.ArgumentParser(description="קליטת שיעור: תמלול, תיקון, מועמדים")
    ap.add_argument("source"); ap.add_argument("--name"); ap.add_argument("--no-fix", action="store_true")
    ap.add_argument("--deliver", action="store_true", help="להעתיק תמלול.txt ומועמדים.md ל-3-מוכן\\<שם>\\ (קישור בדרייב)")
    ap.add_argument("--min", type=float, default=40); ap.add_argument("--max", type=float, default=95)
    ap.add_argument("--chunk", type=int, default=40); ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--no-diarize", action="store_true", help="בלי הפרדת דוברים (חוסך זמן: על המעבד זה כחצי מאורך השיעור)")
    ap.add_argument("--work", help="תיקיית עבודה קבועה (ניסיון חוזר למחרת ממשיך באותה תיקייה ולא פותח חדשה לפי התאריך)")
    ap.add_argument("--title", default="", help="שם השיעור המלא, כהקשר לתיקון התמלול")
    a = ap.parse_args()

    kind, src = resolve_source(a.source)
    today = datetime.date.today().isoformat()
    if a.name:
        name = a.name
    elif kind == "file":
        name = os.path.splitext(os.path.basename(src))[0]
    else:
        name = re.sub(r"[^\w\-]+", "", src.rsplit("=", 1)[-1].rsplit("/", 1)[-1])[:20] or "קישור"
    name = re.sub(r'[\\/:*?"<>|]+', "-", name).strip(" .-")
    work = a.work or os.path.join(WORK_ROOT, f"שיעור-{name}-{today}")
    os.makedirs(work, exist_ok=True)
    print(f"תיקיית עבודה: {work}")

    lecture = next((os.path.join(work, f) for f in os.listdir(work) if f.startswith("lecture.") and f.lower().endswith(VIDEO_EXT)), None)
    if kind == "url" and not lecture:
        lecture = os.path.join(work, "lecture.mp4")
        run([sys.executable, "-m", "yt_dlp"] + (["--no-check-certificates"] if cfg("downloads.insecure_ssl", False) else []) + ["-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
             "--merge-output-format", "mp4", "-o", lecture, src], f"הורדה: {src}")
    elif kind == "file" and not lecture:
        ext = os.path.splitext(src)[1].lower()
        lecture = os.path.join(work, "lecture" + ext)
        size = os.path.getsize(src)
        time.sleep(2)
        if os.path.getsize(src) != size:
            raise SystemExit("הקובץ במקור עדיין משתנה (העלאה באמצע?). לנסות שוב בעוד כמה דקות.")
        print(f"> העתקה לתיקיית העבודה ({size // 1048576}MB)")
        shutil.copy2(src, lecture)
    info = probe(lecture)
    print(f"מקור: {info['width']}x{info['height']}, {info['duration']/60:.1f} דקות")
    try:  # אבחון ההקלטה לפני הכל (רעש, קליפינג, הד), כדי לדעת מראש אם צריך RNNoise/Demucs ולציין "הקלטה קלופה"
        import audiowave as aw
        audio, sr, db, th, _ = aw.analyze(lecture)
        noise, snr, verdict = aw.noise_profile(db, th); clip = aw.clipping_report(audio); echo = aw.echo_report(db, th)
        diag = f"הקלטה: {verdict} (דיבור {th['loud']} dBFS, רעש {noise}, יחס {snr} dB); קליפינג: {clip['verdict']}; הד: {echo['verdict']}"
        print(diag)
        with open(os.path.join(work, "אבחון-הקלטה.txt"), "w", encoding="utf-8") as f:
            f.write(diag + "\n")
        del audio
    except Exception as e:
        print(f"  (אבחון ההקלטה נכשל: {e})")

    tr_json = os.path.join(work, "lecture.transcript.json")
    if not os.path.exists(tr_json):
        run([PY, "-I", os.path.join(SCRIPTS, "transcribe.py"), lecture, "--out", os.path.join(work, "lecture.transcript"), "--guards"],
            f"תמלול (צפי: כ-{max(1, int(info['duration']/60/9))} דקות)")
    else:
        print("> תמלול קיים, מדלג")

    used = tr_json
    if not a.no_fix:
        fixed = os.path.join(work, "lecture.transcript.fixed.json")
        if not os.path.exists(fixed):
            run([PY, "-I", os.path.join(SCRIPTS, "claude_fix.py"), tr_json, "--out", fixed, "--kind", "lecture",
                 "--model", a.model, "--chunk", str(a.chunk), "--parallel", str(a.parallel)] + (["--title", a.title] if a.title else []),
                "תיקון תמלול בקלוד")
        if os.path.exists(fixed):
            used = fixed
        else:
            print("  (לא היו תיקונים או שהתיקון נכשל; ממשיכים עם התמלול הגולמי, ראו תיקוני-תמלול.txt)")

    if not a.no_diarize:
        spk = used.replace(".json", ".speakers.json")
        if not os.path.exists(spk):
            try:
                # סביבה נפרדת עם torch CUDA (paths.pyannote_python) כדי לרוץ על כרטיס המסך; בלעדיה: הפייתון של המערכת (CPU, כחצי מאורך השיעור)
                gpu_py = GPU_PY
                dpy = gpu_py if os.path.exists(gpu_py) else PY
                run([dpy, "-I", os.path.join(SCRIPTS, "diarize.py"), lecture, "--transcript", used, "--out", os.path.join(work, "lecture")],
                    "הפרדת דוברים (" + ("כרטיס המסך" if dpy == gpu_py else f"מעבד, צפי כ-{max(1, int(info['duration']/60*0.6))} דקות") + ")")
            except SystemExit as e:
                print(f"  הפרדת הדוברים נכשלה, ממשיכים בלי תיוג דוברים: {e}")
        if os.path.exists(spk):
            used = spk

    run([PY, "-I", os.path.join(SCRIPTS, "highlight_candidates.py"), used, "--min", str(a.min), "--max", str(a.max),
         "--out-json", os.path.join(work, "candidates.json"), "--out-md", os.path.join(work, "מועמדים.md")], "קטעים מועמדים")

    # תמלול.txt לקריאה (משפט לשורה עם [mm:ss]) + מצביע לתמלול שבשימוש
    t = load_json(used)
    with open(os.path.join(work, "תמלול.txt"), "w", encoding="utf-8") as f:
        f.write(f"# {name} · {info['duration']/60:.0f} דקות · תמלול {'מתוקן' if used != tr_json else 'גולמי'} · {today}\n")
        for s in t["segments"]:
            f.write(f"[{int(s['start'])//60:02d}:{int(s['start'])%60:02d}] {s['text']}\n")
    open(os.path.join(work, "transcript-in-use.txt"), "w", encoding="utf-8").write(used + "\n")

    if a.deliver:
        for fn in ("תמלול.txt", "מועמדים.md", "תיקוני-תמלול.txt"):
            p = os.path.join(work, fn)
            if os.path.exists(p):
                run([PY, "-I", os.path.join(SCRIPTS, "deliver.py"), p, "--format", "שיעורים", "--sub", name, "--no-wait"], f"מסירה: {fn}")
    print("\nהשלב האוטומטי הסתיים. הבא: קלוד קורא את תמלול.txt ואת מועמדים.md, בוחר 5-6 קטעים לפי lecture-highlights, "
          "ומציג טבלה לאישור. אחרי אישור: cut.py לכל קטע ואז reel-maker.")
    print(f"קבצים: {os.path.join(work, 'תמלול.txt')} | {os.path.join(work, 'מועמדים.md')} | {used}")


if __name__ == "__main__":
    main()
