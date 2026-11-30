# -*- coding: utf-8 -*-
"""fontboard.py - לוח אותיות: תמונה אחת שמשווה את אותו משפט בכמה פונטים.

מאתר את Chrome, puppeteer-core ותיקיות הפונטים (כמו שאר המנוע) ומריץ את fontboard.js.

  python fontboard.py --out board.png --fonts Romm,RommT,DavidL,Frank,Karan --current Heebo
  python fontboard.py --out board.png --headline "שם הסדרה|שורה שנייה" --line "משפט מהסרטון" --verse none

כינויי הפונטים: המפתח alias ב-fonts.json שבשורש הסקיל. בלי --fonts מוצגים כל הפונטים שנמצאו.
כדאי לכתוב ב---headline וב---line טקסט אמיתי מהחומר של הארגון: אות נבחרת על המילים שייכתבו בה.
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # גם כשמריצים עם python -I
import _env  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(description="לוח אותיות: אותו טקסט בכמה פונטים, בתמונה אחת")
    ap.add_argument("--out", required=True, help="קובץ PNG")
    ap.add_argument("--fonts", help="כינויים מופרדים בפסיק, לפי הסדר שיוצג")
    ap.add_argument("--current", help="הכינוי של הפונט שבשימוש היום (יוצג ראשון)")
    ap.add_argument("--headline", help='כותרת; "|" מפריד בין שורות')
    ap.add_argument("--line", help="משפט רגיל")
    ap.add_argument("--verse", help='טקסט מנוקד; "none" מוותר על השורה')
    ap.add_argument("--cols", type=int, default=2)
    ap.add_argument("--bg", help="צבע הרקע של האריחים, למשל #2A2420")
    _env.add_tool_args(ap)
    a = ap.parse_args()
    _env.common()
    cmd = [_env.node(), os.path.join(HERE, "fontboard.js"), "--out", a.out, "--cols", str(a.cols)] + _env.node_tool_args(a)
    for k in ("fonts", "current", "headline", "line", "verse", "bg"):
        v = getattr(a, k)
        if v:
            cmd += ["--" + k, v]
    sys.exit(subprocess.run(cmd).returncode)


if __name__ == "__main__":
    main()
