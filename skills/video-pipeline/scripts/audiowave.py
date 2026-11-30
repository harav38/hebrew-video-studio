# -*- coding: utf-8 -*-
"""audiowave.py - מדידות על גל השמע, משותפות לכל סקריפטי הצינור (לפי השיטות של editonny, MIT).
העיקרון: זמני המילים של whisper נודדים ב-0.1-0.3 שניות; גל השמע לא. לכן כל גבול חיתוך, יישור מילה ובדיקת תוצר
נמדדים כאן על מעטפת RMS של 10ms ב-48kHz, עם סף רעש שנגזר מהקובץ עצמו.

פונקציות עיקריות:
  load_mono(path, sr=48000) -> (audio float32, sr)         שמע מונו דרך ffmpeg (צינור, בלי קובץ ביניים)
  envelope_db(audio, sr, hop=0.010) -> np.ndarray של dBFS   מעטפת RMS, ערך לכל 10ms
  thresholds(db) -> dict(floor, loud, thr, weak)            סף דיבור/שקט אדפטיבי (נוסחת waveform_cut של editonny)
  pauses(db, thr, hop, min_len) -> [(start, end)]           הפסקות (רצפים מתחת לסף) באורך min_len לפחות
  speech_onset / speech_offset                              תחילת/סוף דיבור אמיתיים ליד זמן משוער, עם הליכה דרך עיצורים חלשים
  snap_edges(db, start, end, ...) -> (start, end)           גבולות קטע: יוצאים מזמני התמלול ומיושרים להפסקות נמדדות
  measure_loudness(path) -> dict                            loudnorm (I, TP, LRA, thresh, offset) + ebur128 true peak
  clipping_report(audio) / echo_report(audio, sr, db, thr)  אבחון הקלטה: קליפינג והד, לפני בחירת ניקוי
  hebrew_norm(text)                                         נרמול מילה עברית להשוואה (בלי ניקוד/פיסוק/גרשיים)
כל הערכים המספריים: ראו הסקיל studio-knowledge, references/metrics-and-timings.md (סעיפים 1-3, 11)."""
import os, re, json, subprocess, unicodedata
import numpy as np
from common import FFMPEG, FFPROBE

HOP = 0.010           # שניות למדגם מעטפת
FLOOR_TO_TH_DB = 14   # הסף לפחות 14 dB מעל הרצפה
SPEECH_TO_TH_DB = 20  # ולא קרוב מ-20 dB לרמת הדיבור
SPEECH_TO_TH_MAX_DB = 28  # ולא נמוך מ-28 dB מתחת לדיבור (טלפון עם דיכוי רעש: רווחים ב-72-, נשימות ב-45-)
WEAK_ABOVE_FLOOR = 6  # "צליל חלש" (עיצור, זנב מילה) = לפחות 6 dB מעל הרצפה
WEAK_BELOW_TH = 12    #   ולפחות 12 dB מתחת לסף
WEAK_REACH = 0.12     # עד כמה הולכים דרך צליל חלש כדי להגן על עיצור (שניות)
PAD_AFTER = 0.06      # ריפוד אחרי סוף מילה
PAD_BEFORE = 0.07     # ריפוד לפני תחילת מילה
RISE_DB = 3.0         # עלייה כזו בזמן ההליכה = התחלת משהו אחר (קליק, נשימה, המילה הבאה): עוצרים


def audio_offset(path):
    """start_time של ערוץ השמע (קבצי MOV מאייפון: השמע מתחיל אחרי הווידאו)."""
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=start_time",
                            "-of", "json", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
        st = json.loads(r.stdout)["streams"][0].get("start_time")
        return float(st) if st not in (None, "N/A") else 0.0
    except Exception:
        return 0.0


