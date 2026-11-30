# מפתחות קובץ ההגדרות של סטודיו הווידאו

הקובץ: `%USERPROFILE%\.claude\video-config\config.json` (או הנתיב שבמשתנה הסביבה `VIDEO_CONFIG`). השלד: `install\config.template.json` בשורש הפלאגין; שלב 8 במתקין יוצר ממנו את הקובץ, ולא דורס קובץ קיים.
הקובץ יושב מחוץ לפלאגין, ולכן עדכון גרסה של הפלאגין לא נוגע בו. כשגרסה חדשה מוסיפה מפתח, מוסיפים אותו ידנית לפי הטבלאות כאן (מפתח חסר = ברירת המחדל שבקוד).
הקוד שקורא אותו: `skills\video-pipeline\scripts\common.py` (הפונקציה `cfg("a.b.c", ברירת-מחדל)`). סקריפטי ה-PowerShell של יום הצילום קוראים אותו ישירות.

- **חובה** = בלי ערך הסקריפט נעצר עם הודעה בעברית שאומרת איזה מפתח חסר.
- **חובה לאפיק** = נדרש רק כשמריצים את האפיק או הסקריפט שבעמודה "מי משתמש".
- ערך ריק (`""`, `[]`) = ברירת המחדל שבעמודה "ברירת מחדל".
- `common.py` נטען בכל סקריפט של הצינור, ולכן המפתחות שמסומנים "כל הסקריפטים" נדרשים לכל הרצה, גם לכלי ידני כמו `captions.py`.
- אין בקובץ שום סוד. תחת `secrets.names` כותבים רק **את השם** של כל סוד בכספת.

