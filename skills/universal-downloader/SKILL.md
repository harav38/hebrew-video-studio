---
name: universal-downloader
description: Download content you are allowed to download from the web - videos (YouTube, Vimeo and 1000+ sites via yt-dlp), audio, image galleries (gallery-dl), single files (curl), playlists, subtitles and live streams. Use when the user says "הורד", "תוריד", "download this", "save this video", "get this file", pastes a video URL, asks to save audio/mp3, download a playlist, grab subtitles, or fetch a file from the web. Covers format selection (720p default, mp4, mp3), safe Windows filenames, download archive, and output organization. Only for content the user owns or has permission to download.
---

# Universal Downloader

Download video, audio, images, files, playlists and subtitles - for content the user owns or has permission to use.

> מקור: הסקיל מבוסס על `universal-downloader` מתוך github.com/hiyabh/claude-video-skills, ומצורף כאן בהתאמה, עם קרדיט מלא (פירוט ב-NOTICE.md) (ראו `NOTICE.md` בשורש הפלאגין).

## לפני שמורידים (חובה)

- **רק תוכן שיש רשות להוריד:** תוכן של המשתמש או של הארגון, תוכן ברישיון פתוח, או תוכן שבעל הזכויות התיר. בספק, שואלים את המשתמש לפני ההורדה. חומר של גוף אחר שנכנס לעריכה: רק ברשות בעל הזכויות ועם קרדיט (ראו `hebrew-video-studio:reel-maker`).
- **לא עוקפים הגנות.** תוכן למנויים בלבד, תוכן חסום לאזור, תוכן בתשלום או אתר שחוסם הורדה אוטומטית: מדלגים ומדווחים למשתמש. לא משנים זהות דפדפן כדי לעקוף חסימה, ולא מתעלמים מ-robots.txt.
- **אימות תעודות (TLS) נשאר דולק.** מכבים אותו רק ברשת שמבצעת בדיקת תעבורה ומחליפה תעודות, ורק אחרי שהמשתמש הבין את הסיכון (ראו "כשל תעודה" למטה).
- **תנאי השימוש של האתר** חלים על המשתמש. הסקיל לא מחליף אותם.

## Tool Matrix

| Source | Tool | Install |
|--------|------|---------|
| Video platforms (YouTube, Vimeo and 1000+ sites) | `yt-dlp` | `python -m pip install -U yt-dlp`, then run as `python -m yt_dlp` |
| Audio extraction | `yt-dlp` + `ffmpeg` | `winget install Gyan.FFmpeg` if `ffmpeg -version` fails |
| Image galleries | `gallery-dl` | `python -m pip install gallery-dl` |
| Single files / direct URLs | `curl -L -O` | built into Windows |
| Large files | `aria2c -x 16` | `winget install aria2.aria2` |
| Full website (your own site) | `wget --mirror` | optional |

> **התקנה:** הכלים מותקנים דרך `hebrew-video-studio:studio-setup` (שלבים 1 ו-2 של המתקין): yt-dlp ו-gallery-dl ב-`pip` בפייתון של המערכת, aria2c ב-winget.
> aria2c נוסף ל-PATH של המשתמש ונראה רק בחלון חדש. אם `aria2c` לא נמצא, הנתיב המלא נמצא תחת
> `%LOCALAPPDATA%\Microsoft\WinGet\Packages\aria2.aria2_*\aria2-*\aria2c.exe`.

## Default Output Location

```bash
~/Downloads/web/<category>/<site>/
```

Categories: `video/`, `audio/`, `images/`, `files/`, `playlists/`. Always `mkdir -p` before download.

## Rules (Windows + Claude Code)

### RULE 1: Run yt-dlp as a Python module

`python -m yt_dlp` (installed as a Python module, no exe). In all playbooks below, `yt-dlp` = `python -m yt_dlp`.

### RULE 2: Use `-o` template with a safe filename

Video titles contain characters Windows forbids (`?`, `|`). Always set an explicit template:

```bash
-o "%(title).200B [%(id)s].%(ext)s"
```

`.200B` = byte-length limit (Windows MAX_PATH). The `%(id)s` suffix prevents collisions.

### RULE 3: Prefer merged MP4

```bash
-f "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best" --merge-output-format mp4
```

Falls back gracefully if no MP4 is available. The default is capped at 720p - add `[height<=720]` to each part (RULE 6).

### RULE 4: Don't re-download - use `--download-archive`

```bash
--download-archive ~/Downloads/web/.archive.txt
```

Records downloaded video IDs. Re-running on the same playlist skips items already downloaded.

### RULE 5: Run large downloads in the background

Use `run_in_background: true` when the ETA shown by yt-dlp is over 2 minutes, and check progress in the output file.

### RULE 6: YouTube על Windows

