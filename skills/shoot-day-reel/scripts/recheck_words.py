# -*- coding: utf-8 -*-
"""בדיקה חוזרת של מקומות לא ברורים: חותך קטע שמע קצר ממצלמה 1 ומתמלל אותו שוב פעמיים
(עם אוצר המילים הרגיל ועם פתיח נייטרלי), כדי להשוות לתמלול המקורי. שימוש: recheck_words.py <תיקיית-פלט>
המקומות לבדיקה: SPOTS ב-reels_config.py של הצילום."""
import glob, os, subprocess, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shoot_common import S as PIPE, takes_dir, load_shoot_config  # noqa: E402
TAKES = takes_dir()
S = os.path.join(PIPE, "transcribe.py")
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
SPOTS = load_shoot_config().SPOTS
for clip, a, d in SPOTS:
    src = glob.glob(os.path.join(TAKES, "**", clip + "*.MP4"), recursive=True)
    src = [p for p in src if "נפסלו" not in p][0]
    wav = os.path.join(out, f"{clip}_{a}.wav")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", str(a), "-t", str(d), "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
    print(f"== {clip} {a // 60}:{a % 60:02d} (+{d}s)")
    for tag, extra in (("רגיל", []), ("נייטרלי", ["--vocab-words", "0", "--initial-prompt", "דיבור בעברית."])):
        base = os.path.join(out, f"{clip}_{a}_{tag}")
        subprocess.run([sys.executable, "-I", S, wav, "--out", base, "--beam", "8"] + extra, capture_output=True)
        txt = open(base + ".txt", encoding="utf-8").read().strip().replace("\n", " ")
        print(f"   {tag}: {txt}")
