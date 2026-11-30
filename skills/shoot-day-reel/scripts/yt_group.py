# -*- coding: utf-8 -*-
"""yt_group.py - הקשר בין רילסי יום הצילום לקבוצת ההעלאה של הרילסים (whatsapp.groups.reels_upload; סשן השליחה, מפתח מוגבל מהכספת; לא מודפס).
  list                 מדפיס את ההודעות האחרונות בקבוצה (מזהה, מי, תחילת הטקסט)
  send <מפתח> [...]    שולח את group-msg.txt של הרילס כתגובה (ריפליי) על סרטון הרילס, ורושם את מזהה ההודעה ב-group-msgs.json
  fixes                מדפיס תגובות (ריפליי) של הצוות על הודעות התמלול ועל סרטוני הרילסים שעוד לא טופלו
  done <מזהה-הודעה>    מסמן תגובה כטופלה
המיפוי רילס -> מזהה הסרטון בקבוצה נמצא ב-group-msgs.json ("video")."""
import os, sys, json, subprocess, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shoot_common import WORK as ROOT  # noqa: E402
from common import cfg, waha_base, waha_key_name, BWS, BWS_TOKEN_FILE  # noqa: E402

STATE = os.path.join(ROOT, "group-msgs.json")
BASE = waha_base() + "/api"
SESSION = cfg("whatsapp.session_send")   # שולח
READ = cfg("whatsapp.session_read", SESSION)      # קורא (סשן שליחה לא תמיד שומר את הודעות הקבוצה)
CHAT = cfg("whatsapp.groups.reels_upload")


def _key(session=SESSION):
    env = dict(os.environ, BWS_ACCESS_TOKEN=open(BWS_TOKEN_FILE, encoding="utf-8").read().strip())
    out = subprocess.run([BWS, "secret", "list", "-o", "json"], env=env, capture_output=True,
                         text=True, encoding="utf-8").stdout
    for s in json.loads(out):
        if s["key"] == waha_key_name(session):
            return s["value"]
    raise RuntimeError("המפתח של הסשן לא נמצא בכספת")


def _call(method, path, body=None, session=SESSION):
    hdr = {"X-Api-Key": _key(session), "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0", "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdr["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(BASE + path, data=data, headers=hdr, method=method)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8") or "null")


def _mid(m):
    i = m.get("id")
    return i.get("_serialized") if isinstance(i, dict) else i


def messages(limit=150):
    q = urllib.parse.urlencode({"limit": limit, "downloadMedia": "false"})
    return _call("GET", f"/{READ}/chats/{CHAT}/messages?{q}", session=READ)


def load():
    return json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {"video": {}, "text": {}, "lines": {}, "done": []}


def save(st):
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    st = load(); st.setdefault("lines", {})
    if cmd == "list":
        for m in sorted(messages(), key=lambda x: x.get("timestamp", 0)):
            body = (m.get("body") or "").replace("\n", " / ")[:90]
            rt = (m.get("replyTo") or {}).get("id") or ""
            print(_mid(m), "אני" if m.get("fromMe") else (m.get("participant") or m.get("from") or ""), "media" if m.get("hasMedia") else "",
                  ("reply:" + str(rt)[-12:]) if rt else "", "|", body)
    elif cmd == "send":
        for key in [a for a in sys.argv[2:] if not a.startswith("--")]:
            which = "group-lines.txt" if "--lines" in sys.argv else "group-msg.txt"
            text = open(os.path.join(ROOT, key, which), encoding="utf-8").read()
            body = {"session": SESSION, "chatId": CHAT, "text": text}
            if st["video"].get(key):
                body["reply_to"] = st["video"][key]
            r = _call("POST", "/sendText", body)
            st["lines" if "--lines" in sys.argv else "text"][key] = _mid(r) or ""
            save(st)
            print(key, "נשלח", st["text"][key][-14:])
    elif cmd == "fixes":
        mine = {}
        for k, v in list(st["video"].items()) + list(st["text"].items()) + list(st.get("lines", {}).items()):
            if v:
                mine[v] = k; mine[v.split("_")[2] if v.count("_") >= 2 else v] = k
        n = 0
        for m in sorted(messages(), key=lambda x: x.get("timestamp", 0)):
            rt = str((m.get("replyTo") or {}).get("id") or "")
            if m.get("fromMe") or not rt or _mid(m) in st["done"]:
                continue
            key = mine.get(rt) or next((k for i, k in mine.items() if i and (i in rt or rt in i)), None)
            if key:
                n += 1
                print(f"--- {key} | {_mid(m)} | {m.get('participant') or ''}\n{m.get('body') or ''}\n")
        print(f"סך הכל {n} תגובות שלא טופלו")
    elif cmd == "done":
        st["done"] += sys.argv[2:]; save(st)


if __name__ == "__main__":
    main()