- **חובה ביוטיוב:** `--js-runtimes node --remote-components ejs:github` (+ `--sleep-requests 1` ברשימות ארוכות). בלי זה: "This video is not available" או רק 360p.
- **לא לקבע `player_client`.** רשימה קבועה עבדה פעם אחת ואז החזירה 403 על הכל; ברירת המחדל יציבה יותר.
- סרטוני חברים בלבד (Members-only) לא מורידים: מדלגים ומדווחים כמה דולגו.
- רשימת פלייליסט בלי הורדה: `python -m yt_dlp --flat-playlist -J "<url>"`.
- כפילויות: מזהים לפי מזהה הסרטון (`[id]` בשם הקובץ), לא לפי שם.
- **איכות ברירת מחדל: 720p** (1080 כבד לשליחה ולצפייה בנייד): `-f "bv*[height<=720]+ba/b[height<=720]"`, אלא אם ביקשו אחרת. סרטון לשליחה בוואטסאפ: מתחת ל-50MB ופריים ראשון שאינו שחור.
- הורדות מיוטיוב יוצאות בדרך כלל **AV1 + Opus**. מכשיר ישן (מקרן, טלוויזיה, נגן USB) כותב "לא נתמך": ממירים ל-H.264 + AAC (למשל `-c:v libx264 -profile:v main -level 3.1 -pix_fmt yuv420p -crf 21 -c:a aac -b:a 160k -movflags +faststart`); הפלט גדול בערך פי 1.5. לדיסק FAT32: קובץ בודד מתחת ל-4GB.
- yt-dlp מתעדכן לעיתים קרובות כי האתרים משתנים: `python -m pip install -U yt-dlp` לפני שחוקרים תקלה.

---

## Playbooks

> `yt-dlp` below = `python -m yt_dlp`. For YouTube add `--js-runtimes node --remote-components ejs:github` to every command. Default quality is 720p.

### Playbook 1: Single video

```bash
mkdir -p ~/Downloads/web/video && cd ~/Downloads/web/video
yt-dlp \
  -f "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]" \
  --merge-output-format mp4 \
  -o "%(title).200B [%(id)s].%(ext)s" \
  --download-archive ~/Downloads/web/.archive.txt \
  "<URL>"
```

### Playbook 2: Audio only (MP3)

```bash
mkdir -p ~/Downloads/web/audio && cd ~/Downloads/web/audio
yt-dlp -x --audio-format mp3 --audio-quality 0 \
  -o "%(title).200B [%(id)s].%(ext)s" \
  "<URL>"
```

`-x` = extract audio. `--audio-quality 0` = best bitrate (VBR).

### Playbook 3: Whole playlist / channel

```bash
mkdir -p ~/Downloads/web/playlists && cd ~/Downloads/web/playlists
yt-dlp \
  -o "%(playlist_title)s/%(playlist_index)03d - %(title).150B [%(id)s].%(ext)s" \
  --download-archive ~/Downloads/web/.archive.txt \
  --yes-playlist \
  "<PLAYLIST_URL>"
```

Add `--playlist-items 1-10` to limit the range. Confirm the scope with the user first: a channel can be many GB.

### Playbook 4: Subtitles

```bash
yt-dlp --write-subs --write-auto-subs --sub-langs "he,en.*,iw" \
  --convert-subs srt --skip-download \
  -o "%(title).200B [%(id)s].%(ext)s" \
  "<URL>"
```

Remove `--skip-download` to also download the video. `iw` = legacy Hebrew code on some platforms.

### Playbook 5: Content that needs the user's own login

רק לתוכן שהמשתמש רשאי לגשת אליו בחשבון שלו (למשל סרטון פרטי בערוץ של הארגון).

- העוגיות הן של המשתמש, מהדפדפן שלו, במחשב הזה בלבד. לא מעתיקים קובץ עוגיות ממחשב אחר ולא משתמשים בחשבון של מישהו אחר.
- קובץ עוגיות הוא כמו סיסמה: לא שומרים אותו בתיקייה מסונכרנת או משותפת, לא מדביקים את תוכנו בשיחה, ומוחקים אותו כשמסיימים.
- המשתמש מייצא את הקובץ בעצמו; Claude לא קורא את מאגר הסיסמאות או העוגיות של הדפדפן ביוזמתו.

```bash
yt-dlp --cookies "<path-to-the-user's-own-cookies.txt>" "<URL>"
```

`--cookies-from-browser chrome` נכשל כשהדפדפן פתוח (מסד הנתונים נעול), ולכן עדיף קובץ שהמשתמש ייצא.

### Playbook 6: Live stream recording

```bash
yt-dlp --live-from-start --wait-for-video 30 \
  -o "%(title).200B [%(id)s] %(epoch)d.%(ext)s" \
  "<LIVE_URL>"
```

`--live-from-start` records from the beginning (only on streams that allow it).

### Playbook 7: Direct file URL (PDF, ZIP, MP4 link)

```bash
mkdir -p ~/Downloads/web/files && cd ~/Downloads/web/files
curl -L -O --retry 5 --retry-delay 2 "<URL>"
```

`-L` = follow redirects. `-O` = save with the remote filename.

For files over 500MB with aria2c:
```bash
aria2c -x 16 -s 16 "<URL>"
```
הורדה שנתקעת במחשב עם IPv6 בעייתי: `--disable-ipv6=true`. תיקיית יעד בנתיב באנגלית.

### Playbook 8: Image gallery