def load_mono(path, sr=48000, start=None, end=None):
    """שמע מונו float32 דרך ffmpeg. הזמן 0 של המערך = הזמן 0 של הקובץ (היסט ערוץ השמע מפוצה ב-apad בתחילת הערוץ)."""
    cmd = [FFMPEG, "-v", "error", "-nostdin"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", os.path.abspath(path)]
    if end:
        cmd += ["-to" if not start else "-t", f"{(end - (start or 0)):.3f}"]
    off = audio_offset(path) if not start else 0.0
    af = f"adelay={int(round(off * 1000))}:all=1," if off > 0.001 else ""
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-af", af + "aformat=sample_fmts=flt", "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise SystemExit("קריאת שמע נכשלה:\n" + r.stderr.decode("utf-8", "replace")[-1500:])
    return np.frombuffer(r.stdout, dtype=np.float32), sr


def envelope_db(audio, sr, hop=HOP):
    n = max(1, int(round(sr * hop)))
    m = len(audio) // n
    if m == 0:
        return np.array([-100.0])
    x = audio[:m * n].reshape(m, n).astype(np.float64)
    rms = np.sqrt((x * x).mean(axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-6))


def thresholds(db):
    floor = float(np.percentile(db, 10)); loud = float(np.percentile(db, 90))
    thr = min(max(floor + FLOOR_TO_TH_DB, loud - SPEECH_TO_TH_MAX_DB), loud - SPEECH_TO_TH_DB)
    # הקלטת טלפון עם רעש קבוע (למשל רצפה -31, דיבור -13): הנוסחה לבדה נותנת סף מתחת לרצפה.
    # לכן, כמו speech_regions של editonny, הסף חייב לעבור את *שיאי* הרעש (אחוזון 90 של החלונות השקטים + 3) ולא להתקרב לדיבור מ-6 dB
    noise = db[db <= floor + WEAK_ABOVE_FLOOR]
    if len(noise) >= 20:
        thr = max(thr, float(np.percentile(noise, 90)) + 3.0)
    thr = min(thr, loud - 6.0)
    weak = max(floor + WEAK_ABOVE_FLOOR, thr - WEAK_BELOW_TH)
    return {"floor": round(floor, 1), "loud": round(loud, 1), "thr": round(thr, 1), "weak": round(weak, 1),
            "snr": round(loud - floor, 1)}


def pauses(db, thr, hop=HOP, min_len=0.25, t0=0.0):
    """רצפים מתחת לסף באורך min_len לפחות. מחזיר [(start, end)] בשניות."""
    quiet = db < thr
    out, i, n = [], 0, len(db)
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * hop >= min_len:
                out.append((round(t0 + i * hop, 3), round(t0 + j * hop, 3)))
            i = j
        else:
            i += 1
    return out


def _walk_back(db, i, weak, thr, hop, reach):
    """מ-i אחורה דרך צליל חלש (עיצור לפני תחילת מילה), עד reach שניות. עוצר כשהרמה יורדת מתחת ל-weak או עולה מחדש."""
    i = min(max(0, i), len(db) - 1)  # אינדקס מעבר לקצה (מילה בסוף הקטע) הפיל את tighten ב-IndexError
    k, lim, prev = i, max(0, i - int(reach / hop)), db[i]
    while k > lim:
        v = db[k - 1]
        if v < weak or v >= thr or v - prev > RISE_DB:
            break
        prev = v; k -= 1
    return k


def _walk_fwd(db, i, weak, thr, hop, reach):
    """מ-i קדימה דרך זנב מילה חלש, עד reach שניות."""
    i = min(max(0, i), len(db) - 1)
    k, lim, prev = i, min(len(db) - 1, i + int(reach / hop)), db[i]
    while k < lim:
        v = db[k + 1]
        if v < weak or v >= thr or v - prev > RISE_DB:
            break
        prev = v; k += 1
    return k


def speech_onset(db, t, th, hop=HOP, search=(-0.10, 0.40), prev_end=None):
    """תחילת הדיבור האמיתית ליד הזמן המשוער t (whisper מקדים מילה עד 0.3 שניות, במיוחד אחרי הפסקה).
    מחזיר זמן (שניות) של תחילת הצליל, אחרי הליכה אחורה דרך עיצור חלש. prev_end מונע חדירה למילה הקודמת."""
    n = len(db); thr, weak = th["thr"], th["weak"]
    lo = max(0, int((t + search[0]) / hop)); hi = min(n - 1, int((t + search[1]) / hop))
    if prev_end is not None:
        lo = max(lo, int((prev_end + 0.05) / hop))
    if lo >= hi:
        return t
    seg = db[lo:hi + 1]
    above = np.where(seg >= thr)[0]
    if len(above) == 0:
        return t
    if seg[0] >= thr:
        # דיבור רציף (אין שקט לפני המילה): העמק העמוק ביותר ב--0.08..+0.20, ורק אם אחריו עלייה של 10 dB לפחות (align_words של editonny)
        vlo = max(lo, int((t - 0.08) / hop)); vhi = min(hi, int((t + 0.20) / hop))
        if vhi <= vlo:
            return t
        v = int(vlo + np.argmin(db[vlo:vhi + 1]))
        after = db[v:min(n, v + int(0.20 / hop)) + 1]
        if len(after) and after.max() - db[v] >= 10.0:
            return round(float(v * hop), 3)
        return t
    # אחרי שקט: הצליל הראשון שנמשך לפחות 40ms מעל הסף, ואז אחורה דרך עיצור חלש
    i = None
    for k in above:
        if k + 4 <= len(seg) and (seg[k:k + 4] >= thr).all():
            i = lo + k; break
    if i is None:
        i = lo + above[0]
    i = _walk_back(db, i, weak, thr, hop, WEAK_REACH)
    return round(float(i * hop), 3)


def speech_offset(db, t, th, hop=HOP, search=(-0.40, 0.25)):
    """סוף הדיבור האמיתי ליד t: הדגימה האחרונה מעל הסף בחלון, ואז הליכה קדימה דרך זנב חלש."""
    n = len(db); thr, weak = th["thr"], th["weak"]
    lo = max(0, int((t + search[0]) / hop)); hi = min(n - 1, int((t + search[1]) / hop))
    if lo >= hi:
        return t
    seg = db[lo:hi + 1]
    above = np.where(seg >= thr)[0]
    if len(above) == 0:
        return t
    i = lo + above[-1]
    i = _walk_fwd(db, i, weak, thr, hop, WEAK_REACH * 2)  # זנב מילה: עד 200ms (waveform_cut)
    return round(float((i + 1) * hop), 3)


def snap_edges(db, start, end, th, hop=HOP, pad_in=0.08, pad_out=0.12, max_grow=0.25, max_shrink=0.40):
    """גבולות של קטע מתוך זמני התמלול: ההתחלה זזה אל תחילת הדיבור (פחות pad_in), הסוף אל סוף הדיבור (ועוד pad_out).
    גבול שיושב על דיבור מותר לגדול עד max_grow כדי לסיים מילה, או להתכווץ עד max_shrink כדי לזרוק מילה חתוכה.
    'סיום המילה מנצח בתיקו' (precise_edges של editonny)."""
    n = len(db); thr = th["thr"]
    s_i = max(0, min(n - 1, int(start / hop))); e_i = max(0, min(n - 1, int(end / hop)))
    # התחלה
    if db[s_i] >= thr:  # יושבת על דיבור: אחורה עד הפסקה (עד max_grow), אחרת קדימה עד הפסקה (עד max_shrink)
        k, lim = s_i, max(0, s_i - int(max_grow / hop))
        while k > lim and db[k] >= thr:
            k -= 1
        if db[k] >= thr:
            k2, lim2 = s_i, min(n - 1, s_i + int(max_shrink / hop))
            while k2 < lim2 and db[k2] >= thr:
                k2 += 1
            k = k2 if db[k2] < thr else k
        s_i = k
    on = speech_onset(db, s_i * hop, th, hop, search=(0.0, 0.60))
    new_start = max(0.0, on - pad_in)
    # סוף
    if db[e_i] >= thr:
        k, lim = e_i, min(n - 1, e_i + int(max_grow / hop))
        while k < lim and db[k] >= thr:
            k += 1
        if db[k] >= thr:
            k2, lim2 = e_i, max(0, e_i - int(max_shrink / hop))
            while k2 > lim2 and db[k2] >= thr:
                k2 -= 1
            k = k2 if db[k2] < thr else k
        e_i = k
    off = speech_offset(db, e_i * hop, th, hop, search=(-0.60, 0.0))
    new_end = min(n * hop, off + pad_out)
    if new_end <= new_start + 0.2:
        return start, end
    return round(float(new_start), 3), round(float(new_end), 3)


def measure_loudness(path, extra_af=""):
    """מדידת loudnorm (למעבר שני) + true peak מדויק. מחזיר dict עם input_i, input_tp, input_lra, input_thresh, target_offset, tp_ebur."""
    af = (extra_af + "," if extra_af else "") + "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json"
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", os.path.abspath(path), "-vn", "-af", af, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        raise SystemExit("מדידת loudnorm נכשלה:\n" + r.stderr[-1500:])
    j = {k: float(v) if v not in ("-inf", "inf") else -99.0 for k, v in json.loads(m.group(0)).items() if k != "normalization_type"}
    r2 = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", os.path.abspath(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    summ = r2.stderr[r2.stderr.rfind("Summary:"):]  # רק הסיכום (השורות לפניו הן מדידות רגעיות, ה-LRA הראשון בהן 0.0)
    m2 = re.search(r"True peak:\s*\n?\s*Peak:\s*(-?[\d.]+|-inf)", summ)
    j["tp_ebur"] = float(m2.group(1)) if m2 and m2.group(1) != "-inf" else -99.0
    m3 = re.search(r"Integrated loudness:\s*\n?\s*I:\s*(-?[\d.]+)", summ)
    j["i_ebur"] = float(m3.group(1)) if m3 else j["input_i"]
    m4 = re.search(r"LRA:\s*(-?[\d.]+)", summ)
    j["lra_ebur"] = float(m4.group(1)) if m4 else j["input_lra"]
    return j


def clipping_report(audio):
    """קליפינג: דגימות ליד התקרה ורצפים שטוחים. מחזיר dict עם count_099, flat_runs, verdict."""
    a = np.abs(audio)
    near = int((a >= 0.99).sum())
    # רצפים שטוחים (3+ דגימות זהות מעל 0.9) = חיתוך דיגיטלי
    hi = a >= 0.9
    flat = 0
    if hi.any():
        idx = np.where(hi)[0]
        if len(idx) > 2:
            d = np.diff(audio[idx])
            flat = int((np.abs(d) < 1e-6).sum())
    over = int((a > 0.999).sum())
    verdict = "קליפינג" if (near >= 200 or flat >= 20) else ("אולי קליפינג" if near >= 20 else "תקין")
    return {"near_ceiling": near, "flat": flat, "over": over, "verdict": verdict}


def echo_report(db, th, hop=HOP):
    """הד: כמה זמן לוקח לשמע לרדת מסוף דיבור אל הרצפה+10 (זנב דעיכה, מדד גס ל-RT60). ≥0.4 קל, ≥0.6 חזק."""
    thr, floor = th["thr"], th["floor"]
    tails = []
    n = len(db); i = 1
    while i < n:
        if db[i - 1] >= thr and db[i] < thr:
            j = i
            while j < n and db[j] > floor + 10 and db[j] < thr:
                j += 1
            if j < n and db[j] <= floor + 10:
                tails.append((j - i) * hop)
            i = j if j > i else i + 1
        else:
            i += 1
    if len(tails) < 5:
        return {"tail": None, "verdict": "לא נמדד"}
    tail = float(np.median(tails))
    return {"tail": round(tail, 2), "n": len(tails), "verdict": "הד חזק" if tail >= 0.6 else ("הד קל" if tail >= 0.4 else "תקין")}


def noise_profile(db, th, hop=HOP):
    """רצפת הרעש מתוך ההפסקות (קצוצות 60ms מכל צד). מחזיר (noise_db, snr_db, verdict): ≥30 נקי, 20-30 קל, <20 חזק."""
    ps = pauses(db, th["thr"], hop, min_len=0.25)
    vals = []
    for s, e in ps:
        i0, i1 = int(s / hop) + 6, int(e / hop) - 6
        if i1 > i0:
            vals.extend(db[i0:i1].tolist())
    if len(vals) < 10:  # אין הפסקות: החלונות השקטים ביותר + 3
        noise = float(np.percentile(db, 5)) + 3
    else:
        noise = float(np.percentile(vals, 50))
    snr = th["loud"] - noise
    verdict = "נקי" if snr >= 30 else ("רעש קל" if snr >= 20 else "רעש חזק")
    return round(noise, 1), round(snr, 1), verdict


_NIQQUD = re.compile(r"[\u0591-\u05C7]")
_PUNCT = re.compile(r"[^\w\u05D0-\u05EA]+")


def hebrew_norm(text):
    """נרמול להשוואת מילים: בלי ניקוד, גרשיים, פיסוק; אותיות סופיות נשארות (הן חלק מהמילה)."""
    t = unicodedata.normalize("NFKC", text or "")
    t = _NIQQUD.sub("", t).replace("״", "").replace("”", "").replace('"', "").replace("׳", "").replace("'", "")
    t = _PUNCT.sub("", t)
    return t.strip()


def analyze(path, min_pause=0.25):
    """נוחות: טוען, מודד, ומחזיר (audio, sr, db, th, pauses)."""
    audio, sr = load_mono(path)
    db = envelope_db(audio, sr)
    th = thresholds(db)
    return audio, sr, db, th, pauses(db, th["thr"], HOP, min_pause)
