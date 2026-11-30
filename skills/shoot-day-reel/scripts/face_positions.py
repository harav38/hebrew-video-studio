# -*- coding: utf-8 -*-
"""איפה הפנים של הדובר בכל מצלמה ובכל טייק (YuNet), כדי לקבוע חיתוך לכל טייק בנפרד.
מדפיס חציון ומינימום/מקסימום של מרכז הפנים ורוחבן, בקואורדינטות הפריים המקורי (2160x3840)."""
import glob, os, subprocess, sys
import cv2
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shoot_common import S, load_shoot_config  # noqa: E402
import yt_reel  # noqa: E402

REELS = load_shoot_config().REELS
model = glob.glob(os.path.join(S, "*yunet*.onnx"))[0]
det = cv2.FaceDetectorYN.create(model, "", (540, 960), 0.6, 0.3, 50)
seen = {}
for key, R in REELS.items():
    for pid, p in R["pieces"].items():
        seen[(p["clip"], round(p["a"]), round(p["b"]))] = p
for (clip, _, _), p in seen.items():
    f1, f2, off = yt_reel.clip_paths(clip)
    for cam, f, o in (("חזית", f1, 0.0), ("צד", f2, off)):
        pts = []
        for t in np.linspace(p["a"] + 3, min(p["b"], p["a"] + 200) - 4, 10):
            raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{t - o:.2f}", "-i", f, "-frames:v", "1", "-vf", "scale=540:960",
                                  "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
            if len(raw) != 540 * 960 * 3:
                continue
            img = np.frombuffer(raw, np.uint8).reshape(960, 540, 3)
            _, faces = det.detect(img)
            if faces is not None and len(faces):
                x, y, w, h = max(faces, key=lambda r: r[2] * r[3])[:4]
                pts.append(((x + w / 2) * 4, (y + h / 2) * 4, w * 4))
        if pts:
            a = np.array(pts)
            print(f"{clip} {p['a']:.0f}-{p['b']:.0f} {cam}: n={len(pts)} cx {np.median(a[:,0]):.0f} ({a[:,0].min():.0f}-{a[:,0].max():.0f})"
                  f" cy {np.median(a[:,1]):.0f} ({a[:,1].min():.0f}-{a[:,1].max():.0f}) w {np.median(a[:,2]):.0f}")
        else:
            print(clip, cam, "לא זוהו פנים")
