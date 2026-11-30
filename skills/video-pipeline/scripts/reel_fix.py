# -*- coding: utf-8 -*-
"""
reel_fix.py - גרסה מתוקנת של רילס מתוך שיעור: תיקון כתוביות (ו/או כותרת) ורינדור מחדש, בלי לחתוך ובלי לעבד שמע שוב.

למה: באפיק היומי הצוות כותב תיקון בקבוצה ומקבל גרסה מתוקנת, ואותו תהליך נדרש גם ברילסים.
הסקריפט הזה הוא צד המחשב: מקבל את התיקון (כקובץ "שגוי => נכון" או כהודעות חופשיות
של הצוות, ש-Claude מיישר לשורות הכתוביות), מחיל אותו על תמלול הכתוביות האחרון של הרילס (זמני המילים נשמרים), ומרנדר מחדש רק
את שכבת הכתוביות והכותרת מעל reel<n>-audio.mp4. רילס רדיו: radio_reel.py עם התמלול המתוקן.

שימוש:
  python reel_fix.py <work-dir> --reel N --messages "במקום שלם צריך שלום" ["כותרת: ..."] [--program "<שם התוכנית>" --footer-right "..."]
  python reel_fix.py <work-dir> --reel N --fixes-file fixes.txt [--title "כותרת *חדשה*"]
פלט: <שם הרילס>-v<k>.mp4 בתיקיית העבודה, reels.json מעודכן (file, versions, captions_json), ושורת RESULT עם JSON.
קוד יציאה: 0 הופקה גרסה תקינה · 2 אין מה לתקן (Claude לא זיהה תיקון / אף ביטוי לא נמצא) · 1 כשל.
"""
import os, sys, re, json, argparse, subprocess, shutil, datetime, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json, save_json, claude_cli, CLAUDE_WORK_DIR, MUSIC_DIR, SPEAKER_NAME  # noqa: E402

S = os.path.dirname(os.path.abspath(__file__))
M = MUSIC_DIR
PY = sys.executable
CLAUDE_DIR = CLAUDE_WORK_DIR
CLAUDE_CLI = claude_cli()

ALIGN_SYSTEM = (
    "חבר צוות כתב בקבוצת וואטסאפ תיקון לרילס קצר מתוך שיעור של " + SPEAKER_NAME + ". מקבלים את שורות הכתוביות של הרילס (ממוספרות), "
    "את הכותרת הצרובה, ואת הודעות התיקון. הודעה יכולה להיות: 'מיטה => מיתה' (שגוי => נכון), 'במקום כן צריך קן', 'בשנייה 12 כתוב X "
    "וצריך Y', שורה שלמה מתוקנת, 'חסרה המילה X אחרי Y', 'כותרת: <כותרת חדשה>' (או בקשה לשנות את הכותרת), או כמה תיקונים יחד. "
    "יש למצוא לכל תיקון בכתוביות את השורה ואת הקטע המדויק שצריך להחליף: old חייב להיות טקסט שמופיע מילה במילה בשורה (הקטע הקצר "
    "ביותר שמזהה את המקום, עם מילת הקשר אם המילה מופיעה יותר מפעם אחת); new הוא הנוסח המתוקן של אותו קטע (להוספת מילה חסרה: old = "
    "המילה שלפניה, new = אותה מילה ואחריה המילה החסרה; למחיקת מילה: old = המילה שלפניה והמילה למחיקה, new = המילה שלפניה בלבד; "
    "למחיקת שורה שלמה: {\"line\": <מספר>, \"delete\": true}). כותרת חדשה חוזרת בשדה title, עם מילת מפתח אחת בין כוכביות. "
    "אם ההודעה אינה תיקון (שאלה, שיחה, דעה על הרילס, תודה, אמוג'י בלבד) או שאי אפשר לזהות מה לתקן: no_fix=true. "
    "לא ממציאים תיקונים שלא נכתבו. החזר JSON בלבד, בלי הסברים ובלי גדרות קוד: "
    '{"fixes": [{"line": <מספר>, "old": "<טקסט בשורה>", "new": "<הנוסח המתוקן>"}], "title": "", "no_fix": false}'
)


