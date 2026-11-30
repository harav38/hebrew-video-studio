# -*- coding: utf-8 -*-
"""
transcribe_request.py - מנוע "שליחה לתמלול" במחשב.

מקור אחד (קישור יוטיוב, קישור לקובץ ציבורי בדרייב, קובץ וידאו או קובץ שמע) → שני קובצי וורד:
  1. "תמלול - <שם>.docx": התמלול המלא, מתוקן, מפוסק ומחולק לפסקאות עם כותרות ביניים. המילים של הדובר נשמרות.
  2. "סיכום - <שם>.docx": גרסה ערוכה ומסוכמת.

השלבים: הורדה → תמלול מקומי על כרטיס המסך (transcribe.py, ivrit-ai) → תיקון תמלול בקלוד (claude_fix.py, קובץ הלקחים המשותף)
→ חלוקה לפסקאות בקלוד, עם שומר: אם קלוד שינה מילים, חוזרים לחלוקה מכנית → סיכום בקלוד → DOCX עברי (transcript_docx.py).

הסקריפט לא שולח כלום לאף אחד. השליחה לקבוצה היא שכבה נפרדת.

שימוש: python -I transcribe_request.py <קישור | קובץ> [--name "שם"] [--work <תיקייה>] [--no-summary] [--no-fix]
בסוף מודפסת שורה: RESULT {"ok": true, "transcript_docx": ..., "summary_docx": ..., "title": ..., "duration": ..., ...}
"""
import os, sys, re, json, shutil, argparse, datetime, subprocess, time, difflib, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WORK_ROOT, GPU_PY, SITE_NAME, SPEAKER_SHORT, probe, load_json, cfg  # noqa: E402
from claude_fix import CLAUDE_CLI, CLAUDE_FIX_DIR  # noqa: E402

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0"
MEDIA_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".3gp", ".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac", ".wma", ".amr", ".mpeg", ".mpg")
MAX_SECONDS = 4 * 3600
PARA_WORDS = 1400            # מילים במנה אחת לחלוקה לפסקאות
PARA_MIN_SIM = 0.97          # מתחת לזה קלוד שינה מילים: המנה חוזרת לחלוקה מכנית
PARA_MIN_KEEP = 0.30         # קלוד רשאי למחוק רק ג'יבריש של שפה זרה; מנה שנשאר ממנה פחות מזה חשודה כקיצור וחוזרת לחלוקה מכנית
FOREIGN_NOTE_FROM = 0.05     # מעל 5% מילים שהושמטו: הערה גלויה בראש המסמך
_WORD_RE = re.compile(r"[^\w ]+")   # כל אות בכל שפה (גם קירילית וכו', להקלטה שאינה בעברית)
PARA_HINT = ""                      # רמז נוסף לחלוקת הפסקאות (למשל: ההקלטה ברוסית, להשאיר בשפת המקור)

