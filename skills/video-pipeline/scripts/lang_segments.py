# -*- coding: utf-8 -*-
"""
lang_segments.py - באיזו שפה מדברים בכל קטע של ההקלטה ("שליחה לתמלול").

למה: מנוע התמלול העברי (ivrit-ai) כותב דיבור בשפה אחרת כג'יבריש באותיות עבריות. בהקלטה עם מתרגם (עברית + רוסית)
יצא תמלול מעורבב. כאן מזהים שפה לכל קטע דיבור, כדי שהתמלול העברי יכלול רק את העברית, בלי תלות בקלוד.

איך: מודל whisper רב-לשוני שכבר במחשב (large-v3-turbo) מזהה שפה לכל חלון דיבור (עד 20 שניות). החלונות נלקחים
מהפרדת הדוברים (diarize.py) כשיש, אחרת חלונות קבועים של 12 שניות.
שמרני בכוונה: קטע נחשב שפה זרה רק כשהזיהוי בטוח (0.6 ומעלה) והסיכוי לעברית נמוך (מתחת ל-0.2), ושפה זרה נחשבת
אמיתית רק אם נמצאה ב-3 חלונות ו-20 שניות לפחות. כל ספק = עברית (לא מוחקים עברית בטעות).

פלט: <out>.langs.json = {"windows": [{start, end, speaker, lang, prob}], "seconds": {"he": .., "ru": ..}, "dominant": "he", "foreign": ["ru"]}
עם --transcribe <lang> --transcript-out <base>: מתמלל את כל ההקלטה בשפה הזו (להקלטה שרובה לא בעברית), באותו מבנה JSON של transcribe.py.

שימוש: python -I lang_segments.py <מדיה> [--speakers source.speakers.json] [--out base] [--transcribe ru --transcript-out base]
"""
import os, sys, argparse, tempfile, time, wave, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FFMPEG, add_cuda_dlls, load_json, save_json, run  # noqa: E402

MULTI_MODEL = "deepdml/faster-whisper-large-v3-turbo-ct2"
WIN_MAX, WIN_MIN = 20.0, 2.5
SURE, HE_LOW = 0.6, 0.2
REAL_MIN_WINDOWS, REAL_MIN_SECONDS = 3, 20.0


def windows_from_turns(turns):
    merged = []
    for t in sorted(turns, key=lambda x: x["start"]):
        if merged and merged[-1]["speaker"] == t["speaker"] and t["start"] - merged[-1]["end"] < 0.8:
            merged[-1]["end"] = max(merged[-1]["end"], t["end"])
        else:
            merged.append({"start": t["start"], "end": t["end"], "speaker": t["speaker"]})
    out = []
    for m in merged:
        s = m["start"]
        while m["end"] - s > WIN_MAX:
            out.append({"start": s, "end": s + WIN_MAX, "speaker": m["speaker"]}); s += WIN_MAX
        out.append({"start": s, "end": m["end"], "speaker": m["speaker"]})
    return out


