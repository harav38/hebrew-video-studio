# -*- coding: utf-8 -*-
"""overlay.py - כל המנוע בפקודה אחת: build -> cap -> comp.

  בדיקה בעין לפני רינדור מלא (מהיר, כמה פריימים):
    python overlay.py --video in.mp4 --transcript in.json --spec spec.json --scene book-page --work work\\bp --stills 1.0,6.5,9.0
  רינדור מלא:
    python overlay.py --video in.mp4 --transcript in.json --spec spec.json --scene book-page --work work\\bp --out out.mp4

תיקיית העבודה (--work) מקבלת scene.json, תיקיית fr עם הפריימים ותמונות הבדיקה. עדיף נתיב באנגלית בלבד.
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # גם כשמריצים עם python -I
import _env  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def step(cmd):
    r = subprocess.run(cmd)
    if r.returncode:
        raise SystemExit(f"השלב נכשל (קוד {r.returncode}): {os.path.basename(cmd[1])}")


def main():
    ap = argparse.ArgumentParser(description="שכבת גרפיקה על וידאו: build, cap, comp בפקודה אחת")
    ap.add_argument("--video", required=True)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--scene")
    ap.add_argument("--brand")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--work", required=True, help="תיקיית עבודה (נוצרת אם חסרה)")
    ap.add_argument("--stills", help="רק בדיקה: זמנים מתחילת הקטע, מופרדים בפסיק")
    ap.add_argument("--out", help="קובץ הווידאו הסופי")
    ap.add_argument("--workers", type=int, default=1, help="כמה דפי צילום במקביל")
    ap.add_argument("--encoder", default="auto", choices=["auto", "nvenc", "x264"])
    ap.add_argument("--keep-frames", action="store_true", help="לא למחוק את תיקיית הפריימים אחרי ההרכבה")
    _env.add_tool_args(ap)
    a = ap.parse_args()
    _env.common()
    if not a.stills and not a.out:
        raise SystemExit("צריך --stills (בדיקה) או --out (רינדור), או שניהם")
    py, node = sys.executable, _env.node()
    os.makedirs(a.work, exist_ok=True)
    scene = os.path.join(a.work, "scene.json")
    fr = os.path.join(a.work, "fr")
    b = [py, os.path.join(HERE, "build.py"), "--video", a.video, "--transcript", a.transcript, "--spec", a.spec,
         "--scale", str(a.scale), "--out", scene]
    if a.scene:
        b += ["--scene", a.scene]
    if a.brand:
        b += ["--brand", a.brand]
    step(b)
    tools = _env.node_tool_args(a)
    cap = [node, os.path.join(HERE, "cap.js"), "--scene", scene] + tools
    if a.stills:
        step(cap + ["--out", a.work, "--stills", a.stills])
        step([py, os.path.join(HERE, "comp.py"), "still", "--scene", scene, "--frames", a.work, "--times", a.stills])
    if a.out:
        if os.path.isdir(fr):
            shutil.rmtree(fr)
        step(cap + ["--out", fr, "--workers", str(a.workers)])
        step([py, os.path.join(HERE, "comp.py"), "video", "--scene", scene, "--frames", fr, "--out", a.out, "--encoder", a.encoder])
        if not a.keep_frames:
            shutil.rmtree(fr, ignore_errors=True)


if __name__ == "__main__":
    main()