PARA_SYSTEM = (
    "אתה מקבל קטע מתמלול של דיבור בעברית (שיעור תורה, שיחה, הרצאה או ראיון). המשימה: להפוך אותו לטקסט קריא, בלי לשנות את דברי הדובר. "
    "מה מותר: להוסיף פיסוק (נקודות, פסיקים, סימני שאלה, מירכאות לציטוט), לחלק לפסקאות קצרות (שורה ריקה בין פסקה לפסקה, 2-6 משפטים בפסקה), "
    "ולהוסיף כותרת ביניים קצרה (שורה שמתחילה ב-\"## \") כשהנושא מתחלף, בערך אחת לכמה פסקאות. "
    "מה אסור: להחליף מילים, לשנות סדר מילים, לקצר, לסכם, למחוק חזרות או להוסיף מילים שלא נאמרו. כל מילה שבקלט מופיעה בפלט, באותו סדר. "
    "חריג יחיד: אם בהקלטה יש גם דובר בשפה אחרת (למשל מתרגם לרוסית או לאנגלית), מנוע התמלול כותב את דבריו כרצף חסר פשר באותיות עבריות "
    "(\"נפלה סובה, או רוצ'י למילה, דבקה\"). רצפים כאלה, ורק כאלה, מוחקים לגמרי. משפט בעברית מובנת לא מוחקים לעולם, גם אם הוא חוזר על עצמו או קטוע. "
    "סימון דובר: אם בקלט יש סימונים כמו \"**דובר 1:**\" בתחילת קטע, הם נשארים בדיוק כמו שהם ובאותו מקום, כל אחד בתחילת פסקה. "
    "לא מוסיפים סימון דובר שלא היה, לא משנים מספר דובר, ופסקת המשך של אותו דובר לא מקבלת סימון חוזר. "
    "אם כל דברי דובר בקטע מסוים נמחקו כשפה זרה, נמחק גם הסימון שלו. "
    "פסוק או מאמר חז\"ל שמצוטט נשאר בתוך הפסקה, במירכאות. מקף: רק מקף רגיל (-). "
    "החזר את הטקסט בלבד, בלי הקדמה, בלי הסברים ובלי גדרות קוד."
)
SUMMARY_SYSTEM = (
    "אתה עורך תוכן של " + SITE_NAME + ". אתה מקבל תמלול מלא של דיבור בעברית (שיעור תורה, שיחה, הרצאה או ראיון) וכותב ממנו מסמך ערוך ומסוכם בעברית. "
    "המבנה קבוע, ב-Markdown פשוט, בסדר הזה ובכותרות האלה בדיוק: "
    "(1) \"## תקציר\": 1-3 פסקאות שמוסרות את עיקר הדברים; "
    "(2) \"## נקודות מרכזיות\": 5-12 נקודות (שורות שמתחילות ב-\"- \"); "
    "(3) נושא אחרי נושא לפי סדר הדברים: 3-8 פרקים, לכל פרק כותרת \"## \" קצרה משלו ותחתיה 1-3 פסקאות ערוכות בלשון כתובה, ברורה וזורמת, "
    "שמוסרות את מהלך הדברים, הנימוקים, המקורות והסיפורים החשובים; "
    "(4) \"## ציטוטים בולטים\": עד 5 ציטוטים במילים המקוריות של הדובר, כל אחד בשורה שמתחילה ב-\"> \", הציטוט במירכאות, ובסוף השורה חותמת "
    "הזמן הקרובה מהתמלול בסוגריים מרובעים, למשל: > \"הנשמה רואה דרך העיניים\" [4:15]; "
    "(5) \"## מסקנות\": 2-5 נקודות; "
    "(6) רק אם נאמרו הלכות או הנחיות מעשיות: \"## למעשה\" עם נקודות קצרות. "
    "להקלטה קצרה מאוד (עד 3 דקות): רק תקציר, נקודות מרכזיות (3-5), ציטוטים בולטים (עד 2) ומסקנות. "
    "כללים: נאמנות מלאה לנאמר. לא להוסיף דעות, מקורות, פסוקים או עובדות שלא נאמרו. מקור שהוזכר (פסוק, גמרא, פוסק) מצוין כפי שנאמר. "
    "שם שלא ברור מהתמלול לא מנחשים. חותמות הזמן וסימוני הדוברים שבתמלול הם לעזר בלבד: חותמת זמן מופיעה בסיכום רק בסוף ציטוט, "
    "ואם יש כמה דוברים אפשר לציין מי אמר (\"דובר 2 שאל\"). רצפים חסרי פשר (דיבור בשפה אחרת שתומלל באותיות עבריות) מתעלמים מהם. "
    "לכתוב בגוף שלישי (\"" + SPEAKER_SHORT + " מסביר\", \"הדובר מציין\") רק כשצריך, ובדרך כלל פשוט למסור את התוכן. מקף: רק מקף רגיל (-). "
    "בלי כותרת ראשית (היא נוספת בנפרד), בלי הקדמה ובלי גדרות קוד. בשורה הראשונה בלבד כתוב: \"כותרת: <כותרת קצרה וקולעת לתוכן, עד 8 מילים>\"."
)


def say(msg):
    print(msg, flush=True)


def safe_name(s, n=70):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(s or "")).strip(" .-_")
    s = re.sub(r"\s+", " ", s)
    return (s[:n].rstrip(" .-_")) or "הקלטה"


def classify(src):
    s = src.strip()
    if re.match(r"https?://", s):
        if re.search(r"(youtube\.com|youtu\.be)", s):
            return "youtube"
        if re.search(r"(drive|docs)\.google\.com", s):
            return "drive"
        return "url"
    return "file"


def drive_id(url):
    m = re.search(r"/(?:file/)?d/([A-Za-z0-9_-]{20,})", url) or re.search(r"[?&]id=([A-Za-z0-9_-]{20,})", url)
    return m.group(1) if m else ""