```bash
mkdir -p ~/Downloads/web/images && cd ~/Downloads/web/images
gallery-dl "<URL>"
```

לגלריות של המשתמש או של הארגון, או לתוכן ברישיון שמתיר זאת. לא לאיסוף תמונות של אנשים פרטיים מפרופילים.

### Playbook 9: List formats before download

```bash
yt-dlp -F "<URL>"
```

Shows all available resolutions/codecs. Pick with `-f <code>`.

### Playbook 10: Mirror your own site

```bash
wget --mirror --convert-links --page-requisites --no-parent -P ~/Downloads/web/mirror "<URL>"
```

רק לאתר של המשתמש או של הארגון, או באישור בעל האתר. מכבד robots.txt. יכול להגיע להרבה GB: מאשרים היקף עם המשתמש לפני.

---

## Decision Tree

```
URL given
 ├── Video platform
 │   ├── Single item → Playbook 1 (video) or 2 (audio only)
 │   ├── Playlist/channel → Playbook 3
 │   ├── Subtitles → Playbook 4
 │   ├── Needs the user's own login → Playbook 5
 │   └── Live → Playbook 6
 ├── Direct file URL (.pdf .zip .mp4 .mp3 ...)
 │   └── Playbook 7
 ├── Image gallery
 │   └── Playbook 8
 └── The user's own site
     └── Playbook 10
```

When unsure: run Playbook 9 first. If yt-dlp recognizes the URL use Playbooks 1-6, otherwise Playbook 7.

---

## Error Recovery

| Error | Cause | Fix |
|-------|-------|-----|
| `SSL: CERTIFICATE_VERIFY_FAILED` | The network inspects traffic and replaces certificates, or the system clock/certificates are wrong | See "כשל תעודה" below. Do not disable verification by default |
| `Sign in to confirm you're not a bot` | The site blocks automated access | Update yt-dlp and wait before retrying. If the content is the user's own, Playbook 5. Otherwise stop and tell the user |
| `Video unavailable` | Removed, private, or not available in this region | Report to the user. Regional restrictions are not bypassed |
| `Private video` | Needs the owner's login | Playbook 5, only if the user is entitled to it |
| `Requested format not available` | A specific format was requested | Run Playbook 9, pick from the list |
| `ERROR: unable to rename file` / `Filename too long` | Long Windows path | Shorten the `-o` template: `.200B` → `.100B` |
| `HTTP Error 403` on a direct file | The server refuses automated download | Download in the browser, or ask the owner for a direct link |
| Download stalls | Segment retry | yt-dlp retries by itself. Stuck over a minute: stop and re-run (the archive keeps progress) |

### כשל תעודה

1. קודם בודקים את הסיבה: שעון המחשב, עדכון של Windows ושל `certifi` (`python -m pip install -U certifi`).
2. אם המחשב נמצא ברשת שמבצעת בדיקת תעבורה (חסימת תוכן או אנטי-וירוס שמחליף תעודות), הפתרון הנכון הוא להוסיף את תעודת השורש של הרשת למאגר האמון של המחשב.
3. רק אם זה לא אפשרי, ורק אחרי שהמשתמש אישר שהוא מבין את הסיכון, מוסיפים לאותה הרצה `--no-check-certificates` (yt-dlp), `--insecure` (curl) או `--check-certificate=false` (aria2c). בלי אימות תעודה אי אפשר לדעת שהקובץ הגיע מהאתר האמיתי, ולכן לא מריצים ולא מתקינים קובץ שירד כך.
4. בסקריפטים של הצינור זה נשלט במפתח `downloads.insecure_ssl` בקובץ ההגדרות (כבוי כברירת מחדל). בסקריפט העזר שכאן: משתנה הסביבה `HVS_INSECURE_SSL=1`.

---

## Post-Download

1. Report the final file path
2. Show the file size (`ls -lh`)
3. For video: mention resolution/codec if non-default
4. For playlists: count items downloaded vs skipped

## הערות לעבודה בתוך הפלאגין
- סקריפט עזר: `${CLAUDE_SKILL_DIR}/scripts/download.sh <URL> [video|audio|playlist|subs|file|images]`. הוא קורא ל-`python -m yt_dlp`, בלי הדגלים של יוטיוב שב-RULE 6; ליוטיוב משתמשים בפקודות שב-Playbooks.
- הקלטה ארוכה לעריכה: `lecture_prepare.py` של `hebrew-video-studio:video-pipeline` מוריד בעצמו, ובאיכות מלאה. ברירת המחדל של 720p כאן היא לצפייה ולשליחה; לחומר גלם לעריכה מבקשים את האיכות הגבוהה ביותר.
- חומר מצלם שנשלח בשירות העברת קבצים: מורידים בכלי הרשמי של השירות או בדפדפן, ומאמתים גודל או סכום ביקורת של כל קובץ (ראו `hebrew-video-studio:shoot-day-reel`). הורדה ישירה מדרייב נחסמת אחרי כ-50GB ומחזירה קובץ HTML קטן במקום הווידאו.
- מוזיקה: רק כשהרישיון שלה ידוע ומתיר את השימוש, עם קרדיט כשנדרש.