def run(args, cwd, ok=(0,)):
    r = subprocess.run([PY, "-I", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode not in ok:
        raise RuntimeError(os.path.basename(args[0]) + ": " + (r.stdout[-600:] + r.stderr[-900:]).strip())
    return r.stdout, r.returncode


def align(lines, title, messages, work, n, seg_objs=None):
    """Claude מיישר את הודעות הצוות לשורות הכתוביות. מחזיר (רשימת 'old => new', כותרת חדשה או '')."""
    if not CLAUDE_CLI:
        raise RuntimeError("Claude Code לא נמצא")
    os.makedirs(CLAUDE_DIR, exist_ok=True)
    prompt = ("הכותרת הצרובה: " + title + "\n\nשורות הכתוביות:\n" + "\n".join(f"{i+1}. {l}" for i, l in enumerate(lines))
              + "\n\nהודעות התיקון מהקבוצה:\n" + "\n".join("- " + m for m in messages))
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", "opus", "--output-format", "json", "--max-turns", "1", "--tools", "",
                        "--no-session-persistence", "--setting-sources", "project", "--system-prompt", ALIGN_SYSTEM],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CLAUDE_DIR, timeout=240)
    if r.returncode != 0:
        raise RuntimeError("claude -p נכשל: " + (r.stderr or r.stdout)[-300:])
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    ans = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(out.get("result", "")).strip(), flags=re.S).strip()
    m = re.search(r"\{.*\}", ans, flags=re.S)
    parsed = json.loads(m.group(0) if m else ans)
    open(os.path.join(work, f"reel{n}.group-fix-claude.json"), "w", encoding="utf-8").write(
        json.dumps({"prompt": prompt, "answer": parsed, "at": datetime.datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=1))
    new_title = str(parsed.get("title") or "").strip()
    pairs, skipped = [], []
    for f in parsed.get("fixes") or []:
        if f.get("delete") and seg_objs:
            try:
                sg = seg_objs[int(f.get("line", 0)) - 1]
                pairs.append(f"@skip {max(0, sg['start'] - 0.02):.2f}-{sg['end'] + 0.02:.2f}")
            except Exception:  # noqa: BLE001
                skipped.append(f"מחיקת שורה {f.get('line')}")
            continue
        old, new = str(f.get("old", "")).strip(), str(f.get("new", "")).strip()
        if not old or not new or old == new:
            continue
        if any(old in l for l in lines):
            pairs.append(f"{old} => {new}")
        else:
            skipped.append(f"{old} => {new}")
    return pairs, new_title, skipped


def main():
    ap = argparse.ArgumentParser(description="גרסה מתוקנת של רילס (כתוביות/כותרת)")
    ap.add_argument("work"); ap.add_argument("--reel", type=int, required=True)
    ap.add_argument("--messages", nargs="*", default=[]); ap.add_argument("--fixes-file"); ap.add_argument("--title", default="")
    ap.add_argument("--program", default=""); ap.add_argument("--footer-right", default="")
    ap.add_argument("--align-only", action="store_true", help="רק ליישר את ההודעות ולהדפיס את התיקונים, בלי רינדור")
    a = ap.parse_args()
    w, n, b = a.work, a.reel, f"reel{a.reel}"
    rj = os.path.join(w, "reels.json")
    data = load_json(rj)
    r = next((x for x in data["reels"] if x.get("n") == n), None)
    if not r or not r.get("file"):
        raise SystemExit(f"רילס {n} לא נמצא ב-reels.json")
    segs = load_json(os.path.join(w, "קטעים.json"))["segments"]
    seg = segs[n - 1] if n - 1 < len(segs) else {}
    title = r.get("title_marked") or seg.get("title") or r.get("title", "")
    base = r.get("captions_json") or os.path.join(w, b + "-tight.transcript.aligned.json")
    orig_aligned = os.path.join(w, b + "-tight.transcript.aligned.json")
    if not os.path.exists(base):
        raise SystemExit("אין תמלול כתוביות לרילס הזה בתיקיית העבודה: " + base)
    seg_objs = load_json(base)["segments"]
    lines = [s["text"].strip() for s in seg_objs]
    fixes, skipped, new_title = [], [], a.title.strip()
    if a.fixes_file:
        fixes = [l.strip() for l in open(a.fixes_file, encoding="utf-8") if l.strip()]
    if a.messages:
        f2, t2, skipped = align(lines, title.replace("*", ""), a.messages, w, n, seg_objs)
        fixes += f2
        new_title = new_title or t2
    if new_title and new_title.replace("*", "").strip() == title.replace("*", "").strip():
        new_title = ""
    if a.align_only:
        print("RESULT " + json.dumps({"fixes": fixes, "title": new_title, "skipped": skipped}, ensure_ascii=False)); return
    if not fixes and not new_title:
        print("RESULT " + json.dumps({"ok": False, "no_fix": True, "skipped": skipped}, ensure_ascii=False)); sys.exit(2)
    k = len(r.get("versions", [])) + 2
    fixed = os.path.join(w, f"{b}.v{k}.aligned.json")
    applied_fixes = []
    if fixes:
        fpath = os.path.join(w, f"{b}.v{k}.fixes.txt")
        open(fpath, "w", encoding="utf-8").write("\n".join(fixes) + "\n")
        out, code = run([os.path.join(S, "apply_fixes.py"), base, fpath, "--out", fixed], w, ok=(0, 2))
        missed = [l.replace("לא נמצא בתמלול: ", "") for l in out.splitlines() if l.startswith("לא נמצא בתמלול")]
        applied_fixes = [f for f in fixes if f not in missed]
        skipped += missed
        if code == 2 and not new_title:
            print("RESULT " + json.dumps({"ok": False, "no_fix": True, "skipped": skipped}, ensure_ascii=False)); sys.exit(2)
    else:
        shutil.copyfile(base, fixed)
    use_title = new_title or title
    stem = re.sub(r"-v\d+$", "", os.path.splitext(os.path.basename(r["file"]))[0])
    out_name = f"{stem}-v{k}.mp4"
    t0 = time.time()
    if r.get("format") == "radio":
        # radio_reel קורא את התמלול מהשם הקבוע: שומרים את המקור פעם אחת ומחליפים בזמן הרינדור
        keep = orig_aligned + ".orig"
        if not os.path.exists(keep):
            shutil.copyfile(orig_aligned, keep)
        prev = orig_aligned + ".prev"
        shutil.copyfile(orig_aligned, prev)
        try:
            shutil.copyfile(fixed, orig_aligned)
            rargs = [os.path.join(S, "radio_reel.py"), w, "--reel", str(n), "--out", os.path.join(w, out_name), "--title", use_title]
            if a.program:
                rargs += ["--program", a.program]
            if a.footer_right:
                rargs += ["--footer-right", a.footer_right]
            run(rargs, w)
        except Exception:
            shutil.copyfile(prev, orig_aligned); raise
    else:
        crop = r.get("crop") or [l for l in run([os.path.join(S, "face_crop.py"), b + "-audio.mp4", "--expr-only"], w)[0].splitlines() if l.startswith("crop=")][-1]
        # רילס שנמסר עם כותרת מאחורי הדובר נשאר כזה גם אחרי תיקון; כותרת חדשה = חישוב מחדש, ואם אין לה מקום חוזרים לכותרת הרגילה
        behind = bool(r.get("behind")) and os.path.exists(os.path.join(w, b + ".behind.json"))
        if behind and new_title:
            _, code = run([os.path.join(S, "title_auto.py"), "behind", b + "-audio.mp4", "--title", use_title, "--vf", crop, "--out-base", b], w, ok=(0, 3))
            behind = code == 0
            r["behind"] = behind
        run([os.path.join(S, "captions.py"), fixed, "--style", "karaoke", "--w", "1080", "--h", "1920", "--font", "Heebo"]
            + ([] if behind else ["--title", use_title]) + ["--out", f"{b}.v{k}.ass"], w)
        run([os.path.join(S, "render.py"), b + "-audio.mp4", out_name, "--ass", f"{b}.v{k}.ass", "--music", os.path.join(M, r.get("music", "")),
             "--below-voice", "22", "--normalize", "--vf", crop] + (["--behind", b] if behind else []), w)
    ver, _ = run([os.path.join(S, "verify_output.py"), out_name], w, ok=(0, 1, 2))
    passed = "PASS" in ver.splitlines()[-1] if ver.strip() else False
    txt = load_json(fixed)
    open(os.path.join(w, b + "-final-text.txt"), "w", encoding="utf-8").write("\n".join(s["text"] for s in txt["segments"]) + "\n")
    if passed:
        r.setdefault("versions", []).append({"v": k, "file": os.path.join(w, out_name), "from": r["file"], "fixes": applied_fixes, "title": new_title,
                                             "at": datetime.datetime.now().isoformat(timespec="seconds")})
        r["file"] = os.path.join(w, out_name); r["captions_json"] = fixed; r["verify"] = "PASS"
        if new_title:
            r["title"] = new_title.replace("*", ""); r["title_marked"] = new_title
        save_json(data, rj)
    res = {"ok": passed, "version": k, "file": os.path.join(w, out_name), "fixes": applied_fixes, "skipped": skipped, "title": new_title.replace("*", ""),
           "seconds": round(time.time() - t0), "verify": ver.strip().splitlines()[-1] if ver.strip() else ""}
    print("RESULT " + json.dumps(res, ensure_ascii=False))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
