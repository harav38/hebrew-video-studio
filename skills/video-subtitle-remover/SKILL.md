---
name: video-subtitle-remover
description: הסרת כתוביות צרובות (hardcoded) מסרטוני וידאו בלי שיישארו כתמים או עקבות - עם הכלי video-subtitle-remover שמותקן מקומית ב-C:\dev ורץ על GPU של NVIDIA. הפעל את הסקיל הזה בכל פעם שמבקשים להסיר/למחוק/להעלים כתוביות מסרטון, "לנקות את הטקסט מהווידאו", להסיר טקסט צרוב או קפשן שרוף מרילס/סטורי/סרטון, או כשצריך גרסה נקייה של סרטון עם כתוביות כדי לתרגם או למתג מחדש - גם אם לא הוזכר שם הכלי. רלוונטי גם להסרת לוגו/גרפיקה קטנה עם שימור אלמנטים אחרים.
---

# הסרת כתוביות צרובות מווידאו

הסרה נקייה של טקסט צרוב מווידאו בשיטת inpainting מבוסס AI: זיהוי טקסט פר-פריים (PaddleOCR) + שחזור הרקע עם רשת וידאו STTN שמשתמשת בפריימים שכנים. רץ מקומית על ה-GPU. סרטון רילס של ~80 שניות לוקח ~30-40 דקות למעבר (נמדד על RTX 3060 12GB).

> לפני הכל: `nvidia-smi`, ואימות הסביבה למטה. אם משהו נשבר - טבלת המוקשים בסוף, ואז בעל המערכת. הכלי עצמו הוא פרויקט קוד פתוח חיצוני שאינו מצורף לפלאגין: **שלב 4 של המתקין** משכפל אותו ובונה את הסביבה (`${CLAUDE_PLUGIN_ROOT}/install/install.ps1 -Stage 4`, דרך `hebrew-video-studio:studio-setup`; מתוך Claude Desktop מריצים עם `run-outside.ps1`). לפני שימוש מסחרי לבדוק את הרישיון של הפרויקט ושל המודלים שלו.

## ההתקנה (פעם אחת, דורש כרטיס NVIDIA)
שלב 4 של המתקין עושה את כל מה שכתוב כאן. הפירוט הוא לבדיקה ולתיקון ידני.
- הכלי: `C:\dev\video-subtitle-remover` (רפו YaoFANGUK/video-subtitle-remover; נבדק עם קומיט e109b9d; המודלים כלולים ברפו). נתיב באנגלית בלבד.
- סביבת פייתון: `C:\dev\vsr-venv`, נבנית מאפס על **Python 3.10** (נבדק עם 3.10.11; אפשר להתקין ב-winget בהיקף משתמש, בלי PATH, כך שברירת המחדל במחשב נשארת הגרסה הרגילה). חבילות, בסדר הזה: `torch==2.5.1+cu121`, `torchvision==0.20.1+cu121` (`--index-url https://download.pytorch.org/whl/cu121`), `paddlepaddle==3.0.0` (CPU; נעילה קשיחה), ואז `pip install -r requirements.txt` של הרפו (paddleocr 3.4.0, numpy 2.2.5, opencv 4.11). כ-6.2GB.
- **לא מעתיקים venv בין מחשבים - תמיד בונים מחדש.** venv מועתק לא עובד: ה-`pyvenv.cfg` שלו מצביע על הפייתון של המחשב המקורי.
- אימות מהיר שהסביבה חיה: `C:\dev\vsr-venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"` → חייב True.
- **בדיקת קצה אחרי התקנה:** סרטון ffmpeg של 5 שניות (720x1280, 125 פריימים, כתובית לבנה עם קו שחור) במצב `sttn-det` אמור לקחת כשתי דקות ולהשאיר 0 פיקסלים של טקסט בתיבה. סרטון **בלי פס אודיו** מדפיס `Audio extraction failed` ו-Traceback ב-run.err - זה לא כשל, הפלט נשמר; עם אודיו זה לא קורה. דוגמה משובצת סינתטית (checkerboard) נמרחת בשחזור - מגבלת inpainting, לא תקלה.

## שלב 1 - מיפוי הטקסט לפני הכל