## site - מי אנחנו

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `site.name` | שם הארגון, כפי שייכתב בפרומפטים לקלוד ("אתה עורך הווידאו של ...") | כל הסקריפטים (נטען ב-common); select_highlights, reels_learn, transcribe_request | חובה | - |
| `site.speaker_name` | שם הדובר המלא עם התואר | כל הסקריפטים; claude_fix, halacha_auto, select_highlights, write_bio, reel_fix, reels_learn, asr_common, radio_reel (שורת השם), lecture_auto (שם תיקייה) | חובה | - |
| `site.speaker_short` | הכינוי הקצר של הדובר בתוך משפט ("שיעור של ...", "הרשתות של ...") | select_highlights, write_bio, lecture_auto, transcribe_request | לא | `speaker_name` |
| `site.speaker_title` | תפקיד הדובר בשורה אחת, נכנס לפרומפט של הביו | write_bio | לא | ריק |
| `site.speaker_name_words_en` | שם הדובר באנגלית, מילה-מילה. מילים שלא נכנסות לשם תיקיית העבודה של שיעור מיוטיוב | lecture_auto | לא | ריק |
| `site.task_prefix` | הקידומת של שמות המשימות המתוזמנות (`<prefix>-DailyClipAuto` וכו') | install.ps1, common (`task_name`) | לא | `Video` |

## paths - תיקיות וכלים

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `paths.drive_root` | התיקייה של מערכת הוידאו בכונן של Google Drive Desktop | כל הסקריפטים; deliver, cleanup_work, halacha_auto, lecture_auto, lecture_prepare, transcribe_inbox | חובה | בשלד: `G:\האחסון שלי\עריכות וידאו` |
| `paths.project_dir` | תיקיית הפרויקט המקומית (עבודה + פונטים) | כל הסקריפטים | חובה (המתקין ממלא) | - |
| `paths.work_root` | תיקיות העבודה של הסרטונים | כל האפיקים | לא | `<project_dir>\work` |
| `paths.fonts_dir` | הפונטים לכתוביות ולכותרות | captions, render, endcard, thumbnail, title_card, כלי יום הצילום | לא | `<project_dir>\fonts` |
| `paths.tools_dir` | כלי ההרצה החיצוניים: `claude-cli\claude.exe`, `hyperframes\...`, `deepfilter\deep-filter.exe`, `realesrgan\...`, `models\rnnoise\*.rnnn`, `models\modnet\modnet.onnx` | common (`claude_cli`, `tool_path`), audio_clean, upscale, radio_reel, title_auto, מנוע השכבות (puppeteer-core מתוך `hyperframes\node_modules`) | לא | `C:\video-tools` |
| `paths.state_dir` | קובצי מצב, לוגים ונעילות של האפיקים (מחוץ לדרייב) | halacha_auto, lecture_auto, reels_learn, transcribe_group, transcribe_inbox, radio_reel, install.ps1 (לוגים של המשימות) | לא | `%USERPROFILE%\.claude\state` |
| `paths.ascii_work_dir` | תיקיית עבודה בנתיב בלי עברית (כלים שנופלים על נתיב עברי) | shoot_common | לא | `%USERPROFILE%\video-work` (בשלד: `C:\dev\video-work`) |
| `paths.skills_dir` | תיקיית הסקילים של הפלאגין. בדרך כלל משאירים ריק | radio_reel | לא | נגזר ממיקום הסקריפט (תיקיית `skills` של הפלאגין) |
| `paths.claude_work_dir` | תיקייה ריקה שממנה מריצים `claude -p` (בלי CLAUDE.md ובלי הוקים) | claude_fix, halacha_auto, select_highlights, write_bio, reel_fix, reels_learn, transcribe_request | לא | `<state_dir>\claude-empty-dir` |
| `paths.pyannote_python` | הפייתון של הסביבה עם torch CUDA (הפרדת דוברים, הפרדת קול). כשהקובץ לא קיים: הפייתון הרגיל | lecture_prepare, transcribe_request, separate_vocals | לא | `C:\dev\pyannote-venv\Scripts\python.exe` |
| `paths.drivefs_account_dir` | תיקיית החשבון של Google Drive Desktop (בה `metadata_sqlite_db`), לקבלת מזהה דרייב של קובץ שהועלה | deliver | רק כשיש יותר מחשבון דרייב אחד במחשב | מזוהה לבד כשיש חשבון אחד |
| `paths.lessons_shared_copy` | נתיב מלא לעותק משותף של קובץ לקחי התמלול (לצוות או למתפעל) | learn_fixes | לא | ריק = בלי עותק |
| `paths.modnet_model` | נתיב מלא לקובץ המודל MODNet (מסכת אדם, לכותרת שמאחורי הדובר). שלב 12 במתקין מוריד אותו | title_auto (מצב `behind`, כבוי כברירת מחדל) | לא | `<tools_dir>\models\modnet\modnet.onnx` |

## drive_folders / drive_ids - תיקיות האפיקים בדרייב

השמות של תיקיות האפיקים בתוך `paths.drive_root`, ומזהי הדרייב שלהן (המחרוזת שאחרי `/folders/` בקישור לתיקייה).
בתוך כל תיקיית אפיק: `1-מקור`, `3-מוכן` (וכו', לפי מסמכי הסקילים).

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `drive_folders.daily_clip` | תיקיית אפיק הסרטון היומי | halacha_auto | לא | `הלכה יומית` |
| `drive_folders.reel` | תיקיית הרילסים הידניים | deliver | לא | `רילס` |
| `drive_folders.long_recordings` | תיקיית ההקלטות הארוכות (רילסים מתוך שיעור) | lecture_auto, lecture_prepare | לא | `שיעורים` |
| `drive_folders.events` | תיקיית האירועים | deliver | לא | `אירועים` |
| `drive_folders.shoot_day` | תיקיית יום הצילום | shoot_common (`3-מוכן`) | לא | `יום צילום` |
| `drive_folders.transcribe_inbox` | תיקיית "שליחה לתמלול" (בתוכה `1-נכנס`, `בדיקה`, `2-טופל`) | transcribe_inbox | לא | `שליחה לתמלול` |
| `drive_folders.music` | תיקיית המוזיקה (בתוכה `רגוע`, `מרומם`, `שמח`) | produce_reels, variants, reel_fix, radio_reel, yt_reel | לא | `מוזיקה` |
| `drive_ids.root` | מזהה הדרייב של `paths.drive_root` | deliver (`--format` עם שם תיקיית השורש) | לא | ריק |
| `drive_ids.daily_clip` ... `drive_ids.music` | מזהה הדרייב של כל תיקיית אפיק (אותם שמות כמו ב-`drive_folders`) | deliver: מאתר את הקובץ שהועלה ומחזיר קישור | חובה ל-deliver של אותו פורמט | ריק = deliver נעצר עם הסבר |

## whatsapp - קבוצות וסשנים (WAHA)

החיבור נעשה דרך API לא רשמי של וואטסאפ (שרת WAHA שהארגון מפעיל). השימוש כפוף לתנאי השימוש של וואטסאפ ועל אחריות הארגון. קבוצה שהאפיקים מקשיבים לה חייבת להיות סגורה לצוות: תגובה או 👍 בה יכולים לאשר פרסום ולהכניס טקסט לקובצי הכללים.

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `whatsapp.waha_base_url` | כתובת שרת ה-WAHA (בלי `/api`) | send_to_group, transcribe_group, transcribe_inbox, reels_learn, yt_group, send_to_group.ps1, send_url.ps1 | חובה לשליחה וקריאה מהמחשב | - |
| `whatsapp.session_send` | שם סשן השליחה | send_to_group, yt_group, סקריפטי ה-ps1 | חובה לשליחה | - |
| `whatsapp.session_read` | שם סשן הקריאה (שומר את הודעות הקבוצות) | transcribe_group, transcribe_inbox, reels_learn (ריק = בלי קריאת הקבוצה), yt_group | חובה לאפיק התמלול | - |
| `whatsapp.groups.daily_clip_upload` | הקבוצה של אפיק הסרטון היומי (הצד של השרת שולח אליה; המחשב לא) | תיעוד בלבד, לא נקרא בקוד | לא | - |
| `whatsapp.groups.reels_upload` | קבוצת ההעלאה של הרילסים (`...@g.us`) | send_to_group, reels_learn, yt_group, סקריפטי ה-ps1 | חובה לאפיקים האלה | - |
| `whatsapp.groups.transcribe` | קבוצת "שליחה לתמלול" | transcribe_group, transcribe_inbox (שולח רק לקבוצה הזו) | חובה לאפיק התמלול | - |
| `whatsapp.forbidden_groups` | קבוצות שאסור לשלוח אליהן מהמחשב: `{"<chatId>": "<למה>"}` (למשל קבוצה שכל מה שנשלח אליה מופץ הלאה) | send_to_group | מומלץ | `{}` |
| `whatsapp.ignore_senders` | מספרים או מזהים של הבוט ושל סשני המערכת, שההודעות שלהם לא נספרות כ"מה הצוות כתב" | reels_learn | לא | `[]` |

## n8n - וובהוקים בצד השרת

צד השרת (הוורקפלואוז שמקבלים את הוובהוקים, שולחים לקבוצה ומפרסמים) לא כלול בפלאגין. המפתחות כאן רק מחברים את המחשב לשרת שכבר קיים אצלכם; בלעדיו עובדים ידנית בסשן, והאפיקים האוטומטיים נשארים כבויים.

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `n8n.base_url` | כתובת ה-n8n (לתיעוד) | לא נקרא בקוד | לא | - |
| `n8n.webhooks.daily_clip_ready` | הוובהוק של "תוצר מוכן" באפיק היומי. תור התיקונים נגזר ממנו (`/fix-queue`) | halacha_auto | חובה ל-DailyClipAuto, אלא אם הכתובת שמורה בכספת (`secrets.names.daily_clip_webhook_url`) | - |
| `n8n.webhooks.daily_clip_status` | וובהוק הודעות הסטטוס לקבוצה של האפיק היומי | halacha_auto | לא (בלעדיו אין הודעות סטטוס) | - |
| `n8n.webhooks.reels_ready` | הוובהוק של הרילסים (רילס מוכן, הודעת סיום, הודעות מערכת, סיכום למידה) | lecture_auto, reels_learn | חובה ל-LectureAuto ו-ReelsLearn, אלא אם בכספת או בקובץ המקומי | - |
| `n8n.webhooks.reels_queue` | תור הבקשות מהקבוצה (תיקון לרילס, קישור יוטיוב, הערות) | lecture_auto, reels_learn | לא | `queue_url` בקובץ המקומי |
| `n8n.webhooks.system_message` | שמור לשימוש עתידי | לא נקרא בקוד | לא | - |
| `n8n.headers.daily_clip` | שם כותרת ה-HTTP שבה נשלח מפתח הוובהוק של האפיק היומי. חייב להתאים לוורקפלואו. השם היסטורי (כמו שם הקובץ `halacha_auto.py`): זה אפיק הסרטון היומי | halacha_auto | לא | `X-Halacha-Key` |
| `n8n.headers.reels` | אותו דבר לוובהוק הרילסים | lecture_auto | לא | `X-Reels-Key` |

## server - שרת קבצים ציבורי

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `server.ssh_alias` | שם ה-Host ב-`~\.ssh\config` של שרת הקבצים | halacha_auto (scp + דופק) | חובה ל-DailyClipAuto | - |
| `server.files_dir` | התיקייה בשרת שאליה עולים הסרטון המלא והתצוגה (בתוכה `preview\`) | halacha_auto | חובה ל-DailyClipAuto | - |
| `server.public_files_base_url` | הכתובת הציבורית של אותה תיקייה | halacha_auto (הקישורים ב-payload), send_url.ps1 (תיעוד) | חובה ל-DailyClipAuto | - |

## downloads

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `downloads.insecure_ssl` | `true` = yt-dlp רץ עם `--no-check-certificates` (בלי אימות תעודה). רק ברשת שמבצעת בדיקת תעבורה ומחליפה תעודות, ורק אם מבינים את הסיכון | lecture_auto, lecture_prepare, transcribe_request | לא | `false` |

## youtube

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `youtube.channel_id` | מזהה ערוץ היוטיוב של הדובר (`UC...`). סרטון חדש בערוץ = הקלטה חדשה לאפיק הרילסים | lecture_auto | לא | ריק = רק מתיקיית הדרייב |
| `youtube.channel_url` | לתיעוד | לא נקרא בקוד | לא | - |

## asr / claude / content - התמלול והפרומפטים

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `asr.model` | מודל התמלול | common (`ASR_MODEL`) | לא | `ivrit-ai/whisper-large-v3-turbo-ct2` |
| `asr.base_prompt` | משפט הפתיחה למנוע התמלול: מי מדבר ועל מה | asr_common | לא | `דברים של <speaker_name>.` |
| `asr.vocab_extra` | מילים וצירופים שחוזרים אצל הדובר (שמות, מונחים), נוספים לאוצר המילים | asr_common | לא | `[]` (נשאר אוצר מילים תורני כללי) |
| `claude.model` | המודל לתיקון התמלול וליישור תיקונים באפיק היומי | halacha_auto | לא | `opus` |
| `content.daily_clip_desc` | איך מתארים לקלוד את הסרטון היומי ("שיעור הלכה קצר", "דברי פתיחה קצרים") | claude_fix, halacha_auto | לא | `סרטון יומי קצר` |
| `content.long_desc` | איך מתארים לקלוד הקלטה ארוכה ("שיעור תורה ארוך", "נאום") | claude_fix | לא | `הקלטה ארוכה` |
| `content.long_context` | הקשר להקלטה ארוכה (איפה, מי עוד מדבר) | claude_fix | לא | `נאום, שיעור, ראיון או תוכנית רדיו עם מגיש; לפעמים שאלות מהקהל` |
| `content.figures_extra` | דמויות קרובות לדובר שהזכרתן מעלה ציון של קטע (משפחה, רבותיו) | highlight_candidates | לא | `[]` |
| `content.hot_terms` | מילים שמסמנות נושא אקטואלי ומעלות ציון של קטע. כל ארגון ממלא את שלו | highlight_candidates | לא | רשימה ניטרלית קצרה שבקוד (אקטואליה, חדשות, השבוע וכדומה) |
| `content.sensitive_policy` | משפט אחד שנכנס להוראה של הבודק השני: איך הארגון נוהג בתוכן אקטואלי או פוליטי חד (מה נפסל, מה מקוצר, מה עובר). **החלטה של בעל המערכת בכל ארגון**; אפשר גם לכתוב אותה ככלל ב-`highlight-lessons.txt` | select_highlights | לא | הכלי לא קובע עמדה: לא פוסל ולא מקצר בגלל זה לבד, ורושם הערה כדי שהצוות יחליט |
| `content.refine_phrase` | המשפט שמופיע בהודעת הסיום לקבוצה, לפתיחת סשן שיפור | lecture_auto | לא | `בוא נשפר את הרילסים` |

## daily_clip - האפיק היומי

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `daily_clip.live_from_date` | `YYYY-MM-DD`: תאריך העלייה לאוויר. סרטון מתאריך מוקדם יותר נשלח כבדיקה גם עם `--live` | halacha_auto | לא | ריק = בלי הגבלה |
| `daily_clip.fix_queue` | האם למשוך תיקונים מהקבוצה (דורש תור תיקונים בצד השרת) | halacha_auto | לא | `true` |
| `daily_clip.flood_max_per_day` | בלם הצפה: כמה סרטונים לאותו תאריך נערכים לבד. מעל המספר הזה, סרטון בלי כותרת לא נערך ויוצאת הודעה אחת לקבוצה | halacha_auto | לא | `2` |

## radio - רילס מתוך תוכנית רדיו

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `radio.photo` | תמונת הדובר לרילס הרדיו | radio_reel (`--photo` גובר) | חובה לרילס רדיו | - |
| `radio.logo` | לוגו התחנה או הערוץ (png/svg/jpg) | radio_reel (`--logo` גובר) | לא | ריק = בלי לוגו |
| `radio.station` | שם התחנה בשורה העליונה | radio_reel | לא | ריק |
| `radio.program` | שם תוכנית ברירת מחדל | radio_reel | לא | ריק |
| `radio.programs` | שמות התוכניות של הדובר: מזהים שיעור כרדיו לפי הכותרת, ונכתבים בשורה העליונה | lecture_auto | לא | `[]` |
| `radio.title_markers` | מילים נוספות בכותרת שמסמנות שידור (גם באנגלית) | lecture_auto | לא | `[]` (תמיד נבדקים: בהגשת, בהנחיית, רדיו, Hosted by) |
| `radio.live_text` | התג "מתוך השידור" | radio_reel | לא | `מתוך השידור` |
| `radio.footer_name` | השם בשורה התחתונה | radio_reel | לא | `site.speaker_name` |
| `radio.footer_right` | הטקסט בצד ימין של השורה התחתונה (למשל תדרים) | lecture_auto, radio_reel | לא | ריק |
| `radio.extract_audio_script` | נתיב מלא לסקריפט `extract-audio-data.py` (נתוני גל הקול לרילס הרדיו). הוא מגיע עם סקיל חיצוני ולא מצורף לפלאגין | radio_reel | לא | מחפש ב-`<skills_dir>\gsap\scripts` ואז ב-`%USERPROFILE%\.claude\skills\gsap\scripts`. לא נמצא = בלי גל קול (לא נבדק עם הגרסה הנוכחית של הסקילים החיצוניים) |

## shabbat

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `shabbat.geonameid` | מזהה העיר ב-Hebcal לזמני כניסת ויציאת שבת וחג (שער השבת של האפיקים) | lecture_auto (וגם transcribe_inbox, transcribe_group, reels_learn דרכו) | לא | `281184` (ירושלים) |

## shoot_day - כלי יום הצילום

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `shoot_day.work_dir` | תיקיית הצילום (בתוכה `הורדה\`, `טייקים\`, `תמלולים\`, `פריימים\`, ו-`reels_config.py`). אפשר גם משתנה הסביבה `SHOOT_DAY_DIR` | shoot_common וכל כלי יום הצילום | חובה לכלי יום הצילום | - |
| `shoot_day.render_dir` | תיקיית עבודה לרינדור בנתיב ASCII | yt_reel, yt_group, yt_group_text | לא | `<ascii_work_dir>\shoot-day` |
| `shoot_day.lut_dir` | איפה `cam1.cube` ו-`cam2.cube` (נוצרים ב-make_lut.py) | yt_reel | לא | `render_dir` |
| `shoot_day.out_dir` | לאן נמסרים הסרטונים והדוח במחשב | yt_reel, build_report, font_sample | לא | `<work_dir>\תוצרים` |
| `shoot_day.reels_config` | נתיב לקובץ ההגדרות של הצילום (אם לא בתיקיית הצילום). אפשר גם `SHOOT_CONFIG` | shoot_common | לא | `<work_dir>\reels_config.py` |
| `shoot_day.label` | איך קוראים לצילום בביו ובדוח | yt_group_text | לא | `יום צילום` |
| `shoot_day.send_max_mb` | גודל היעד (MB) של עותק השליחה לקבוצה. שרת ההודעות דוחה גוף בקשה גדול מדי | yt_reel (שלב `send`) | לא | `58` |

## captions - כרטיס השאלה

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `captions.question_label` | התווית הקטנה בראש כרטיס השאלה (`--question`, כבוי כברירת מחדל). `--question-label` גובר | captions | לא | `שאלה` |
| `captions.question_accent` | צבע הרקע של התווית, `RRGGBB`. `--question-accent` גובר | captions | לא | `E6E1D6` |

## overlay - מנוע שכבות הגרפיקה

נדרש רק כשהזיהוי האוטומטי לא מוצא את הכלים. משתני הסביבה `HVS_NODE`, `HVS_CHROME`, `HVS_PUPPETEER` גוברים על ההגדרות.

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `overlay.node_exe` | נתיב ל-`node.exe` | overlay-engine | לא | `node` מה-PATH |
| `overlay.chrome_exe` | קובץ ההרצה של Chrome (עדיף chrome-headless-shell) | overlay-engine | לא | ה-chrome-headless-shell שבמטמון של HyperFrames (`%USERPROFILE%\.cache\hyperframes\chrome`) |
| `overlay.puppeteer_dir` | תיקיית החבילה `puppeteer-core` | overlay-engine | לא | `<tools_dir>\hyperframes\node_modules\puppeteer-core` |

## secrets - איפה הסודות (רק שמות)

מה נכתב לדיסק בפועל: האפיקים שומרים בזמן ריצה עותק מקומי של כתובות ומפתחות הוובהוק בתוך `secrets.local_cache_dir`, כדי לעבוד גם כשהכספת לא זמינה. התיקייה חייבת להיות מחוץ לכל סנכרון וגיבוי משותף. סקריפטי השליחה קוראים מהכספת את רשימת הסודות כדי למצוא את המפתח שלהם, ולכן אסימון הגישה צריך להיות מוגבל לפרויקט שמכיל רק את סודות הווידאו.

| מפתח | מה זה | מי משתמש | חובה | ברירת מחדל |
|---|---|---|---|---|
| `secrets.provider` | סוג הכספת (לתיעוד; הקוד עובד עם Bitwarden Secrets Manager דרך `bws`) | לא נקרא בקוד | לא | `bitwarden` |
| `secrets.local_cache_dir` | תיקיית הסודות המקומית (מחוץ לדרייב ולגיט): `bws`, קובץ האסימון, מטמון הסודות של האפיק היומי, קובץ הוובהוק המקומי | common, halacha_auto, lecture_auto, סקריפטי ה-ps1 | לא | `%USERPROFILE%\.claude-secrets` |
| `secrets.bws_exe` | הנתיב ל-`bws.exe` | common, סקריפטי ה-ps1 | לא | `<local_cache_dir>\bws\bws.exe` |
| `secrets.vault_token_file` | שם קובץ אסימון הגישה לכספת בתוך `local_cache_dir` | common, סקריפטי ה-ps1 | לא | `vault-token.txt` |
| `secrets.reels_local_file` | שם קובץ הגיבוי המקומי של וובהוק הרילסים (`{"url","key","queue_url"}`) בתוך `local_cache_dir` | lecture_auto | לא | `reels-webhook.json` |
| `secrets.names.waha_api_key_send` | שם הסוד בכספת: מפתח ה-WAHA של סשן השליחה | send_to_group, yt_group, סקריפטי ה-ps1 | חובה לשליחה | - |
| `secrets.names.waha_api_key_read` | שם הסוד: מפתח ה-WAHA של סשן הקריאה | transcribe_group, transcribe_inbox, reels_learn, yt_group | חובה לאפיק התמלול | - |
| `secrets.names.n8n_webhook_token` | שם הסוד: מפתח כללי לוובהוקים של n8n, כשאין מפתח נפרד לכל אפיק | halacha_auto, lecture_auto | לא (ברירת מחדל לשני הבאים) | - |
| `secrets.names.daily_clip_webhook_key` | שם הסוד: המפתח של וובהוק האפיק היומי | halacha_auto | חובה ל-DailyClipAuto (או `n8n_webhook_token`) | `n8n_webhook_token` |
| `secrets.names.daily_clip_webhook_url` | שם הסוד, אם כתובת הוובהוק של האפיק היומי שמורה בכספת ולא ב-`n8n.webhooks.daily_clip_ready` | halacha_auto | לא | - |
| `secrets.names.daily_clip_status_url` | שם הסוד, אם כתובת וובהוק הסטטוס שמורה בכספת | halacha_auto | לא | - |
| `secrets.names.reels_webhook_key` | שם הסוד: המפתח של וובהוק הרילסים | lecture_auto, reels_learn | חובה ל-LectureAuto (או `n8n_webhook_token`, או הקובץ המקומי) | `n8n_webhook_token` |
| `secrets.names.reels_webhook_url` | שם הסוד, אם כתובת וובהוק הרילסים שמורה בכספת | lecture_auto | לא | - |
| `secrets.names.huggingface_token` | שם הסוד: טוקן HuggingFace להפרדת דוברים (pyannote). אפשר גם משתנה הסביבה `HF_TOKEN`. הטוקן עצמו לא נכתב בשום קובץ, גם לא בשלב 14 של המתקין | diarize | חובה להפרדת דוברים | - |

## קבצים נוספים שאינם בקובץ ההגדרות

- `skills\shoot-day-reel\scripts\reels_config.example.py`: דוגמה לקובץ ההגדרות של צילום אחד (קליפים, חיתוכים, רילסים, תוכנית מיון, נושאים לדוח). מעתיקים לתיקיית הצילום בשם `reels_config.py`.
- `skills\video-pipeline\transcript-lessons.txt`, `highlight-lessons.txt`, `bio-lessons.txt`: קובצי הכללים שנכנסים לפרומפטים. הם תוכן, לא הגדרה, ומתעדכנים מהלמידה.
- `install\tasks.json`: המשימות המתוזמנות (שם יחסי ל-`site.task_prefix`, סקיל וסקריפט, ארגומנטים, תדירות, לוג יחסי ל-`paths.state_dir`, מגבלת זמן). הסקריפט נקרא דרך הקישור הקבוע `%USERPROFILE%\.claude\video-studio`.
