# -*- coding: utf-8 -*-
"""תמלול עברי מקומי על כרטיס המסך. פלט: <out>.json (מילים עם זמנים), <out>.srt, <out>.txt (עם זמני משפטים).
שימוש: python transcribe.py <וידאו או שמע> [--out <נתיב בלי סיומת>] [--beam 5]"""
import os, sys, argparse, tempfile, time, wave
sys.path.insert(0, os.path.dirname(__file__))
from common import *

ap = argparse.ArgumentParser(); ap.add_argument("media"); ap.add_argument("--out"); ap.add_argument("--beam", type=int, default=5)
ap.add_argument("--initial-prompt", default=None, help="ברירת המחדל: משפט פתיחה + אוצר מילים מקובץ הלקחים (ראו vocabulary_prompt)")
ap.add_argument("--vocab-words", type=int, default=200, help="כמה מילים לכל היותר מאוצר המילים של הלקחים (0 = בלי)")
ap.add_argument("--guards", action="store_true", help="שומרי הזיות: מילים בתוך שקט, לולאות, משפטי-קרדיט, הד של ה-prompt")
a = ap.parse_args()

from asr_common import vocabulary_prompt, vocabulary_terms, apply_guards, guards_summary, rebuild_segments  # noqa: E402
# BASE_PROMPT, FIXED_VOCAB ו-vocabulary_prompt עברו ל-asr_common.py (משותף עם transcribe_stable.py), בלי שינוי בתוכן.


if a.initial_prompt is None:
    a.initial_prompt = vocabulary_prompt(a.vocab_words)
out = a.out or os.path.splitext(a.media)[0] + ".transcript"
add_cuda_dlls()
import numpy as np
from faster_whisper import WhisperModel

tmp = tempfile.mkdtemp(); wav = os.path.join(tmp, "a.wav")
run([FFMPEG, "-v", "error", "-y", "-i", a.media, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
w = wave.open(wav); audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
dur = w.getnframes() / w.getframerate(); w.close()
t0 = time.time()
model = WhisperModel(ASR_MODEL, device="cuda", compute_type="float16")
_BIDI = "‎‏‪‫‬‭‮⁦⁧⁨⁩"
def _clean(t):
    # המנוע מוסיף לפעמים תו כיווניות בלתי נראה (U+202B) למילה הראשונה; הוא שבר את ההתאמה של תיקונים מהקבוצה
    return "".join(ch for ch in (t or "") if ch not in _BIDI).strip()
def run_model(aud, offset=0.0):
    segs, _ = model.transcribe(aud, language="he", beam_size=a.beam, word_timestamps=True, vad_filter=True,
                               initial_prompt=a.initial_prompt, condition_on_previous_text=False)
    for s in segs:
        ws = [{"id": f"w{len(words)+i}", "text": _clean(w.word), "start": round(w.start + offset, 2), "end": round(w.end + offset, 2)} for i, w in enumerate(s.words or [])]
        if a.guards:
            for ww, w in zip(ws, s.words or []):
                ww["prob"] = round(float(getattr(w, "probability", 1.0)), 2)
        words.extend(ws)
        segments.append({"start": round(s.start + offset, 2), "end": round(s.end + offset, 2), "text": _clean(s.text)})


segments, words = [], []
# נוסו ונפסלו: hotwords (הרסו את התמלול העברי) וחלוקה למקטעים של 28 שניות עם prompt לכל מקטע
# (על 5 דקות: 112 הבדלים מול 86 בלי חלוקה). ראו asr_common.py. נשארו רק השומרים (--guards).
run_model(audio)
guard_note = ""
if a.guards:
    import audiowave as aw
    db = aw.envelope_db(audio, 16000); th = aw.thresholds(db)
    n0 = len(words); words, rep = apply_guards(words, db, th, prompt_terms=vocabulary_terms(a.vocab_words))
    if len(words) != n0:
        segments = rebuild_segments(segments, words)
    guard_note = guards_summary(rep)
save_json({"source": a.media, "duration": round(dur, 2), "model": ASR_MODEL, "segments": segments, "words": words}, out + ".json")

def ts(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
with open(out + ".srt", "w", encoding="utf-8") as f:
    for i, s in enumerate(segments, 1):
        f.write(f"{i}\n{ts(s['start'])} --> {ts(s['end'])}\n{s['text']}\n\n")
with open(out + ".txt", "w", encoding="utf-8") as f:
    for s in segments:
        f.write(f"[{int(s['start']//60):02d}:{int(s['start']%60):02d}] {s['text']}\n")
shutil.rmtree(tmp, ignore_errors=True)
print(f"תמלול: {dur:.0f} שניות שמע ב-{time.time()-t0:.0f} שניות, {len(words)} מילים, {len(segments)} משפטים")
if guard_note:
    print(guard_note)
print(f"קבצים: {out}.json / .srt / .txt")
