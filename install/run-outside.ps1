<#
  מריץ שלב של install.ps1 מחוץ לאפליקציית Claude Desktop, כמשימה מתוזמנת חד-פעמית של המשתמש המחובר.

  למה: Claude Desktop היא חבילת MSIX. מה שמותקן מתוך סשן שלה (pip, npm, winget) נכתב לפעמים
  לתיקיית AppData וירטואלית, ומשימות מתוזמנות לא רואות אותו. משימה מתוזמנת רצה מחוץ לחבילה,
  ולכן ההתקנה נוחתת במקום האמיתי.

  שימוש (מתוך סשן של Claude; הנתיב המלא הוא %USERPROFILE%\.claude\video-studio\install\run-outside.ps1,
  או install\run-outside.ps1 בשורש הפלאגין אם הקישור הקבוע עוד לא נוצר):
      powershell -ExecutionPolicy Bypass -File .\run-outside.ps1 -Stage 2
      powershell -ExecutionPolicy Bypass -File .\run-outside.ps1 -Stage all -TimeoutMinutes 240
  מחזיר את קוד היציאה של השלב ומדפיס את סוף היומן. המשימה הזמנית מוסרת מרשימת המשימות בסוף.
  אם מופיע חלון אישור של Windows (UAC) על המסך, המשתמש צריך ללחוץ "כן".

  לא מתאים לשלב 14 (הפרדת דוברים): שם מזינים טוקן בחלון, ולכן מריצים אותו ישירות מחלון PowerShell רגיל.
  -Stage check ו-status הם קריאה בלבד ואפשר להריץ אותם ישירות, בלי הסקריפט הזה.
#>
param(
    [Parameter(Mandatory = $true)][string]$Stage,
    [switch]$Force,
    [int]$TimeoutMinutes = 120
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Here    = Split-Path -Parent $MyInvocation.MyCommand.Path
$Install = Join-Path $Here 'install.ps1'
$CfgDir  = Join-Path $env:USERPROFILE '.claude\video-config'
New-Item -ItemType Directory -Force $CfgDir | Out-Null
$stamp   = Get-Date -Format 'yyyyMMdd-HHmmss'
$Out     = Join-Path $CfgDir "outside-$Stage-$stamp.log"
$Done    = Join-Path $CfgDir "outside-$Stage-$stamp.exit"
$Task    = "VideoInstall-Once-$stamp"

$forceArg = ''
if ($Force) { $forceArg = ' -Force' }
# הפקודה הפנימית: מריצה את השלב, כותבת את הפלט לקובץ, ובסוף כותבת את קוד היציאה לקובץ נפרד
$inner = "& { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File '$Install' -Stage $Stage$forceArg *>&1 | Out-File -FilePath '$Out' -Encoding utf8; `$LASTEXITCODE | Out-File -FilePath '$Done' -Encoding ascii }"
$action  = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ("-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command `"$inner`"") -WorkingDirectory $Here
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(10)
$principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes ($TimeoutMinutes + 5))
Register-ScheduledTask -TaskName $Task -Action $action -Trigger $trigger -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName $Task
Write-Host "השלב $Stage רץ מחוץ לאפליקציה (משימה $Task). יומן: $Out"

$deadline = (Get-Date).AddMinutes($TimeoutMinutes)
while (-not (Test-Path $Done) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 15 }

$code = 1
if (Test-Path $Done) { $code = [int]((Get-Content $Done -Raw).Trim()) } else { Write-Host "עבר הזמן ($TimeoutMinutes דקות) והשלב עוד לא הסתיים. המשימה ממשיכה לרוץ; לבדוק שוב את היומן." -ForegroundColor Yellow }
if (Test-Path $Out) { Write-Host '--- סוף היומן ---'; Get-Content $Out -Tail 60 -Encoding UTF8 }
if (Test-Path $Done) { Unregister-ScheduledTask -TaskName $Task -Confirm:$false }
Write-Host "קוד יציאה: $code"
exit $code
