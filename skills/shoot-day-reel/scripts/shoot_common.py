# -*- coding: utf-8 -*-
"""shoot_common.py - משותף לכלי "יום צילום" (שתי מצלמות): נתיבים מקובץ ההגדרות של מערכת הוידאו, וטעינת קובץ ההגדרות של הצילום.

שני קבצים:
1. קובץ ההגדרות הכללי (common.py של video-pipeline): המפתחות shoot_day.* (ראו CONFIG-KEYS.md).
2. קובץ הגדרות של צילום אחד (reels_config.py): הקליפים, החיתוכים, הרילסים, תוכנית המיון והנושאים.
   מעתיקים את reels_config.example.py לתיקיית הצילום (shoot_day.work_dir) בשם reels_config.py וממלאים.
   אפשר גם נתיב אחר: משתנה הסביבה SHOOT_CONFIG או shoot_day.reels_config בהגדרות.

תיקיית הצילום (shoot_day.work_dir, או משתנה הסביבה SHOOT_DAY_DIR) מחזיקה: הורדה\\, טייקים\\, תמלולים\\, פריימים\\.
"""
import os, sys, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
PIPELINE = os.path.normpath(os.path.join(HERE, "..", "..", "video-pipeline", "scripts"))   # הסקיל video-pipeline שמותקן לידו
if PIPELINE not in sys.path:
    sys.path.insert(0, PIPELINE)
from common import cfg, DRIVE_ROOT, FOLDERS, FONTS_DIR, MUSIC_DIR, ASCII_WORK_DIR, SPEAKER_SHORT  # noqa: E402

S = PIPELINE                                                     # סקריפטי הצינור (apply_fixes, trim_ends, render...)
SHOOT_DIR = os.environ.get("SHOOT_DAY_DIR") or cfg("shoot_day.work_dir", "")
WORK = cfg("shoot_day.render_dir", os.path.join(ASCII_WORK_DIR, "shoot-day"))    # תיקיית עבודה בנתיב ASCII (ffmpeg / aria2c)
LUT_DIR = cfg("shoot_day.lut_dir", WORK)                         # cam1.cube / cam2.cube (נוצרים ב-make_lut.py)
OUT = cfg("shoot_day.out_dir", os.path.join(SHOOT_DIR, "תוצרים") if SHOOT_DIR else "")
FONTS = FONTS_DIR
MUSIC = MUSIC_DIR
DRIVE_READY = os.path.join(DRIVE_ROOT, FOLDERS["shoot_day"], "3-מוכן")
LABEL = cfg("shoot_day.label", "יום צילום")                      # איך קוראים לצילום בביו ובדוח (למשל "יום צילום עם <הדובר>")


def need_shoot_dir():
    if not SHOOT_DIR or not os.path.isdir(SHOOT_DIR):
        raise SystemExit("לא הוגדרה תיקיית הצילום: ממלאים shoot_day.work_dir בקובץ ההגדרות או מגדירים את משתנה הסביבה SHOOT_DAY_DIR")
    return SHOOT_DIR


def takes_dir():
    return os.path.join(need_shoot_dir(), "טייקים")


def transcripts_dir():
    return os.path.join(need_shoot_dir(), "תמלולים")


def load_shoot_config():
    """טוען את reels_config.py של הצילום ומחזיר אותו כמודול."""
    cands = [os.environ.get("SHOOT_CONFIG", ""), cfg("shoot_day.reels_config", "")]
    if SHOOT_DIR:
        cands.append(os.path.join(SHOOT_DIR, "reels_config.py"))
    cands.append(os.path.join(HERE, "reels_config.py"))
    path = next((p for p in cands if p and os.path.isfile(p)), "")
    if not path:
        raise SystemExit("לא נמצא reels_config.py של הצילום. מעתיקים את reels_config.example.py לתיקיית הצילום בשם reels_config.py "
                         "וממלאים (או SHOOT_CONFIG=<נתיב>).")
    spec = importlib.util.spec_from_file_location("reels_config", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