def download_drive(url, work):
    if "/folders/" in url:
        raise SystemExit("זה קישור לתיקייה בדרייב. צריך קישור לקובץ אחד (או לשלוח כל קובץ בנפרד).")
    fid = drive_id(url)
    if not fid:
        raise SystemExit("לא הצלחתי לזהות את הקובץ בקישור של הדרייב.")
    dl = "https://drive.usercontent.google.com/download?id=" + fid + "&export=download&confirm=t"
    req = urllib.request.Request(dl, headers={"User-Agent": UA})
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except Exception as e:  # noqa: BLE001
        raise SystemExit("ההורדה מהדרייב נכשלה. לבדוק שהקובץ משותף ל\"כל מי שיש לו את הקישור\". (" + str(e)[:80] + ")")
    ctype = resp.headers.get("Content-Type", "")
    if "text/html" in ctype:
        raise SystemExit("הקובץ בדרייב לא פתוח להורדה. צריך לשתף אותו ל\"כל מי שיש לו את הקישור\" ולשלוח שוב.")
    cd = resp.headers.get("Content-Disposition", "")
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd)
    fname = urllib.parse.unquote(m.group(1)) if m else ""
    if not fname:
        m = re.search(r'filename="?([^";]+)"?', cd)
        fname = m.group(1).encode("latin-1", "replace").decode("utf-8", "replace") if m else "drive-file"
    ext = os.path.splitext(fname)[1].lower() or ".mp4"
    dst = os.path.join(work, "source" + ext)
    with open(dst, "wb") as f:
        shutil.copyfileobj(resp, f, 1024 * 1024)
    return dst, os.path.splitext(fname)[0]


