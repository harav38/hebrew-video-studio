# -*- coding: utf-8 -*-
"""
produce_reels.py - הפקת רילסים מתוך שיעור לפי קובץ קטעים.

לכל קטע: cut (גל השמע + נשימה) → תיקונים ידניים אם יש → סבב תיקון של קלוד על הקטע הקצר → tighten → שמע (Demucs ואז
audio_clean --auto; --no-demucs = רק auto) → face_crop → align_words → captions (קריוקי + כותרת מונפשת) → render
(מוזיקה מתחת לקול, cover) → verify_output. מוזיקה: לפי סוג הקטע (סיפור/רגש = רגוע, אקטואלי/נצחי = מרומם, משל/הומור = שמח).

שימוש: python produce_reels.py <work-dir> [--segments קטעים.json] [--lecture-slug "<שם-קצר-להקלטה>"] [--date YYYY-MM-DD]
       [--no-demucs] [--only 2 5] [--fixes-dir <תיקייה עם reel<n>.fixes.txt>]
       [--radio --program "<שם התוכנית>" [--footer-right "..."] [--photo img --focus x,y]]  (תוכנית רדיו → radio_reel.py במקום face_crop/captions/render)
פלט בתיקיית העבודה: <slug>-<n>-<כותרת-קצרה>-<date>.mp4 + reel<n>-final-text.txt + reels.json (רשימת התוצרים והמטא-דאטה).
"""
import os, sys, io, re, json, argparse, subprocess, random
# (common.py כבר עוטף את stdout ב-UTF-8; עטיפה כפולה סגרה את הקובץ)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, save_json, MUSIC_DIR  # noqa: E402

S = os.path.dirname(os.path.abspath(__file__))
M = MUSIC_DIR
PY = sys.executable
MUSIC = {"רגוע": ["רגוע\\Heartwarming - Kevin MacLeod.mp3", "רגוע\\Meditation Impromptu 01 - Kevin MacLeod.mp3"],
         "מרומם": ["מרומם\\Inspired - Kevin MacLeod.mp3", "מרומם\\Wholesome - Kevin MacLeod.mp3"],
         "שמח": ["שמח\\Carefree - Kevin MacLeod.mp3"]}
TYPE_MOOD = {"סיפור": "רגוע", "רגש": "רגוע", "משל": "שמח", "הומור": "שמח", "אקטואלי": "מרומם", "נצחי": "מרומם", "שימושי": "מרומם", "מקור": "מרומם"}


