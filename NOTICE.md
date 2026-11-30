# קרדיטים ורכיבים של צד שלישי

הקוד והתיעוד המקוריים בריפו הזה ברישיון MIT (ראו `LICENSE`). הרכיבים והמקורות הבאים נשארים ברישיון שלהם.

## מצורף בריפו כמו שהוא

| רכיב | איפה | מקור | רישיון |
|---|---|---|---|
| פונטים עבריים (27 קבצים) | `fonts/`, `skills/video-pipeline/radio-template/fonts/` | Google Fonts ומעצבי הפונטים; הפירוט לכל משפחה ב-`fonts/LICENSES.md` | SIL Open Font License 1.1 |
| מודל זיהוי הפנים YuNet (`face_detection_yunet_2023mar.onnx`) | `skills/video-pipeline/scripts/` | OpenCV Zoo, github.com/opencv/opencv_zoo | MIT |

## מצורף בריפו (מותאם)

קבצים שהועתקו מפרויקט אחר והותאמו. הם לא נכתבו כאן מחדש.

| קובץ אצלנו | קובץ המקור | מקור | רישיון |
|---|---|---|---|
| `skills/video-pipeline/scripts/hebrew_docx_template.py` | `src/coherent-transcript-editor/scripts/hebrew_docx_template.py` | github.com/hiyabh/claude-skills | MIT, Copyright (c) 2026 hiyabh |
| `skills/video-pipeline/scripts/transcript_docx.py` | `src/coherent-transcript-editor/scripts/build_docx.py` | github.com/hiyabh/claude-skills | MIT, Copyright (c) 2026 hiyabh |

מה נבדק: הרישיון של הריפו (MIT) ושקובצי המקור קיימים בו בנתיבים האלה. לא נעשתה השוואה שורה-שורה בין העותק שלנו למקור.

נוסח הרישיון של הקבצים האלה:

