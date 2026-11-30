# -*- coding: utf-8 -*-
"""סידור חומרי יום צילום לתיקיות נושא / טייק / נפסלו. מעביר (לא מעתיק), לא מוחק כלום.
שימוש: organize.py <תיקיית-הצילום> [--apply]   (בלי --apply: ריצה יבשה). התוכנית: PLAN ב-reels_config.py של הצילום."""
import glob, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shoot_common import load_shoot_config  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
W = sys.argv[1]
DRY = "--apply" not in sys.argv
SRC = os.path.join(W, "הורדה")
DST = os.path.join(W, "טייקים")
TR = os.path.join(W, "תמלולים")

# (נושא, תיקיית טייק, קליפ מצלמה 1, קליפ מצלמה 2, הערה): מ-reels_config.py של הצילום
_C = load_shoot_config()
PLAN = _C.PLAN

def files_for(clip, cam):
    if not clip:
        return []
    return sorted(glob.glob(os.path.join(SRC, cam, clip + "*")))


moved = 0
notes = {}
for topic, take, c1, c2, note in PLAN:
    d = os.path.join(DST, topic, *take.split("/")) if take else os.path.join(DST, topic)
    fl = files_for(c1, "מצלמה 1") + files_for(c2, "מצלמה 2")
    assert fl, (topic, take)
    tx = os.path.join(TR, f"{c1}.transcript.txt") if c1 else None
    if not DRY:
        os.makedirs(d, exist_ok=True)
        for f in fl:
            shutil.move(f, os.path.join(d, os.path.basename(f)))
        if tx and os.path.exists(tx) and os.path.getsize(tx) > 5:
            shutil.copy2(tx, os.path.join(d, "תמלול-גולמי.txt"))
    moved += len(fl)
    notes.setdefault(topic, []).append((take or "(בשורש)", c1, c2, note))
    print(("יבש: " if DRY else "הועבר: "), topic, "|", take, "|", [os.path.basename(f) for f in fl])

if not DRY:
    for topic, rows in notes.items():
        shoot = getattr(_C, "SHOOT", {})
        lines = [topic, f"{shoot.get('label', 'יום צילום')} {shoot.get('date', '')}. {shoot.get('cameras_note', '')}".strip(), ""]
        for take, c1, c2, note in rows:
            lines.append(f"{take}: מצלמה 1 {c1 or 'אין'} | מצלמה 2 {c2 or 'אין'}")
            if note:
                lines.append(f"   {note}")
        with open(os.path.join(DST, topic, "קרא-אותי.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    with open(os.path.join(DST, "מפת-טייקים.json"), "w", encoding="utf-8") as f:
        json.dump([dict(topic=t, take=k, cam1=a, cam2=b, note=n) for t, k, a, b, n in PLAN], f, ensure_ascii=False, indent=1)

left = [p for p in glob.glob(os.path.join(SRC, "מצלמה *", "*"))]
print("קבצים שטופלו:", moved, "| נשארו בתיקיית ההורדה:", len(left) if not DRY else "(ריצה יבשה)")
