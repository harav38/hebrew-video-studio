<#
  מוודא שהקישור הקבוע (junction) %USERPROFILE%\.claude\video-studio מצביע לשורש הפלאגין הנוכחי.

  למה: הפלאגין מותקן בתיקיית מטמון שהנתיב שלה משתנה בכל עדכון גרסה. משימות מתוזמנות
  וסקריפטים חיצוניים צריכים נתיב אחד קבוע, והקישור הזה הוא הנתיב.

  התנהגות:
    - אין שם כלום                     -> יוצר קישור.
    - יש קישור שמצביע למקום אחר       -> מחליף אותו (גם כשהיעד הישן כבר נמחק).
    - יש קישור שמצביע לשורש הנוכחי    -> לא נוגע.
    - יש שם תיקייה אמיתית או קובץ     -> לא נוגע.
  שקט, מהיר, בלי הרשאות מנהל, ותמיד מסתיים בקוד 0. עובד ב-Windows PowerShell 5.1.

  פרמטרים (לבדיקה ולמתקין):
    -Root      שורש הפלאגין. ברירת מחדל: התיקייה שמעל התיקייה של הסקריפט הזה.
    -LinkPath  הנתיב של הקישור. ברירת מחדל: %USERPROFILE%\.claude\video-studio.
    -Report    מדפיס שורה אחת עם התוצאה (created / updated / ok / skipped-... / error-...).
#>
param(
    [string]$Root = '',
    [string]$LinkPath = '',
    [switch]$Report
)

$result = 'error-unknown'
try {
    $ErrorActionPreference = 'Stop'
    if (-not $Root) { $Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path) }
    if (-not $LinkPath) {
        if (-not $env:USERPROFILE) { throw 'no USERPROFILE' }
        $LinkPath = Join-Path $env:USERPROFILE '.claude\video-studio'
    }
    $Root = [System.IO.Path]::GetFullPath($Root).TrimEnd('\')
    $LinkPath = [System.IO.Path]::GetFullPath($LinkPath).TrimEnd('\')

    if (-not [System.IO.Directory]::Exists($Root)) { throw 'root missing' }
    if ($Root -ieq $LinkPath -or $Root.StartsWith($LinkPath + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
        # הפלאגין עצמו רץ מתוך הנתיב הקבוע: אין מה לקשר
        $result = 'ok'
    }
    else {
        $create = $false
        $attr = $null
        try { $attr = [System.IO.File]::GetAttributes($LinkPath) } catch { $attr = $null }

        if ($null -eq $attr) {
            $create = $true
            $result = 'created'
        }
        elseif (($attr -band [System.IO.FileAttributes]::Directory) -and ($attr -band [System.IO.FileAttributes]::ReparsePoint)) {
            $item = Get-Item -LiteralPath $LinkPath -Force
            if ($item.LinkType -ne 'Junction') {
                $result = 'skipped-not-a-junction'
            }
            else {
                $target = ''
                try { $target = [string](@($item.Target)[0]) } catch { $target = '' }
                if ($target.StartsWith('\??\')) { $target = $target.Substring(4) }
                $target = $target.TrimEnd('\')
                if ($target -and ($target -ieq $Root)) {
                    $result = 'ok'
                }
                else {
                    # מחיקה לא רקורסיבית: מסירה רק את הקישור, אף פעם לא את התוכן של היעד
                    [System.IO.Directory]::Delete($LinkPath, $false)
                    $create = $true
                    $result = 'updated'
                }
            }
        }
        else {
            # תיקייה אמיתית או קובץ: לא שלנו
            $result = 'skipped-real-path'
        }

        if ($create) {
            $parent = Split-Path -Parent $LinkPath
            if (-not [System.IO.Directory]::Exists($parent)) { [void][System.IO.Directory]::CreateDirectory($parent) }
            $null = & cmd.exe /d /c mklink /J "$LinkPath" "$Root" 2>&1
            if ($LASTEXITCODE -ne 0) { $result = 'error-mklink' }
        }
    }
}
catch {
    $result = 'error-' + ($_.Exception.Message -replace '\s+', ' ')
}

if ($Report) { Write-Output $result }
exit 0