```
MIT License

Copyright (c) 2026 hiyabh

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### שלושה סקילים מתוך github.com/hiyabh/claude-video-skills

| אצלנו | במקור | מה מצורף |
|---|---|---|
| `skills/event-recap-video/` | `skills/event-recap-video/` | `SKILL.md` וכל תשע התבניות שב-`templates/`: `build_video.py`, `build_collage.py`, `transitions.py`, `build_video_dramatic.py`, `mix_music.py`, `add_watermark.py`, `add_collage_title.py`, `analyze_clips.py`, `organize_folder.py` |
| `skills/epic-video-studio/` | `skills/epic-video-studio/` | `SKILL.md` |
| `skills/universal-downloader/` | `skills/universal-downloader/` | `SKILL.md`, `scripts/download.sh` |

- **רישיון:** במאגר המקור אין קובץ רישיון (כך גם לפי GitHub). ה-README שלו אומר שהסקילים משותפים כפי שהם (as-is) לשימוש חופשי בקהילה שלו. הם מצורפים כאן עם קרדיט מלא, על סמך ההצהרה הזו; לא קיבלנו אישור נפרד מהמחבר. אם אתם המחבר ורוצים שינוי או הסרה, פתחו issue ונטפל מיד. רישיון ה-MIT של הריפו הזה חל על ההתאמות שלנו, ולא מחליף את הזכויות של המחבר במקור.
- **מה נבדק:** שהקבצים קיימים במאגר המקור בנתיבים האלה. לא נעשתה השוואה שורה-שורה.
- **מה הותאם:** הוסרו פרטים מזהים ותאריכים פנימיים, נוספה כותרת מקור בראש כל קובץ, והפניות לסקילים הותאמו לפלאגין. ב-`universal-downloader` אימות התעודות דולק כברירת מחדל, והוסרו הנחיות לעקיפת חסימות.
- המנועים ש-`epic-video-studio` מתזמר (HyperFrames, Manim, Lottie והסקילים שלהם) אינם מצורפים.

הסקיל `skills/video-subtitle-remover/` נכתב כאן. הכלי שהוא מפעיל (github.com/YaoFANGUK/video-subtitle-remover) אינו מצורף: שלב 4 במתקין משכפל אותו מהמקור. לפני שימוש מסחרי בודקים את הרישיון של הכלי ושל המודלים שלו.

## שיטות ורעיונות שמומשו בקוד שלנו

כאן הקוד שלנו, והשיטה או הרעיון של אחרים. המקורות מוזכרים גם בהערות שבראש הסקריפטים.

- **editonny** (סקיל עריכת וידאו, MIT): שיטות המדידה על גל השמע (סף דיבור אדפטיבי, הידוק הפסקות, יישור מילים, מיקס מוזיקה יחסית לקול, בדיקות תוצר, מעקב פנים יציב, שומרי תמלול).
- **claude-skills של hiyabh** (github.com/hiyabh/claude-skills, MIT):
  - `lesson-video`: עיגון ביטוי בתמלול (`anchor.py`), פרקים והגדרות ליוטיוב (`youtube_meta.py`), תמונה ממוזערת, חסימת שמות פרטיים בכתוביות, והרעיון של אפקטי סאונד מסונתזים (`sfx_synth.py` נכתב כאן מאפס).
  - `talking-head-fx`: זום נקודתי לפי מילות מפתח בתמלול (`face_crop.py --zoom-cues`, ניסיוני וכבוי כברירת מחדל).
  - `coherent-transcript-editor`: כללי העריכה הנאמנה של תמלול למסמך.
- **Kinetic Film** (כלי טקסט קינטי; MIT לפי מה שתועד בזמן העבודה): בדיקות התמונה ב-`verify_output.py` (פריים זר, הבזק, קפיאה) נכתבו לפי `audit.py` שלו. כתובת המקור לא תועדה, והרישיון לא אומת מחדש בזמן בניית הריפו.
- **motionmaxxing** מאת Tejas Makwana (github.com/Tejashmakwana/motionmaxxing, Apache-2.0): כללי תנועה שנקראו ונוסחו מחדש ב-`skills/design-language/references/motion.md`. שום קובץ שלו אינו מצורף.
- **מחקר Trial Reels של PJ Ace**: הרעיון של כמה גרסאות פתיחה לאותו רילס (`variants.py`). הקוד נכתב כאן.

## לא מצורף, מותקן מהמקור

המתקין (`install/install.ps1`) והסקיל `studio-setup` מפנים למקור הרשמי של כל אחד:

- ffmpeg, Python, Node.js, yt-dlp, aria2.
- מודל התמלול העברי `ivrit-ai/whisper-large-v3-turbo-ct2` ו-faster-whisper.
- pyannote (הפרדת דוברים; דורש אישור של תנאי המודל בחשבון HuggingFace), Demucs (הפרדת קול), DeepFilterNet ומודלי RNNoise (ניקוי שמע), Real-ESRGAN (הגדלה), video-subtitle-remover (הסרת כתוביות צרובות).
- **MODNet** (הפרדת דובר מרקע): המתקין מוריד את `onnx/model.onnx` מ-huggingface.co/Xenova/modnet. זו המרת ONNX של צד שלישי למודל של ZHKKKe/MODNet. כרטיס המודל שם מצהיר על רישיון Apache-2.0, וכך גם הריפו המקורי (github.com/ZHKKKe/MODNet) לקוד ולמודלים שלו.
- HyperFrames (github.com/heygen-com/hyperframes, Apache-2.0) והסקילים שלו, סקילי GSAP (github.com/greensock/gsap-skills, MIT), סקילי Lottie (LottieFiles/motion-design-skill ו-diffusionstudio/lottie, MIT), וסקילי האנימציה של Emil Kowalski (emilkowalski/skills, MIT). ספריית GSAP עצמה ברישיון של GreenSock שאינו רישיון קוד פתוח רגיל, ולכן אינה מצורפת.
- ארבעה פונטים ברישיון GPL מפרויקט Culmus: ראו `fonts/NOT-INCLUDED.md`.
- **מוזיקה**: לא מצורפת. כל ארגון מביא מוזיקה שמותר לו להשתמש בה, והאחריות לרישיון ולקרדיט (למשל CC BY) עליו.

אם מצאתם כאן רכיב שלכם שלא קיבל קרדיט נכון, פתחו issue ונתקן.