def run(args, cwd, ok=(0,)):
    r = subprocess.run([PY, "-I", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in ok:
        raise RuntimeError(os.path.basename(args[0]) + ": " + (r.stdout[-600:] + r.stderr[-900:]).strip())
    return r.stdout


def source_flicker(path, seconds=40):
    """כמה "פריימים קופצים" יש במקור (פריים בודד ששונה משני שכניו בעוד הם כמעט זהים), בחיתוך אנכי מהמרכז.
    יש מקורות מיוטיוב שמהבהבים (פריים חד ופריים מטושטש לסירוגין, 40-100 קפיצות ב-40 שניות),
    והחיתוך ל-9:16 מגדיל את זה, עד שבקרת האיכות פוסלת בצדק את הרילס. אותה מדידה כמו "פריים זר" ב-verify_output.py."""
    try:
        import numpy as np
        fw, fh = 136, 242
        pv = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-t", str(seconds), "-i", path, "-an", "-vf",
                               f"crop=ih*9/16:ih,scale={fw}:{fh}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        win, n, dp = [], 0, 0.0
        while True:
            b = pv.stdout.read(fw * fh)
            if len(b) < fw * fh:
                break
            f = np.frombuffer(b, np.uint8).astype(np.float32); win = (win + [f])[-3:]
            if len(win) >= 2:
                dc = float(np.abs(win[-1] - win[-2]).mean())
                if len(win) == 3 and dp > 8 and dc > 8 and float(np.abs(win[2] - win[0]).mean()) < min(2.0, 0.15 * min(dp, dc)):
                    n += 1
                dp = dc
        pv.wait()
        return n
    except Exception:  # noqa: BLE001
        return 0


def short_slug(title, n=4):
    t = re.sub(r"[*?!,.:\"']", "", title)
    return "-".join(t.split()[:n])


def produce(work, seg, i, slug, date, demucs, fixes_dir, music_pick, radio=None, lecture_title=""):
    b = f"reel{i}"
    typ = seg.get("type", "")
    mood = TYPE_MOOD.get(typ.split("/")[0].strip(), "מרומם")
    music = music_pick(mood)
    log = []
    out = run([os.path.join(S, "cut.py"), "lecture.mp4", "lecture.transcript.fixed.json", b + ".mp4", "--start", str(seg["start"]), "--end", str(seg["end"])], work)
    log.append(out.strip().splitlines()[0])
    tr = b + ".transcript.json"
    fx = os.path.join(fixes_dir or work, b + ".fixes.txt")
    if os.path.exists(fx):
        run([os.path.join(S, "apply_fixes.py"), tr, fx, "--out", b + ".transcript.fixed.json"], work, ok=(0, 2))
        tr = b + ".transcript.fixed.json"; log.append("תיקונים ידניים הוחלו")
    # תמלול שני של הקטע הקצר (כ-10 שניות על כרטיס המסך) כהקשר לתיקון: שני תמלולים שלא מסכימים = מקום חשוד.
    # בבדיקה על רילס אמיתי זה תיקן "כבד" → "תכבד" שהסבב הרגיל פספס. כשל בתמלול השני לא עוצר את ההפקה.
    alt = []
    try:
        run([os.path.join(S, "transcribe.py"), b + ".mp4", "--out", b + ".alt"], work)
        if os.path.exists(os.path.join(work, b + ".alt.json")):
            alt = ["--alt", b + ".alt.json"]
    except Exception as e:  # noqa: BLE001
        log.append("תמלול שני נכשל, ממשיכים בלעדיו: " + str(e)[:80])
    out = run([os.path.join(S, "claude_fix.py"), tr, "--out", b + ".transcript.claude.json", "--kind", "lecture", "--chunk", "60", "--parallel", "1",
               "--report", b + ".claude-fixes.txt"] + (["--title", lecture_title] if lecture_title else []) + alt, work)
    m = re.search(r"תיקוני מילים: (\d+)", out)
    n_fix = int(m.group(1)) if m else 0
    if os.path.exists(os.path.join(work, b + ".transcript.claude.json")):
        tr = b + ".transcript.claude.json"
    log.append(f"תיקון קלוד: {n_fix} מילים")
    # מילים לא ברורות (ג'יבריש שקלוד לא יודע מה נאמר במקומו): לא עולות לכתוביות. השמע נשאר. נרשם ב-reels.json ומדווח לקבוצה,
    # והצוות יכול להשלים את המילה בתהליך התיקון בקבוצה.
    hidden = []
    up = os.path.join(work, b + ".transcript.claude.unsure.json")
    if os.path.exists(up):
        drops = []
        for u in load_json(up).get("unsure", []):
            for tok in str(u.get("unsure", "")).split():
                core = tok.strip(',.;:!?()[]"\'«»־-')
                if core:
                    drops.append(f"@drop {max(0, u['start'] - 0.05):.2f}-{u['end'] + 0.05:.2f} {core}")
            hidden.append(str(u.get("unsure", "")).strip())
        if drops:
            open(os.path.join(work, b + ".unsure-drop.txt"), "w", encoding="utf-8").write("\n".join(drops) + "\n")
            run([os.path.join(S, "apply_fixes.py"), tr, b + ".unsure-drop.txt", "--out", b + ".transcript.clean.json"], work, ok=(0, 2))
            if os.path.exists(os.path.join(work, b + ".transcript.clean.json")):
                tr = b + ".transcript.clean.json"
            log.append("הוסתרו מהכתוביות (לא ברור): " + " | ".join(hidden))
    out = run([os.path.join(S, "tighten.py"), b + ".mp4", tr, b + "-tight.mp4"], work)
    log.append(out.strip().splitlines()[0])
    src_a = b + "-tight.mp4"
    if demucs:
        run([os.path.join(S, "separate_vocals.py"), src_a, b + "-vocals.mp4"], work); src_a = b + "-vocals.mp4"; log.append("Demucs")
    out = run([os.path.join(S, "audio_clean.py"), src_a, b + "-audio.mp4", "--auto"], work)
    log.append(out.strip().splitlines()[0][:120])
    run([os.path.join(S, "align_words.py"), b + "-audio.mp4", b + "-tight.transcript.json"], work)
    aligned = b + "-tight.transcript.aligned.json"
    if radio is not None:
        # תוכנית רדיו (תמונה קבועה) → רילס "שידור" ב-HyperFrames (radio_reel.py) במקום חיתוך פנים וכתוביות ASS
        out_name = f"{slug}-{i}-{short_slug(seg['title'])}-רדיו-{date}.mp4"
        rargs = [os.path.join(S, "radio_reel.py"), work, "--reel", str(i), "--out", os.path.join(work, out_name)]
        for k in ("program", "footer_right", "photo", "focus"):
            if radio.get(k):
                rargs += ["--" + k.replace("_", "-"), radio[k]]
        out = run(rargs, work)
        log.append("רילס רדיו (HyperFrames): " + (out.strip().splitlines()[0][:100] if out.strip() else ""))
        txt = load_json(os.path.join(work, aligned))
        open(os.path.join(work, b + "-final-text.txt"), "w", encoding="utf-8").write("\n".join(s["text"] for s in txt["segments"]) + "\n")
        ver = run([os.path.join(S, "verify_output.py"), out_name], work, ok=(0, 1, 2))
        passed = "PASS" in ver.splitlines()[-1] if ver.strip() else False
        dur = txt.get("duration") or 0
        return {"n": i, "file": os.path.join(work, out_name), "title": seg["title"].replace("*", ""), "why": seg.get("why", ""), "type": typ,
                "start": seg["start"], "end": seg["end"], "duration": round(dur, 1), "music": music, "claude_fixes": n_fix, "verify": "PASS" if passed else "FAIL",
                "verify_text": ver.strip().splitlines()[-1] if ver.strip() else "", "log": log, "format": "radio", "hidden": hidden}
    crop = [l for l in run([os.path.join(S, "face_crop.py"), b + "-audio.mp4", "--expr-only"], work).splitlines() if l.startswith("crop=")][-1]
    # מקור מהבהב: מיזוג של כל פריים עם קודמו (tmix) מעלים את הקפיצות (נמדד: 39-104 קפיצות → 0), במחיר טשטוש תנועה קל
    flick = source_flicker(os.path.join(work, b + "-audio.mp4"))
    if flick >= 5:
        crop = "tmix=frames=2:weights='1 1'," + crop
        log.append(f"המקור מהבהב ({flick} קפיצות ב-40 שניות): התמונה הוחלקה")
    # כותרת מאחורי הדובר: רק כשהקטע מסומן "title_style": "behind" בקטעים.json (כבוי כברירת מחדל). מתאים לכותרת של
    # 2-3 מילים; כשאין מקום מעל הראש title_auto יוצא בקוד 3 והרילס מקבל את הכותרת הרגילה.
    behind = False
    if seg.get("title_style") == "behind":
        rb = subprocess.run([PY, "-I", os.path.join(S, "title_auto.py"), "behind", b + "-audio.mp4", "--title", seg["title"], "--vf", crop, "--out-base", b],
                            cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
        behind = rb.returncode == 0
        log.append((rb.stdout.strip().splitlines() or ["כותרת מאחורי הדובר: נכשל"])[0][:160] + ("" if behind else " → כותרת רגילה"))
    run([os.path.join(S, "captions.py"), aligned, "--style", "karaoke", "--w", "1080", "--h", "1920", "--font", "Heebo"]
        + ([] if behind else ["--title", seg["title"]]) + ["--out", b + ".ass"], work)
    out_name = f"{slug}-{i}-{short_slug(seg['title'])}-{date}.mp4"
    out = run([os.path.join(S, "render.py"), b + "-audio.mp4", out_name, "--ass", b + ".ass", "--music", os.path.join(M, music),
               "--below-voice", "22", "--normalize", "--vf", crop] + (["--behind", b] if behind else []), work)   # בלי --cover: רצועת PNG מצורפת הפכה את הסרטון ל"קובץ להורדה" בוואטסאפ; הכריכה לרשתות נוצרת בשרת
    log.append(out.strip().splitlines()[0][:100])
    txt = load_json(os.path.join(work, aligned))
    open(os.path.join(work, b + "-final-text.txt"), "w", encoding="utf-8").write("\n".join(s["text"] for s in txt["segments"]) + "\n")
    ver = run([os.path.join(S, "verify_output.py"), out_name], work, ok=(0, 1, 2))
    passed = "PASS" in ver.splitlines()[-1] if ver.strip() else False
    dur = txt.get("duration") or 0
    return {"n": i, "file": os.path.join(work, out_name), "title": seg["title"].replace("*", ""), "why": seg.get("why", ""), "type": typ,
            "start": seg["start"], "end": seg["end"], "duration": round(dur, 1), "music": music, "claude_fixes": n_fix, "verify": "PASS" if passed else "FAIL",
            "verify_text": ver.strip().splitlines()[-1] if ver.strip() else "", "log": log, "hidden": hidden,
            "behind": behind, "crop": crop, "title_marked": seg["title"]}   # לשימוש reel_fix.py: אותו חיתוך (כולל החלקת הבהוב) ואותה כותרת מסומנת


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("work"); ap.add_argument("--segments"); ap.add_argument("--lecture-slug", default="שיעור")
    ap.add_argument("--date", default=None); ap.add_argument("--no-demucs", action="store_true"); ap.add_argument("--only", type=int, nargs="*", default=[])
    ap.add_argument("--fixes-dir", default=None); ap.add_argument("--lecture-title", default="", help="שם השיעור, כהקשר לתיקון התמלול")
    ap.add_argument("--radio", action="store_true", help="תוכנית רדיו (תמונה קבועה): רילס שידור ב-HyperFrames במקום חיתוך פנים ")
    ap.add_argument("--program", default=""); ap.add_argument("--footer-right", default=""); ap.add_argument("--photo", default=None); ap.add_argument("--focus", default=None)
    a = ap.parse_args()
    radio = {"program": a.program, "footer_right": a.footer_right, "photo": a.photo, "focus": a.focus} if a.radio else None
    import datetime
    date = a.date or datetime.date.today().isoformat()
    segs = load_json(a.segments or os.path.join(a.work, "קטעים.json"))["segments"]
    used = {k: 0 for k in MUSIC}

    def music_pick(mood):
        lst = MUSIC[mood]; m = lst[used[mood] % len(lst)]; used[mood] += 1; return m

    results, prev = [], {}
    rp = os.path.join(a.work, "reels.json")
    if os.path.exists(rp):
        prev = {r["n"]: r for r in load_json(rp).get("reels", [])}
    for i, seg in enumerate(segs, 1):
        if a.only and i not in a.only:
            if i in prev:
                results.append(prev[i])
            continue
        print(f"\n===== רילס {i}: {seg['title']} =====")
        try:
            r = produce(a.work, seg, i, a.lecture_slug, date, not a.no_demucs, a.fixes_dir, music_pick, radio, a.lecture_title)
            for l in r["log"]:
                print("  " + l)
            print(f"  {r['verify']}: {os.path.basename(r['file'])}")
        except Exception as e:  # noqa: BLE001
            r = {"n": i, "title": seg["title"], "error": str(e)[:600], "verify": "ERROR"}
            print("  !!! " + r["error"])
        results.append(r)
        save_json({"work": a.work, "date": date, "slug": a.lecture_slug, "reels": results}, rp)
    ok = sum(1 for r in results if r.get("verify") == "PASS")
    print(f"\nהופקו {ok}/{len(results)} רילסים תקינים → {rp}")
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