def download_ytdlp(url, work):
    title_file = os.path.join(work, "title.txt")
    # --file-access-retries, כי שינוי השם של הקובץ שהורד נכשל פעם ב-WinError 5 (קובץ נעול לרגע); בניסיון השני עבר
    r = subprocess.run([PY, "-m", "yt_dlp"] + (["--no-check-certificates"] if cfg("downloads.insecure_ssl", False) else []) + ["--no-playlist", "--file-access-retries", "10", "-f", "ba[ext=m4a]/ba/b",
                        "-o", os.path.join(work, "source.%(ext)s"), "--print-to-file", "%(title)s", title_file, url],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    src = next((os.path.join(work, f) for f in os.listdir(work) if f.startswith("source.") and f.lower().endswith(MEDIA_EXT)), None)
    if r.returncode != 0 or not src:
        raise SystemExit("ההורדה מהקישור נכשלה: " + ((r.stderr or r.stdout or "").strip().splitlines() or [""])[-1][:200])
    title = open(title_file, encoding="utf-8", errors="replace").read().strip().splitlines()[0] if os.path.exists(title_file) else ""
    return src, title


def run_step(args, label, timeout=7200):
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    say(f"> {label}: {'בסדר' if r.returncode == 0 else 'נכשל'} ({time.time() - t0:.0f} שניות)")
    if r.returncode != 0:
        say(((r.stdout or "")[-600:] + (r.stderr or "")[-600:]).strip())
    return r.returncode == 0


def claude_text(system, prompt, model, timeout):
    """קריאה אחת ל-claude -p שמחזירה טקסט חופשי. אותה הפעלה כמו ב-claude_fix.ask_claude (ספרייה ריקה, בלי כלים, בלי הוקים)."""
    if not CLAUDE_CLI:
        raise RuntimeError("Claude Code (claude) לא נמצא במחשב")
    r = subprocess.run([CLAUDE_CLI, "-p", "--model", model, "--output-format", "json", "--max-turns", "1",
                        "--tools", "", "--no-session-persistence", "--setting-sources", "project", "--system-prompt", system],
                       input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=CLAUDE_FIX_DIR, timeout=timeout, shell=CLAUDE_CLI.lower().endswith(".cmd"))
    if r.returncode != 0:
        raise RuntimeError(f"claude -p נכשל (קוד {r.returncode}): {(r.stderr or r.stdout)[-300:]}")
    out = json.loads(r.stdout)
    if out.get("is_error"):
        raise RuntimeError("claude -p החזיר שגיאה: " + str(out.get("result"))[:200])
    ans = str(out.get("result", "")).strip()
    return re.sub(r"^```(?:\w+)?\s*|\s*```$", "", ans, flags=re.S).strip()


def claude_available():
    """בדיקה קצרה (עד 60 שניות) שקלוד עונה. לא עונה = ממשיכים בלי תיקון ובלי סיכום, והתמלול לא מתעכב."""
    try:
        return bool(claude_text("ענה במילה אחת בלבד: כן", "בדיקה", "haiku", 60))
    except Exception as e:  # noqa: BLE001
        say("קלוד לא זמין: " + str(e)[:150])
        return False


SPK_MIN_SECONDS, SPK_MIN_SHARE = 8.0, 0.03   # דובר שדיבר פחות מזה נחשב רעש/קריאת ביניים ומצורף לדובר שלפניו


def diarize(src, work):
    """הפרדת דוברים (pyannote על כרטיס המסך; מזהה קולות, לא תלוי בשפה). מחזיר רשימת קטעים או [] אם נכשל."""
    out = os.path.join(work, "source.speakers.json")
    if not os.path.exists(out):
        py = GPU_PY if os.path.exists(GPU_PY) else PY
        try:
            r = subprocess.run([py, "-I", os.path.join(SCRIPTS, "diarize.py"), src, "--out", os.path.join(work, "source")],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
            if r.returncode != 0 or not os.path.exists(out):
                say("הפרדת הדוברים נכשלה, ממשיכים בלי: " + ((r.stderr or r.stdout or "").strip().splitlines() or [""])[-1][:150])
                return []
        except Exception as e:  # noqa: BLE001
            say("הפרדת הדוברים נכשלה, ממשיכים בלי: " + str(e)[:150])
            return []
    return load_json(out).get("turns", [])


LANG_NAMES = {"ru": "רוסית", "en": "אנגלית", "fr": "צרפתית", "es": "ספרדית", "ar": "ערבית", "yi": "יידיש", "de": "גרמנית", "am": "אמהרית",
              "pt": "פורטוגזית", "it": "איטלקית", "uk": "אוקראינית", "hu": "הונגרית", "fa": "פרסית", "he": "עברית"}


def lang_name(code):
    return LANG_NAMES.get(code, f"שפה אחרת ({code})")


def detect_langs(src, work, have_speakers):
    """זיהוי שפה לכל דובר / קטע (lang_segments.py). מחזיר את תוכן source.langs.json או {} אם נכשל."""
    out = os.path.join(work, "source.langs.json")
    if not os.path.exists(out):
        args = [PY, "-I", os.path.join(SCRIPTS, "lang_segments.py"), src, "--out", os.path.join(work, "source")]
        if have_speakers:
            args += ["--speakers", os.path.join(work, "source.speakers.json")]
        if not run_step(args, "זיהוי שפות", timeout=1800) or not os.path.exists(out):
            return {}
    return load_json(out)


def filter_hebrew(tr_json, langs, out_json):
    """מוציא מהתמלול העברי את המילים שנאמרו בקטעים של שפה אחרת (לפי זמן) ובונה מחדש את המשפטים. מחזיר (נשארו, הוסרו)."""
    from asr_common import rebuild_segments
    from common import save_json
    wins = sorted(langs.get("windows", []), key=lambda x: x["start"])

    def lang_at(mid):
        best, bd = "he", 1e9
        for x in wins:
            if x["start"] <= mid <= x["end"]:
                return x["lang"]
            d = min(abs(mid - x["start"]), abs(mid - x["end"]))
            if d < bd:
                best, bd = x["lang"], d
        return best if bd < 1.0 else "he"

    tr = load_json(tr_json)
    words = tr.get("words", [])
    keep = [w for w in words if lang_at((w["start"] + w["end"]) / 2) == "he"]
    tr["segments"] = rebuild_segments(tr["segments"], keep) if len(keep) != len(words) else tr["segments"]
    tr["words"] = keep
    save_json(tr, out_json)
    return len(keep), len(words) - len(keep)


def label_speakers(segs, turns):
    """מוסיף לכל סגמנט s['spk'] = מספר דובר (1, 2...) לפי סדר ההופעה. מחזיר את מספר הדוברים המשמעותיים (0/1 = בלי סימון)."""
    tot = {}
    for t in turns:
        tot[t["speaker"]] = tot.get(t["speaker"], 0) + t["end"] - t["start"]
    all_sec = sum(tot.values()) or 1
    real = {k for k, v in tot.items() if v >= SPK_MIN_SECONDS and v / all_sec >= SPK_MIN_SHARE}
    if len(real) < 2:
        return len(real)
    order, prev = {}, None
    for s in segs:
        ov = {}
        for t in turns:
            if t["speaker"] in real:
                o = min(s["end"], t["end"]) - max(s["start"], t["start"])
                if o > 0:
                    ov[t["speaker"]] = ov.get(t["speaker"], 0) + o
        who = max(ov, key=ov.get) if ov else prev
        if who is None:
            who = next(t["speaker"] for t in turns if t["speaker"] in real)
        s["spk"] = order.setdefault(who, len(order) + 1)
        prev = who
    return len(order)


def turns_text(segs, para=None):
    """טקסט של רצף סגמנטים, עם סימון **דובר N:** בכל חילוף דובר. para = פונקציה שמחלקת קטע של דובר אחד לפסקאות."""
    blocks, cur, spk = [], [], object()
    for s in list(segs) + [None]:
        k = s.get("spk") if s else object()
        if cur and k != spk:
            body = para(cur) if para else " ".join(str(x.get("text", "")).strip() for x in cur)
            blocks.append((f"**דובר {spk}:** " if spk else "") + body.strip())
            cur = []
        if s and str(s.get("text", "")).strip():
            cur.append(s); spk = k
    return "\n\n".join(b for b in blocks if b)


def words_only(text):
    lines = [l for l in text.splitlines() if not l.lstrip().startswith("#")]
    return _WORD_RE.sub(" ", " ".join(lines)).split()


def mechanical_paragraphs(segs):
    """חלוקה בלי קלוד: פסקה חדשה בהפסקה של 1.5 שניות ומעלה, או אחרי כ-90 מילים בסוף משפט."""
    paras, cur, n = [], [], 0
    for i, s in enumerate(segs):
        t = str(s.get("text", "")).strip()
        if not t:
            continue
        gap = (s.get("start", 0) - segs[i - 1].get("end", 0)) if i else 0
        if cur and (gap >= 1.5 and n >= 25 or n >= 90 and cur[-1].rstrip().endswith((".", "?", "!"))):
            paras.append(" ".join(cur)); cur, n = [], 0
        cur.append(t); n += len(t.split())
    if cur:
        paras.append(" ".join(cur))
    return "\n\n".join(paras)


def chunk_segments(segs, max_words):
    chunks, cur, n = [], [], 0
    for s in segs:
        w = len(str(s.get("text", "")).split())
        if cur and n + w > max_words:
            chunks.append(cur); cur, n = [], 0
        cur.append(s); n += w
    if cur:
        chunks.append(cur)
    return chunks


def paragraph_text(segs, model, parallel=3, use_claude=True):
    """מחזיר (טקסט בפסקאות, כמה מנות עברו דרך קלוד, כמה חזרו לחלוקה מכנית, החלק שהושמט כשפה זרה)."""
    chunks = chunk_segments(segs, PARA_WORDS)
    total_words = sum(len(str(s.get("text", "")).split()) for s in segs)

    def one(ch):
        raw = turns_text(ch)
        hint = PARA_HINT + ("" if total_words >= 350 else "הקטע קצר: בלי כותרות ביניים, רק פיסוק ופסקאות.\n\n")
        for attempt in ((1, 2) if use_claude else ()):
            try:
                out = claude_text(PARA_SYSTEM, hint + "הקטע:\n" + raw, model, 420)
                wi, wo = words_only(raw), words_only(out)
                same = sum(b.size for b in difflib.SequenceMatcher(a=wi, b=wo, autojunk=False).get_matching_blocks())
                precision = same / max(1, len(wo))   # כמה מהפלט בא מהקלט, באותו סדר (שינוי או הוספת מילים מוריד)
                recall = same / max(1, len(wi))      # כמה מהקלט נשאר (מחיקת קטעי שפה זרה מורידה)
                # גם אסור שהפלט יהיה ארוך מהקלט (קלוד שכפל פעם את פסקת הפתיחה, 15 מילים, ועבר את סף הנאמנות)
                if precision >= PARA_MIN_SIM and recall >= PARA_MIN_KEEP and len(wo) <= len(wi) + max(2, len(wi) // 200):
                    return out, True, len(wi), len(wi) - same
                say(f"  מנה: קלוד שינה את הטקסט (נשמר {recall:.2f}, נאמנות {precision:.3f}), ניסיון {attempt}")
            except Exception as e:  # noqa: BLE001
                say(f"  מנה: {str(e)[:120]} (ניסיון {attempt})")
        return turns_text(ch, mechanical_paragraphs), False, len(raw.split()), 0

    with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
        res = list(ex.map(one, chunks))
    text = "\n\n".join(r[0].strip() for r in res)
    dropped = sum(r[3] for r in res) / max(1, sum(r[2] for r in res))
    return text, sum(1 for r in res if r[1]), sum(1 for r in res if not r[1]), dropped


def clock(sec, long=False):
    d = int(sec)
    return f"{d // 3600}:{d % 3600 // 60:02d}:{d % 60:02d}" if (long or d >= 3600) else f"{d // 60}:{d % 60:02d}"


def hebrew_today():
    today = datetime.date.today()
    heb = ""
    try:
        from pyluach import dates
        heb = dates.HebrewDate.from_pydate(today).hebrew_date_string()
    except Exception:  # noqa: BLE001
        pass
    return " · ".join(x for x in (heb, today.strftime("%d.%m.%Y")) if x)


def timed_text(segs):
    """הקלט של הסיכום: הטקסט עם חותמת זמן [m:ss] בערך פעם ב-45 שניות ובכל חילוף דובר, כדי שציטוט יקבל זמן."""
    out, last_t, last_spk = [], -999, object()
    for s in segs:
        t = str(s.get("text", "")).strip()
        if not t:
            continue
        spk = s.get("spk")
        if spk != last_spk or s.get("start", 0) - last_t >= 45:
            out.append(f"\n[{clock(s.get('start', 0))}]" + (f" **דובר {spk}:**" if spk else ""))
            last_t, last_spk = s.get("start", 0), spk
        out.append(t)
    return " ".join(out).strip()


def add_timestamps(body, segs, long):
    """מוסיף [זמן] בתחילת כל פסקה: מאתר את 3 המילים הראשונות של הפסקה ברצף המילים של התמלול (תמיד קדימה)."""
    flat = []
    for s in segs:
        for w in _WORD_RE.sub(" ", str(s.get("text", ""))).split():
            flat.append((w, s.get("start", 0)))
    pos, res = 0, []
    for para in body.split("\n\n"):
        if para.lstrip().startswith("#"):
            res.append(para); continue
        probe_words = _WORD_RE.sub(" ", re.sub(r"\*\*דובר \d+:\*\*", " ", para)).split()[:3]
        hit = -1
        if probe_words:
            n = len(probe_words)
            for i in range(pos, len(flat) - n + 1):
                if all(flat[i + k][0] == probe_words[k] for k in range(n)):
                    hit = i; break
        if hit >= 0:
            res.append(f"[{clock(flat[hit][1], long)}] {para}"); pos = hit + 1
        else:
            res.append(para)
    return "\n\n".join(res)


def build_docx(md_path):
    r = subprocess.run([PY, "-I", os.path.join(SCRIPTS, "request_docx.py"), md_path], capture_output=True, text=True, encoding="utf-8", errors="replace")
    docx = os.path.splitext(md_path)[0] + ".docx"
    if r.returncode != 0 or not os.path.exists(docx):
        raise SystemExit("בניית קובץ הוורד נכשלה: " + (r.stdout or r.stderr)[-300:])
    return docx


def main():
    ap = argparse.ArgumentParser(description="מקור → תמלול מתוקן בפסקאות + סיכום ערוך, שני קובצי וורד")
    ap.add_argument("source"); ap.add_argument("--name", default=""); ap.add_argument("--work", default="")
    ap.add_argument("--no-fix", action="store_true"); ap.add_argument("--no-summary", action="store_true")
    ap.add_argument("--no-claude", action="store_true", help="להתנהג כאילו קלוד לא זמין (בדיקת מסלול הגיבוי): תמלול בלבד, בלי תיקון ובלי סיכום")
    ap.add_argument("--no-diarize", action="store_true"); ap.add_argument("--no-lang", action="store_true", help="בלי זיהוי שפות")
    ap.add_argument("--fix-model", default="opus"); ap.add_argument("--para-model", default="sonnet"); ap.add_argument("--summary-model", default="opus")
    a = ap.parse_args()
    t_start = time.time()
    timings = {}
    kind = classify(a.source)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    work = a.work or os.path.join(WORK_ROOT, "תמלול-" + stamp)
    os.makedirs(work, exist_ok=True)
    say(f"תיקיית עבודה: {work}")

    # 1. מקור
    t0 = time.time()
    src = next((os.path.join(work, f) for f in os.listdir(work) if f.startswith("source.") and f.lower().endswith(MEDIA_EXT)), None)
    title = ""
    if not src:
        if kind == "drive":
            src, title = download_drive(a.source.strip(), work)
        elif kind in ("youtube", "url"):
            src, title = download_ytdlp(a.source.strip(), work)
        else:
            if not os.path.exists(a.source):
                raise SystemExit("הקובץ לא נמצא: " + a.source)
            ext = os.path.splitext(a.source)[1].lower() or ".mp4"
            src = os.path.join(work, "source" + ext)
            shutil.copy2(a.source, src)
            title = os.path.splitext(os.path.basename(a.source))[0]
    timings["download"] = round(time.time() - t0)
    info = probe(src)
    if not info["has_audio"]:
        raise SystemExit("בקובץ אין ערוץ שמע, אין מה לתמלל.")
    if info["duration"] > MAX_SECONDS:
        raise SystemExit("ההקלטה ארוכה מ-4 שעות.")
    say(f"מקור: {os.path.basename(src)}, {info['duration'] / 60:.1f} דקות")

    # 2. תמלול עברי + הפרדת דוברים, במקביל על כרטיס המסך
    t0 = time.time()
    tr_json = os.path.join(work, "source.transcript.json")

    def do_transcribe():
        return os.path.exists(tr_json) or run_step([PY, "-I", os.path.join(SCRIPTS, "transcribe.py"), src, "--out", os.path.join(work, "source.transcript"), "--guards"],
                                                   "תמלול על כרטיס המסך")

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_tr = ex.submit(do_transcribe)
        f_dia = ex.submit(lambda: [] if a.no_diarize else diarize(src, work))
        tr_ok, dia_turns = f_tr.result(), f_dia.result()
    if not tr_ok:
        raise SystemExit("התמלול נכשל.")
    timings["transcribe_and_speakers"] = round(time.time() - t0)

    # 2ב. שפות: איזה דובר / קטע מדבר בשפה אחרת. הקטעים הזרים יוצאים מהתמלול העברי לפי זמן (לא תלוי בקלוד).
    t0 = time.time()
    langs = {} if a.no_lang else detect_langs(src, work, bool(dia_turns))
    sec = langs.get("seconds") or {}
    total_sec = sum(sec.values()) or 1
    foreign_sec = {k: v for k, v in sec.items() if k != "he" and v >= 15}
    foreign_main = ""        # הקלטה שרובה המוחלט לא בעברית: מתמללים בשפת המקור
    lang_note = ""
    if foreign_sec and sec.get("he", 0) / total_sec < 0.25:
        foreign_main = max(foreign_sec, key=foreign_sec.get)
        alt = os.path.join(work, f"source.transcript.{foreign_main}")
        if os.path.exists(alt + ".json") or run_step([PY, "-I", os.path.join(SCRIPTS, "lang_segments.py"), src, "--transcribe", foreign_main, "--transcript-out", alt],
                                                     f"תמלול בשפת המקור ({lang_name(foreign_main)})"):
            tr_json = alt + ".json"
            lang_note = f"הערה: ההקלטה ב{lang_name(foreign_main)}. התמלול בשפת המקור ובלי תיקון של קלוד; הסיכום בעברית.\n\n"
            globals()["PARA_HINT"] = (f"שים לב: הקטע הזה ב{lang_name(foreign_main)}, לא בעברית. להשאיר אותו בשפת המקור ובכתב שלה, לא לתרגם ולא למחוק; "
                                      "כותרות הביניים בשפת המקור.\n\n")
        else:
            foreign_main = ""
    elif foreign_sec:
        he_json = os.path.join(work, "source.transcript.he.json")
        kept, removed = filter_hebrew(tr_json, langs, he_json)
        tr_json = he_json
        foreign_spk = {k for k, v in (langs.get("speakers") or {}).items() if v.get("lang") not in ("he", "mixed")}
        dia_turns = [t for t in dia_turns if t["speaker"] not in foreign_spk]
        names = " ו".join(lang_name(k) for k in sorted(foreign_sec, key=foreign_sec.get, reverse=True))
        lang_note = (f"הערה: בהקלטה יש גם דיבור ב{names} (כ-{clock(sum(foreign_sec.values()))} דקות, למשל תרגום). הקטעים האלה לא נכללים בתמלול; "
                     f"נכלל הדיבור בעברית בלבד. דובר שרוב דבריו בשפה אחרת הושמט כולו, גם אם אמר כמה מילים בעברית.\n\n")
        say(f"שפות: {sec} | נשארו {kept} מילים בעברית, הוסרו {removed}")
    timings["languages"] = round(time.time() - t0)
    used = tr_json
    if not load_json(tr_json).get("segments"):
        raise SystemExit("לא זוהה דיבור בהקלטה.")

    # 3. תיקון בקלוד (רק אם קלוד עונה)
    t0 = time.time()
    fixed = os.path.splitext(tr_json)[0] + ".fixed.json"
    claude_ok = (not a.no_claude) and claude_available()
    fix_ran = False
    if not (a.no_fix or not claude_ok or foreign_main):
        # claude_fix יוצא בקוד 0 גם כשלא היו תיקונים (ואז אין קובץ fixed); קוד שונה מ-0 = התיקון לא רץ
        fix_ran = os.path.exists(fixed) or run_step(
            [PY, "-I", os.path.join(SCRIPTS, "claude_fix.py"), tr_json, "--out", fixed, "--kind", "lecture", "--model", a.fix_model]
            + (["--title", a.name or title] if (a.name or title) else []), "תיקון תמלול בקלוד")
        if os.path.exists(fixed):
            used = fixed
    timings["fix"] = round(time.time() - t0)
    segs = load_json(used)["segments"]
    n_speakers = label_speakers(segs, dia_turns) if dia_turns else 0
    say(f"דוברים: {n_speakers if dia_turns else 'לא נבדק'} | קלוד: {'זמין' if claude_ok else 'לא זמין'} | תיקון: {'רץ' if fix_ran else 'לא רץ'}")

    # 4. פסקאות + 5. סיכום (במקביל)
    t0 = time.time()
    full_plain = " ".join(str(s.get("text", "")).strip() for s in segs)
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_para = ex.submit(paragraph_text, segs, a.para_model, 3, claude_ok)
        f_sum = None if (a.no_summary or not claude_ok) else ex.submit(
            claude_text, SUMMARY_SYSTEM, f"אורך ההקלטה: {clock(info['duration'])} דקות.\nהתמלול המלא (עם חותמות זמן):\n" + timed_text(segs), a.summary_model, 1500)
        body, n_ai, n_mech, dropped = f_para.result()
        summary, sum_err = "", ""
        if f_sum is not None:
            try:
                summary = f_sum.result()
            except Exception as e:  # noqa: BLE001
                sum_err = str(e)[:200]
    timings["write"] = round(time.time() - t0)
    # סימון דובר שחוזר ברצף (אחרי מחיקת קטעי שפה זרה, או בתפר בין מנות) מוסר: הסימון מופיע רק בחילוף דובר
    last, cleaned = None, []
    for para in body.split("\n\n"):
        mm = re.match(r"\s*\*\*דובר (\d+):\*\*\s*", para)
        if mm:
            if mm.group(1) == last:
                para = para[mm.end():]
            last = mm.group(1)
        if para.strip():
            cleaned.append(para.strip())
    body = "\n\n".join(cleaned)

    ai_title = ""
    m = re.match(r"\s*כותרת:\s*(.+)", summary)
    if m:
        ai_title = m.group(1).strip().strip('"').strip()
        summary = summary[m.end():].lstrip()
    # שם: מה שביקשו, אחרת שם הקובץ/הסרטון אם הוא בעברית ומשמעותי, אחרת הכותרת שקלוד הציע
    generic = (not title) or not re.search(r"[א-ת]", title) or re.search(r"(WhatsApp|Screen_Recording|VID-|AUD-|PTT-|^source$|סרטון מוואטסאפ)", title, re.I)
    name = a.name or (ai_title if (generic and ai_title) else title) or "הקלטה"
    fname = safe_name(name, 60)
    src_label = {"youtube": "יוטיוב", "drive": "גוגל דרייב", "url": "קישור", "file": ""}[kind]
    meta = "פרטים: " + " | ".join(x for x in ("הופק: " + hebrew_today(), "משך: " + clock(info["duration"]),
                                               ("מקור: " + src_label) if src_label else "", (a.source.strip() if kind != "file" else "")) if x)
    if foreign_main:
        foot = "תחתית: הופק אוטומטית · מנוע תמלול: Whisper large-v3" + (" · סיכום: Claude" if claude_ok else "")
    else:
        foot = "תחתית: הופק אוטומטית · מנוע תמלול: ivrit.ai" + (" · תיקון וסיכום: Claude" if fix_ran else " · בלי תיקון של קלוד")
    body = add_timestamps(body, segs, info["duration"] >= 3600)

    md_t = os.path.join(work, f"תמלול - {fname}.md")
    with open(md_t, "w", encoding="utf-8") as f:
        note = lang_note
        if dropped >= FOREIGN_NOTE_FROM and not lang_note:
            note += f"הערה: בהקלטה יש גם דיבור בשפה אחרת (למשל תרגום). הקטעים האלה, כ-{round(dropped * 100)}% מהמילים שתומללו, הושמטו, ונשאר הדיבור בעברית.\n\n"
        if not fix_ran and not foreign_main:
            note += "הערה: התמלול הזה לא עבר תיקון של קלוד, ולכן ייתכנו בו שגיאות תמלול (שמות, מונחים ופסוקים). הפיסוק והפסקאות חולקו אוטומטית.\n\n"
        if n_speakers >= 2:
            note += f"הערה: בהקלטה זוהו {n_speakers} דוברים. הסימון (דובר 1, דובר 2...) הוא לפי סדר הדיבור, והזיהוי אוטומטי לפי הקול.\n\n"
        f.write(f"# תמלול מלא: {name}\n\n{meta}\n\n{note}{body}\n\n{foot}\n")
    out = {"ok": True, "languages": sec, "foreign_main": foreign_main, "foreign_removed": bool(lang_note and not foreign_main), "dropped_foreign": round(dropped, 3), "claude": claude_ok, "claude_fix": bool(fix_ran), "speakers": n_speakers, "title": name, "duration": round(info["duration"]), "work": work, "kind": kind,
           "transcript_docx": build_docx(md_t), "paragraph_chunks_ai": n_ai, "paragraph_chunks_mechanical": n_mech,
           "words": len(full_plain.split()), "fixed": used == fixed}
    if summary:
        md_s = os.path.join(work, f"סיכום - {fname}.md")
        with open(md_s, "w", encoding="utf-8") as f:
            f.write(f"# סיכום: {name}\n\n{meta}\n\n{summary}\n\n{foot}\n")
        out["summary_docx"] = build_docx(md_s)
    elif not a.no_summary and claude_ok:
        out["summary_error"] = sum_err or "הסיכום חזר ריק"
    timings["total"] = round(time.time() - t_start)
    out["timings"] = timings
    say("RESULT " + json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