def main():
    ap = argparse.ArgumentParser(description="זיהוי שפה לכל קטע דיבור")
    ap.add_argument("media"); ap.add_argument("--speakers"); ap.add_argument("--out")
    ap.add_argument("--transcribe", default=""); ap.add_argument("--transcript-out", default="")
    ap.add_argument("--win-min", type=float, default=WIN_MIN)
    a = ap.parse_args()
    globals()["WIN_MIN"] = a.win_min
    base = a.out or os.path.splitext(a.media)[0]
    tmp = tempfile.mkdtemp(prefix="lang-"); wav = os.path.join(tmp, "a.wav")
    run([FFMPEG, "-v", "error", "-y", "-i", a.media, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
    add_cuda_dlls()
    import numpy as np
    from faster_whisper import WhisperModel
    w = wave.open(wav); sr = w.getframerate()
    audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    dur = len(audio) / sr; w.close(); shutil.rmtree(tmp, ignore_errors=True)
    t0 = time.time()
    model = WhisperModel(MULTI_MODEL, device="cuda", compute_type="float16")

    if a.transcribe:
        segs, _ = model.transcribe(audio, language=a.transcribe, beam_size=5, word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
        segments, words = [], []
        for s in segs:
            for x in (s.words or []):
                words.append({"id": f"w{len(words)}", "text": x.word.strip(), "start": round(x.start, 2), "end": round(x.end, 2)})
            segments.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
        outp = (a.transcript_out or base + ".transcript") + ".json"
        save_json({"source": a.media, "duration": round(dur, 2), "model": MULTI_MODEL, "language": a.transcribe, "segments": segments, "words": words}, outp)
        print(f"תמלול בשפה {a.transcribe}: {dur:.0f} שניות שמע ב-{time.time() - t0:.0f} שניות, {len(words)} מילים → {outp}")
        return

    turns = load_json(a.speakers).get("turns", []) if a.speakers and os.path.exists(a.speakers) else []
    wins = windows_from_turns(turns) if turns else [{"start": float(s), "end": min(dur, s + 12.0), "speaker": None} for s in range(0, int(dur), 12)]
    # שיטה ראשית כשיש הפרדת דוברים: שפה לכל דובר. נמדד על הקלטה עם מתרגם: זיהוי שפה על חלון של 2-5 שניות
    # טועה לשני הכיוונים (עברית קצרה זוהתה fr/pt, רוסית עם מונחים עבריים זוהתה he), אבל הפרדת הדוברים הייתה מדויקת.
    # לכן מחברים את כל הדיבור של כל דובר, חותכים למקטעים של 25 שניות ומזהים שפה על כל מקטע. דובר שרוב המקטעים שלו בשפה זרה
    # = כל הדיבור שלו בשפה הזו. דובר מעורב (30%-60%) או הקלטה בלי הפרדת דוברים: נשארים בזיהוי לפי חלון (למטה).
    speakers = {}
    if turns:
        by_spk = {}
        for t in turns:
            by_spk.setdefault(t["speaker"], []).append(audio[int(t["start"] * sr):int(t["end"] * sr)])
        for spk, parts in by_spk.items():
            cat = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
            total = len(cat) / sr
            votes, chunk = {}, int(25 * sr)
            for i in range(0, len(cat), chunk):
                c = cat[i:i + chunk]
                if len(c) < 8 * sr:
                    continue
                lang, prob, _ = model.detect_language(c)
                if prob >= 0.5:
                    votes[lang] = votes.get(lang, 0) + len(c) / sr
            voted = sum(votes.values())
            foreign = {k: v for k, v in votes.items() if k != "he"}
            share = (sum(foreign.values()) / voted) if voted else 0.0
            top_foreign = max(foreign, key=foreign.get) if foreign else None
            speakers[spk] = {"seconds": round(total, 1), "votes": {k: round(v) for k, v in votes.items()}, "foreign_share": round(share, 2),
                             "lang": top_foreign if (share >= 0.6 and top_foreign and voted >= 16) else ("he" if (share <= 0.3 or not voted) else "mixed")}
    for win in wins:
        win["lang"], win["prob"], win["p_he"] = None, 0.0, 0.0
        sp = speakers.get(win.get("speaker"), {}).get("lang")
        if sp and sp != "mixed":
            win["lang"], win["by"] = sp, "speaker"
            continue
        if win["end"] - win["start"] < WIN_MIN:
            continue
        clip = audio[int(win["start"] * sr):int(win["end"] * sr)]
        if not len(clip) or float(np.abs(clip).max()) < 0.01:
            continue
        lang, prob, allp = model.detect_language(clip)
        p_he = dict(allp).get("he", 0.0) if allp else (prob if lang == "he" else 0.0)
        win["prob"], win["p_he"], win["top"] = round(float(prob), 2), round(float(p_he), 2), lang
        win["lang"] = lang if (lang != "he" and prob >= SURE and p_he < HE_LOW) else "he"
    # שפה זרה "אמיתית" רק אם חזרה מספיק; אחרת הכל עברית
    stats = {}
    for win in wins:
        if win["lang"] and win["lang"] != "he" and win.get("by") != "speaker":
            c = stats.setdefault(win["lang"], [0, 0.0]); c[0] += 1; c[1] += win["end"] - win["start"]
    real = {k for k, (n, sec) in stats.items() if n >= REAL_MIN_WINDOWS and sec >= REAL_MIN_SECONDS}
    for win in wins:
        if win["lang"] and win["lang"] != "he" and win.get("by") != "speaker" and win["lang"] not in real:
            win["lang"] = "he"
    # חלון קצר בלי זיהוי: יורש מהשכן הקרוב של אותו דובר, אחרת מהשכן הקרוב
    for i, win in enumerate(wins):
        if win["lang"]:
            continue
        cands = [(abs(j - i), o["lang"]) for j, o in enumerate(wins) if o["lang"] and o["speaker"] == win["speaker"] and abs(j - i) <= 4]
        if not cands:
            cands = [(abs(j - i), o["lang"]) for j, o in enumerate(wins) if o["lang"] and abs(j - i) <= 2]
        win["lang"] = min(cands)[1] if cands else "he"
        win["inherited"] = True
    seconds = {}
    for win in wins:
        seconds[win["lang"]] = round(seconds.get(win["lang"], 0) + win["end"] - win["start"], 1)
    dominant = max(seconds, key=seconds.get) if seconds else "he"
    for spk, info in speakers.items():
        print(f"  דובר {spk}: {info['seconds']} שניות, הצבעות {info['votes']}, חלק זר {info['foreign_share']} → {info['lang']}")
    res = {"source": a.media, "model": MULTI_MODEL, "seconds_to_detect": round(time.time() - t0), "speakers": speakers, "windows": wins, "seconds": seconds,
           "dominant": dominant, "foreign": sorted(k for k in seconds if k != "he")}
    save_json(res, base + ".langs.json")
    print(f"שפות: {seconds} | עיקרית: {dominant} | {len(wins)} חלונות ב-{res['seconds_to_detect']} שניות → {base}.langs.json")


if __name__ == "__main__":
    main()
