# -*- coding: utf-8 -*-
"""
diarize.py - הפרדת דוברים (מי מדבר מתי) לשיעור, ותיוג התמלול לפי דובר (פורמט 3).

למה: רילס טוב הוא "קול אחד". בשיעור יש שאלות מהקהל ודיבור הדדי, ועד היום זיהינו אותם ידנית מהתמלול.
איך: pyannote.audio (community-1) על המעבד (ה-torch במחשב הוא CPU), הטוקן של HuggingFace נקרא בזמן ריצה
מהכספת (השם ב-secrets.names.huggingface_token) ולא נשמר בשום קובץ. המודלים יורדים פעם אחת למטמון של HuggingFace.

פלט: <out>.speakers.json (קטעי דיבור לפי דובר), ועם --transcript: <transcript>.speakers.json = אותו תמלול
כשלכל מילה ולכל משפט יש שדה "speaker", ושדה "main_speaker" (הדובר שדיבר הכי הרבה = הדובר הראשי).
highlight_candidates.py מוריד ציון לחלון שבו יותר מ-15% מהמילים אינן של הדובר הראשי.

שימוש: python diarize.py lecture.mp4 [--transcript lecture.transcript.fixed.json] [--start S --end E] [--out base]
"""
import os, sys, json, argparse, subprocess, tempfile, time, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FFMPEG, load_json, save_json, BWS, BWS_TOKEN_FILE, secret_name  # noqa: E402

PIPELINE = "pyannote/speaker-diarization-community-1"


def hf_token():
    """קורא את טוקן HuggingFace מהכספת לתוך משתנה. לא מדפיס, לא שומר."""
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    VAULT_KEY = secret_name("huggingface_token")
    env = dict(os.environ, BWS_ACCESS_TOKEN=open(BWS_TOKEN_FILE, encoding="utf-8").read().strip())
    r = subprocess.run([BWS, "secret", "list", "-o", "json"], capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode != 0:
        raise SystemExit("קריאת הכספת נכשלה (bws). ssh/רשת? ראו הסקיל secrets-vault")
    for s in json.loads(r.stdout):
        if s.get("key") == VAULT_KEY:
            return s["value"]
    raise SystemExit(f"הסוד {VAULT_KEY} לא נמצא בכספת")


def main():
    ap = argparse.ArgumentParser(description="הפרדת דוברים לשיעור")
    ap.add_argument("media"); ap.add_argument("--transcript"); ap.add_argument("--out")
    ap.add_argument("--start", type=float, default=None); ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--min-speakers", type=int, default=None); ap.add_argument("--max-speakers", type=int, default=None)
    a = ap.parse_args()
    base = a.out or os.path.splitext(a.media)[0]
    tmp = tempfile.mkdtemp(prefix="diar-"); wav = os.path.join(tmp, "a.wav")
    cmd = [FFMPEG, "-v", "error", "-y"]
    if a.start is not None:
        cmd += ["-ss", f"{a.start:.3f}"]
    cmd += ["-i", a.media]
    if a.end is not None:
        cmd += ["-to", f"{(a.end - (a.start or 0)):.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav]
    subprocess.run(cmd, check=True)
    token = hf_token()
    t0 = time.time()
    import torch
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained(PIPELINE, token=token)
    token = None
    if torch.cuda.is_available():
        pipe.to(torch.device("cuda"))
    kw = {}
    if a.min_speakers: kw["min_speakers"] = a.min_speakers
    if a.max_speakers: kw["max_speakers"] = a.max_speakers
    # pyannote טוען שמע דרך torchcodec, שדורש DLL של ffmpeg משותף שאין במחשב (ה-ffmpeg של winget סטטי).
    # עוקפים: קוראים את ה-WAV בעצמנו ומעבירים טנסור בזיכרון.
    import wave, numpy as np
    wf = wave.open(wav); sr = wf.getframerate()
    audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0; wf.close()
    out = pipe({"waveform": torch.from_numpy(audio).unsqueeze(0), "sample_rate": sr}, **kw)
    ann = getattr(out, "speaker_diarization", out)  # pyannote 4 מחזיר אובייקט עם speaker_diarization; 3 מחזיר Annotation
    off = a.start or 0.0
    turns = [{"start": round(seg.start + off, 2), "end": round(seg.end + off, 2), "speaker": spk}
             for seg, _, spk in ann.itertracks(yield_label=True)]
    shutil.rmtree(tmp, ignore_errors=True)
    tot = {}
    for t in turns:
        tot[t["speaker"]] = tot.get(t["speaker"], 0) + (t["end"] - t["start"])
    main_spk = max(tot, key=tot.get) if tot else None
    res = {"source": a.media, "pipeline": PIPELINE, "device": "cuda" if torch.cuda.is_available() else "cpu",
           "seconds": round(time.time() - t0), "range": [a.start, a.end], "main_speaker": main_spk,
           "speaker_seconds": {k: round(v) for k, v in tot.items()}, "turns": turns}
    save_json(res, base + ".speakers.json")
    print(f"הפרדת דוברים: {len(tot)} דוברים, {len(turns)} קטעי דיבור, {res['seconds']} שניות על {res['device']} → {base}.speakers.json")
    for k, v in sorted(tot.items(), key=lambda x: -x[1]):
        print(f"  {k}: {v:.0f} שניות" + ("  (ראשי)" if k == main_spk else ""))

    if a.transcript:
        tr = load_json(a.transcript)

        def who(s, e):
            best, bl = None, 0.0
            for t in turns:
                ov = min(e, t["end"]) - max(s, t["start"])
                if ov > bl:
                    best, bl = t["speaker"], ov
            return best

        for w in tr.get("words", []):
            w["speaker"] = who(w["start"], w["end"])
        for sg in tr.get("segments", []):
            ws = [w for w in tr.get("words", []) if w["start"] >= sg["start"] - 0.01 and w["end"] <= sg["end"] + 0.01]
            cnt = {}
            for w in ws:
                cnt[w.get("speaker")] = cnt.get(w.get("speaker"), 0) + 1
            sg["speaker"] = max(cnt, key=cnt.get) if cnt else who(sg["start"], sg["end"])
        tr["main_speaker"] = main_spk
        outp = a.transcript.replace(".json", ".speakers.json")
        save_json(tr, outp)
        other = sum(1 for sg in tr["segments"] if sg.get("speaker") not in (main_spk, None))
        print(f"תמלול מתויג: {outp} ({other} משפטים של דוברים אחרים מתוך {len(tr['segments'])})")
        with open(outp.replace(".json", ".txt"), "w", encoding="utf-8") as f:
            for sg in tr["segments"]:
                tag = "" if sg.get("speaker") == main_spk else f" [{sg.get('speaker') or '?'}]"
                f.write(f"[{int(sg['start'])//60:02d}:{int(sg['start'])%60:02d}]{tag} {sg['text']}\n")


if __name__ == "__main__":
    main()
