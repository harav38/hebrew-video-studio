# -*- coding: utf-8 -*-
"""
write_bio.py - כתיבת ביו לרשתות לכל רילס, מתוך התמלול של הרילס עצמו (אפיק הרילסים מתוך שיעור).

מה זה עושה: Claude Code (Opus) מקבל את הטקסט הסופי של הרילס (אחרי כל התיקונים), את הכותרת הצרובה ואת שם השיעור,
ואת הכללים מ-bio-lessons.txt, ומחזיר ביו של 250-500 תווים שנשען על מה שנאמר ברילס. בדיקות אחרי התשובה: אורך, בלי מקף ארוך
(מוחלף), בלי "מתוך השיעור", עד 2 אימוג'י. כשל = מחזיר ביו ריק וקוד 2 (הצינור לא שולח רילס בלי ביו).

שימוש: python write_bio.py <reel-final-text.txt> --title "<כותרת>" --lecture "<שם השיעור>" [--out bio.txt] [--model opus]
מתוך פייתון: from write_bio import write_bio; bio = write_bio(text, title, lecture)
"""
import os, sys, re, json, argparse, subprocess, shutil, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import claude_cli, CLAUDE_WORK_DIR, SPEAKER_NAME, SPEAKER_SHORT, SPEAKER_TITLE  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
LESSONS = os.path.join(os.path.dirname(SCRIPTS), "bio-lessons.txt")
CLAUDE_DIR = CLAUDE_WORK_DIR
CLAUDE_CLI = claude_cli()
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2721\U0001F1E6-\U0001F1FF]")

SYSTEM = (
    "אתה כותב התוכן של הרשתות החברתיות של " + SPEAKER_NAME + (" (" + SPEAKER_TITLE + ")" if SPEAKER_TITLE else "") + ". מקבלים את התמלול של רילס קצר (45-90 שניות) "
    "מתוך שיעור של " + SPEAKER_SHORT + ", את הכותרת שצרובה בסרטון, ואת שם השיעור (לידיעה בלבד). המשימה: לכתוב את הביו (הטקסט שעולה מתחת לרילס "
    "באינסטגרם, פייסבוק, טיקטוק ויוטיוב) לפי הכללים שלמטה, בדיוק. החזר רק את הביו עצמו, בלי הקדמה, בלי הסבר, בלי מירכאות סביבו."
)


def _clean(bio):
    bio = bio.strip()
    if len(bio) > 2 and bio[0] == '"' and bio[-1] == '"' and bio.count('"') == 2:   # רק כשכל הביו עטוף במירכאות (לא ציטוט בתחילת שורה)
        bio = bio[1:-1].strip()
    bio = re.sub(r"^```\w*\s*|\s*```$", "", bio).strip()
    bio = bio.replace("\u2014", "-").replace("\u2013", "-")
    bio = re.sub(r"\n{3,}", "\n\n", bio)
    return bio


def check(bio):
    probs = []
    if not (180 <= len(bio) <= 650):
        probs.append(f"אורך {len(bio)}")
    if "מתוך השיעור" in bio:
        probs.append("מתוך השיעור")
    if len(EMOJI_RE.findall(bio)) > 2:
        probs.append("יותר מ-2 אימוג'י")
    if "#" in bio:
        probs.append("האשטג")
    return probs


def write_bio(text, title, lecture, model="opus", timeout=180, tries=2):
    if not CLAUDE_CLI:
        raise RuntimeError("Claude Code לא נמצא")
    lessons = open(LESSONS, encoding="utf-8").read() if os.path.exists(LESSONS) else ""
    system = SYSTEM + "\n\nהכללים (bio-lessons.txt):\n" + lessons
    os.makedirs(CLAUDE_DIR, exist_ok=True)
    note = ""
    for attempt in range(tries):
        prompt = (f"הכותרת הצרובה: {title}\nשם השיעור (לא לכתוב בביו): {lecture}\n\nהתמלול של הרילס:\n{text.strip()}"
                  + (f"\n\nהניסיון הקודם נפסל: {note}. לתקן." if note else ""))
        r = subprocess.run([CLAUDE_CLI, "-p", "--model", model, "--output-format", "json", "--max-turns", "1", "--tools", "",
                            "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                           input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=CLAUDE_DIR, timeout=timeout)
        if r.returncode != 0:
            note = "claude -p נכשל"; continue
        out = json.loads(r.stdout)
        if out.get("is_error"):
            note = "שגיאה"; continue
        bio = _clean(str(out.get("result", "")))
        # כשהמודל מוסיף יותר מ-2 אימוג'י: במקום לפסול, משאירים את 2 הראשונים ומסירים את השאר
        if len(EMOJI_RE.findall(bio)) > 2:
            k = [0]
            def _keep(m):
                k[0] += 1
                return m.group(0) if k[0] <= 2 else ""
            bio = EMOJI_RE.sub(_keep, bio)
            bio = re.sub(r"[ \t]+\n", "\n", bio).strip()
        probs = check(bio)
        if not probs:
            return bio
        note = ", ".join(probs)
    raise RuntimeError("הביו לא עבר את הבדיקות: " + note)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("text_file"); ap.add_argument("--title", required=True); ap.add_argument("--lecture", default="")
    ap.add_argument("--out"); ap.add_argument("--model", default="opus")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    t0 = time.time()
    try:
        bio = write_bio(open(a.text_file, encoding="utf-8").read(), a.title.replace("*", ""), a.lecture, a.model)
    except Exception as e:  # noqa: BLE001
        print("נכשל: " + str(e)); sys.exit(2)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(bio + "\n")
    print(bio)
    print(f"\n[{len(bio)} תווים, {time.time()-t0:.0f} שניות]")


if __name__ == "__main__":
    main()
