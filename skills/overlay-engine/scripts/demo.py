# -*- coding: utf-8 -*-
"""demo.py - בדיקת התקנה: מריץ את המנוע מקצה לקצה על וידאו דמה, בלי חומר אמיתי.

יוצר ב-ffmpeg וידאו דמה (צבע אחיד + טון) באורך התמלול המומצא שב-examples, ומריץ עליו את הסצנות שנבחרו.

  python demo.py --work C:\\temp\\overlay-demo                      שלוש סצנות, סטילס בלבד (מהיר)
  python demo.py --work C:\\temp\\overlay-demo --scenes all --video  כל עשר הסצנות, כולל וידאו
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # גם כשמריצים עם python -I
import _env  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(_env.SKILL_DIR, "examples")


def main():
    ap = argparse.ArgumentParser(description="בדיקת התקנה של מנוע שכבות הגרפיקה על וידאו דמה")
    ap.add_argument("--work", required=True, help="תיקיית עבודה זמנית (נתיב באנגלית)")
    ap.add_argument("--scenes", default="book-page,documentary,daily-strip", help='שמות מופרדים בפסיק, או "all"')
    ap.add_argument("--video", action="store_true", help="להפיק גם וידאו, לא רק תמונות בדיקה")
    ap.add_argument("--workers", type=int, default=1)
    _env.add_tool_args(ap)
    a = ap.parse_args()
    _env.common()
    with open(os.path.join(_env.SKILL_DIR, "scenes.meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    with open(os.path.join(EX, "transcript.json"), encoding="utf-8") as f:
        dur = json.load(f)["duration"]
    names = list(meta) if a.scenes == "all" else [s.strip() for s in a.scenes.split(",") if s.strip()]
    os.makedirs(a.work, exist_ok=True)
    srcs = {}
    for size, color in (("1080x1920", "0x4A5A52"), ("1920x1080", "0x4E4A5C")):
        p = os.path.join(a.work, f"demo-{size}.mp4")
        if not os.path.isfile(p):
            r = subprocess.run([_env.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=25:d={dur}",
                                "-f", "lavfi", "-i", f"sine=frequency=220:duration={dur}", "-shortest",
                                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", p])
            if r.returncode:
                raise SystemExit("יצירת וידאו הדמה נכשלה")
        srcs[size] = p
    extra = []
    for k in ("chrome", "puppeteer"):
        if getattr(a, k):
            extra += ["--" + k, getattr(a, k)]
    for d in a.fonts_dir or []:
        extra += ["--fonts-dir", d]
    for name in names:
        m = meta[name]
        src = srcs["1920x1080" if (m["mode"] == "window" or m["design"][0] > m["design"][1]) else "1080x1920"]
        work = os.path.join(a.work, name)
        cmd = [sys.executable, os.path.join(HERE, "overlay.py"), "--video", src, "--transcript", os.path.join(EX, "transcript.json"),
               "--spec", os.path.join(EX, "data.json"), "--scene", name, "--work", work, "--stills", "0.6,2.5,4.5",
               "--workers", str(a.workers)] + extra
        if a.video:
            cmd += ["--out", os.path.join(a.work, name + ".mp4")]
        print("=====", name)
        if subprocess.run(cmd).returncode:
            raise SystemExit(f"הסצנה {name} נכשלה")
    print("הבדיקה עברה. התוצרים ב:", a.work)


if __name__ == "__main__":
    main()