אל תנחש את מיקום הכתוביות. שני כלים:

1. **תמונת max-composite** - מרכיבים תמונה אחת מהמקסימום הפיקסלי של ~150 פריימים דגומים; כל טקסט לבן שהופיע אי-פעם "נצרב" בה ורואים את כל המיקומים בבת אחת (כולל שורות נדירות, קרדיטים ואלמנטים גרפיים שקל לפספס):

```python
import cv2, numpy as np
cap = cv2.VideoCapture(video); acc = None
n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); step = max(1, n // 150)
i = 0
while True:
    ret = cap.grab()
    if not ret: break
    if i % step == 0:
        ret, f = cap.retrieve()
        if ret: acc = f if acc is None else np.maximum(acc, f)
    i += 1
cv2.imwrite("max_composite.jpg", acc)
```

2. **פריימים בודדים** בכמה נקודות זמן (`ffmpeg -ss T -i in.mp4 -frames:v 1`) כדי לראות את סגנון הטקסט ולמדוד גבולות מדויקים.

מתוך אלה קובעים תיבת אזור `-c YMIN YMAX XMIN XMAX` **עם שוליים נדיבים** (±30-50px): תיבת טקסט שחורגת מהאזור אפילו חלקית - נזרקת כולה ולא נמחקת.

**לזהות עוד בשלב הזה אלמנטים שצריכים להישאר** (קרדיט, לוגו, קו גרפי) - ראה שלב 5. וגם אלמנטים לא-טקסטואליים שצריכים להימחק (קו/צורה) - ה-OCR לא יזהה אותם ויידרש טיפול נפרד.

## שלב 2 - קונפיג (קריטי לאיכות)

הקובץ: `C:\dev\video-subtitle-remover\config\config.json` (הקונפיג של הכלי עצמו, לא קובץ ההגדרות של מערכת הווידאו; נטען יחסית ל-cwd של הרפו).

- `Main.SubtitleAreaDeviationPixel` = **30** (ברירת המחדל 10 משאירה את הילת האותיות כרוח-רפאים על רקעים עם טקסטורה, כמו שיער או בד - זה ההבדל בין "רואים עקבות" ל"נקי")
- `Sttn.ReferenceLength` = 12

**מוקש BOM:** לכתוב את הקובץ אך ורק מפייתון (`json.dump`, utf-8). קובץ עם BOM (כמו ש-PowerShell `Out-File` מייצר) נכשל בטעינה **בשקט** והכלי רץ על ברירות מחדל. לאמת תמיד לפני הרצה:

```powershell
C:\dev\vsr-venv\Scripts\python.exe -c "import sys; sys.path.insert(0, r'C:\dev\video-subtitle-remover'); from backend.config import config; print(config.subtitleAreaDeviationPixel.value)"
```

חייב להדפיס 30. אם מודפס 10 - הקונפיג לא נטען.

## שלב 3 - הרצה

לעבוד על עותק מקומי בסקרצ'פד (לא על הקובץ בתיקיית דרייב מסונכרנת). להריץ **מנותק** - הריצה ארוכה מה-timeout של כלי ה-Shell:

```powershell
Start-Process -FilePath "C:\dev\vsr-venv\Scripts\python.exe" -ArgumentList @(
  "C:\dev\video-subtitle-remover\backend\main.py",
  "-i","<in.mp4>","-o","<out.mp4>",
  "-c","YMIN","YMAX","XMIN","XMAX",
  "--inpaint-mode","sttn-det"
) -WorkingDirectory "C:\dev\video-subtitle-remover" -NoNewWindow -PassThru `
  -RedirectStandardOutput run.log -RedirectStandardError run.err
```

ולעקוב עם Monitor שבודק בלולאה: `Finished|Processing time` בלוג = הצלחה; `Traceback|RuntimeError|CUDA out of memory` ב-err = כשל; היעלמות ה-PID = לבדוק לוגים.

`sttn-det` הוא המצב הנכון כמעט תמיד (מוחק רק איפה שזוהה טקסט). `sttn-auto` מוחק את כל התיבה בכל הפריימים - רק כשחייבים למחוק אלמנט לא-טקסטואלי. האודיו המקורי ממוזג אוטומטית לפלט.

## שלב 4 - בקרת איכות בהגדלה (לא לדלג!)

פלט שנראה מושלם בגודל מלא יכול להסתיר עקבות. לחלץ קרופים של אזור הכתוביות ב-5-6 נקודות זמן ולהסתכל עליהם ב-1:1:

```
ffmpeg -ss T -i out.mp4 -frames:v 1 -vf "crop=1080:460:0:YTOP" -q:v 2 check_T.jpg
```

מה מחפשים: צורות אותיות "מובלטות", תפרים אנכיים על משטחים חלקים (חולצה), כתמים. אם יש - כמעט תמיד הפתרון הוא הגדלת `SubtitleAreaDeviationPixel` והרצה חוזרת על **קובץ המקור** (לא על הפלט - הרצה על פלט צוברת דורות דחיסה).

## שלב 5 - שימור אלמנט שנמחק (קרדיט, לוגו)

כשיש אלמנט שצריך להישאר אבל נמחק יחד עם הטקסט (או שחלקו - קו גרפי - לא זוהה בכלל): מוחקים הכל, ואז מחזירים את האזור מהמקור בחלון הזמן שלו. הפיקסלים חוזרים זהים למקור - אפס עקבות:

```
ffmpeg -i cleaned.mp4 -i original.mp4 -filter_complex \
  "[1:v]crop=W:H:X:Y[c];[0:v][c]overlay=X:Y:enable='between(t,T1,T2)'[v]" \
  -map "[v]" -map 0:a -c:v libx264 -crf 15 -preset medium -pix_fmt yuv420p -c:a copy final.mp4
```

- את חלון הזמן המדויק (T1,T2 כולל פייד) מודדים בסריקת פיקסלים לבהירים בתיבת האלמנט לאורך כל הפריימים (OpenCV, ספירה פר-פריים, טווחים רציפים מעל סף).
- לוודא שהתיבה המשוחזרת לא חופפת אף כתובית באותו חלון - לחלץ פריימים מהחלון עם קו סימון (`drawgrid`) ולבדוק בעין.
- זה גם שלב הקידוד הסופי - crf 15 שומר את האיכות.

## מוקשי תחזוקה (אם משהו נשבר)

| תסמין | סיבה | תיקון |
|---|---|---|
| `SyntaxError: f-string` | הרפו כותב תחביר פייתון 3.12, והסביבה היא 3.10 | לתקן גרשיים מקוננים בשורה שנפלה; `compileall` על backend לאיתור כולם |
| `ConvertPirAttribute2RuntimeAttribute` | paddlepaddle חדש מדי | `pip install paddlepaddle==3.0` (נעילה קשיחה) |
| `OSError: [WinError 127] ... torch\lib\shm.dll` | `libiomp5md.dll` קיים גם ב-`paddle\libs` וגם ב-`torch\lib`; מי שמיובא **שני** נופל. `import paddleocr` לפני `import torch` מפיל את torch | לייבא torch קודם. `backend/main.py` עושה את זה (שורה 2) ו-paddle נטען רק ב-`subtitle_detect` - לכן הכלי עובד. בבדיקות ידניות: `import torch` לפני `import paddleocr` |
| הפלט זהה לריצה קודמת למרות שינוי קונפיג | קונפיג עם BOM נכשל בשקט | שלב 2 |
| טקסט נשאר בקצוות | תיבת `-c` צרה מדי - תיבה חורגת נזרקת כולה | להרחיב שוליים |
| ה-venv לא עולה אחרי העברה ממחשב אחר | `pyvenv.cfg` מצביע על פייתון שלא קיים כאן | לבנות venv מחדש (ראה "ההתקנה") |

## תוצרים

את הקובץ הסופי לשמור בתיקיית הפרויקט הרלוונטית בשם עברי ברור, ולמסור למי שביקש. קבצי ביניים - בסקרצ'פד בלבד.

**אחרי שהקובץ הסופי מוכן:** למסור דרך `deliver.py` של `hebrew-video-studio:video-pipeline` (מעתיק לתיקיית `3-מוכן` בדרייב ומחזיר קישור), ולתת למשתמש את הקישור יחד עם הנתיב המקומי. מסירים כתוביות רק מסרטון שיש רשות להשתמש בו.
