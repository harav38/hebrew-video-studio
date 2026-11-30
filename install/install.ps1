<#
  המתקין של סטודיו הווידאו (הפלאגין hebrew-video-studio) - מחשב Windows עם כרטיס NVIDIA.

  הפלאגין עצמו מביא רק סקילים, סקריפטים ופונטים. הוא לא מתקין פייתון, ffmpeg, מודלים או כלי הרצה:
  את אלה מתקין הקובץ הזה, שלב אחרי שלב.

  הרצה (מ-PowerShell רגיל, לא כמנהל):
      powershell -ExecutionPolicy Bypass -File .\install.ps1 -Stage check     # בדיקת מחשב בלבד, לא משנה כלום
      powershell -ExecutionPolicy Bypass -File .\install.ps1 -Stage status    # מה כבר הותקן, לא משנה כלום
      powershell -ExecutionPolicy Bypass -File .\install.ps1 -Stage all       # שלבים 1-11 לפי הסדר
      powershell -ExecutionPolicy Bypass -File .\install.ps1 -Stage 3         # שלב בודד (1-15)
  מתוך סשן של Claude Desktop מריצים שלבי התקנה דרך run-outside.ps1 (ההסבר שם).

  שלבים 12-15 אופציונליים ולא רצים ב-all: 12 מודל MODNet, 13 פונטים ברישיון GPL, 14 מודל הפרדת הדוברים, 15 סקילים נלווים.

  כל שלב בודק את עצמו בסוף ונרשם ב-%USERPROFILE%\.claude\video-config\install-state.json.
  שלב שכבר עבר לא רץ שוב (אלא אם מוסיפים -Force). המתקין לא מוחק כלום ולא דורס קובץ הגדרות קיים.
  המשימות המתוזמנות נרשמות כבויות. מדליקים אותן ידנית, אחת-אחת, אחרי שקובץ ההגדרות מלא.
#>
param(
    [string]$Stage = 'status',
    [switch]$Force,
    [string]$ToolsDir = 'C:\video-tools',
    [string]$DevDir = 'C:\dev'
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Here      = Split-Path -Parent $MyInvocation.MyCommand.Path
$PkgRoot   = Split-Path -Parent $Here                                   # שורש הפלאגין
$LinkPath  = Join-Path $env:USERPROFILE '.claude\video-studio'          # הקישור הקבוע לשורש הפלאגין
$Scripts   = Join-Path $LinkPath 'skills\video-pipeline\scripts'        # הנתיב הקבוע של סקריפטי הצינור
$LinkHook  = Join-Path $PkgRoot 'hooks\link-root.ps1'
$FontsSrc  = Join-Path $PkgRoot 'fonts'
$CfgDir    = Join-Path $env:USERPROFILE '.claude\video-config'
$CfgFile   = Join-Path $CfgDir 'config.json'
$StateFile = Join-Path $CfgDir 'install-state.json'
$LogFile   = Join-Path $CfgDir 'install.log'
$FontsExtra = Join-Path $CfgDir 'fonts-extra'                           # פונטים שהמשתמש הוריד בעצמו (שלב 13)
$Py312     = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$Py310     = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python310\python.exe'
$VsrCommit = 'e109b9ddc1d0e8f153199dfa05c1d767546906d8'
$VsrRepo   = 'https://github.com/YaoFANGUK/video-subtitle-remover.git'
$AsrModel  = 'ivrit-ai/whisper-large-v3-turbo-ct2'
$DiarModel = 'pyannote/speaker-diarization-community-1'
$ClaudeCliVersion   = '2.1.305'
$HyperframesVersion = '0.8.162'

# כלים בינאריים שלא מצורפים לפלאגין: יורדים מהמקור הרשמי, ונבדקים מול SHA256 של הקובץ שאיתו המערכת נבדקה.
$Downloads = @{
    deepfilter = @{
        url  = 'https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6-x86_64-pc-windows-msvc.exe'
        sha  = '75E11FA16445F560CB6B021521DDB89E89270D13B83089705D98776F58FD7915'
        dest = 'deepfilter\deep-filter.exe'
    }
    realesrgan = @{
        url  = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesrgan-ncnn-vulkan-20220424-windows.zip'
        sha  = 'ABC02804E17982A3BE33675E4D471E91EA374E65B70167ABC09E31ACB412802D'
        dest = 'realesrgan\realesrgan-ncnn-vulkan-20220424-windows.zip'
    }
    rnnoise_bd = @{
        url  = 'https://raw.githubusercontent.com/richardpl/arnndn-models/master/bd.rnnn'
        sha  = 'AE3F7411E1E6A884F839A4A145C394408398F09854DBC1216EE02FAAFC98A17B'
        dest = 'models\rnnoise\bd.rnnn'
    }
    rnnoise_sh = @{
        url  = 'https://raw.githubusercontent.com/richardpl/arnndn-models/master/sh.rnnn'
        sha  = '70BB6685EB0C2A1D18E2918DCA3FBFBD39317010B1802EB1B6EA73A92F3FDEC0'
        dest = 'models\rnnoise\sh.rnnn'
    }
    rnnoise_std = @{
        # החתימה היא של הקובץ שבמקור היום. הוא שונה מהקובץ שאיתו המערכת נבדקה (לא נבדק בהאזנה). ברירת המחדל של הצינור היא bd.
        url  = 'https://raw.githubusercontent.com/richardpl/arnndn-models/master/std.rnnn'
        sha  = '6B8943DC4A9B6B24425873992A44F29C0577503276456AF46A8854774FAEB294'
        dest = 'models\rnnoise\std.rnnn'
    }
    modnet = @{
        url  = 'https://huggingface.co/Xenova/modnet/resolve/main/onnx/model.onnx'
        sha  = '07C308CF0FC7E6E8B2065A12ED7FC07E1DE8FEBB7DC7839D7B7F15DD66584DF9'
        dest = 'models\modnet\modnet.onnx'
    }
}

$ReadOnly = -not ($Stage -match '^(all|\d+)$')   # check, status ופרמטר לא מוכר: לא נכתב שום קובץ, גם לא יומן
if (-not $ReadOnly) { New-Item -ItemType Directory -Force $CfgDir | Out-Null }

function Log($line) {
    if ($ReadOnly) { return }
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}
function Say($msg, $color = 'Gray') {
    Write-Host $msg -ForegroundColor $color
    Log ("{0}  {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg)
}
function Ok($msg)   { Say "  [תקין] $msg" 'Green' }
function Warn($msg) { Say "  [שים לב] $msg" 'Yellow' }
function Fail($msg) { Say "  [נכשל] $msg" 'Red'; throw $msg }

function Get-State {
    if (Test-Path $StateFile) { return (Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json) }
    return (New-Object psobject)
}
function Set-StageDone($n, $note) {
    $s = Get-State
    $val = [pscustomobject]@{ done = (Get-Date -Format 'yyyy-MM-dd HH:mm'); note = $note }
    if ($s.PSObject.Properties.Name -contains "stage$n") { $s."stage$n" = $val }
    else { $s | Add-Member -NotePropertyName "stage$n" -NotePropertyValue $val }
    $s | ConvertTo-Json -Depth 5 | Out-File -FilePath $StateFile -Encoding utf8
}
function Test-StageDone($n) {
    $s = Get-State
    return ($s.PSObject.Properties.Name -contains "stage$n")
}
function Has($exe) { return [bool](Get-Command $exe -ErrorAction SilentlyContinue) }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}
function Run($exe, [string[]]$argList) {
    # מריץ כלי חיצוני ועוצר אם נכשל. הפלט נכנס ליומן ההתקנה.
    Say ("    > {0} {1}" -f $exe, ($argList -join ' ')) 'DarkGray'
    & $exe @argList 2>&1 | ForEach-Object { Log "      $_" }
    if ($LASTEXITCODE -ne 0) { Fail ("הפקודה נכשלה (קוד {0}): {1}. הפירוט ביומן: {2}" -f $LASTEXITCODE, $exe, $LogFile) }
}
function Winget-Install($id, $version) {
    $listed = (winget list --id $id --exact --accept-source-agreements 2>$null | Out-String)
    if ($listed -match [regex]::Escape($id)) { Ok "$id כבר מותקן"; return }
    $a = @('install', '--id', $id, '--exact', '--scope', 'user', '--accept-package-agreements', '--accept-source-agreements', '--silent')
    if ($version) { $a += @('--version', $version) }
    Say "    מתקין $id $version"
    & winget @a 2>&1 | ForEach-Object { Log "      $_" }
    if ($LASTEXITCODE -ne 0 -and $version) {
        Warn "הגרסה $version של $id לא זמינה ב-winget. מתקין את הגרסה הנוכחית. לרשום לעצמכם איזו גרסה הותקנה."
        $a = @('install', '--id', $id, '--exact', '--scope', 'user', '--accept-package-agreements', '--accept-source-agreements', '--silent')
        & winget @a 2>&1 | ForEach-Object { Log "      $_" }
    }
    if ($LASTEXITCODE -ne 0) {
        # יש חבילות שלא תומכות בהיקף משתמש
        $a = @('install', '--id', $id, '--exact', '--accept-package-agreements', '--accept-source-agreements', '--silent')
        & winget @a 2>&1 | ForEach-Object { Log "      $_" }
        if ($LASTEXITCODE -ne 0) { Fail "התקנת $id נכשלה. להתקין ידנית ולהריץ שוב את השלב." }
    }
    Refresh-Path
}
function Get-Verified($key) {
    # מוריד קובץ מהמקור הרשמי ובודק SHA256. מחזיר $true כשהקובץ במקום ותואם, $false כשדילג (עם הודעה).
    # לא דורס קובץ קיים שהחתימה שלו תואמת, ולא משאיר במקום קובץ שהחתימה שלו לא תואמת.
    $d = $Downloads[$key]
    $dest = Join-Path $ToolsDir $d.dest
    New-Item -ItemType Directory -Force (Split-Path -Parent $dest) | Out-Null
    if ((Test-Path $dest) -and ((Get-FileHash $dest -Algorithm SHA256).Hash -eq $d.sha)) { Ok "$($d.dest) כבר במקום (החתימה תואמת)"; return $true }
    if (Test-Path $dest) { Warn "$($d.dest) קיים אבל החתימה שלו שונה מהצפויה. לא נגעתי בו. אם הוא לא שלכם: להזיז אותו הצידה ולהריץ שוב."; return $false }
    $part = "$dest.part"
    try {
        Say "    מוריד $($d.url)" 'DarkGray'
        Invoke-WebRequest -Uri $d.url -OutFile $part -UseBasicParsing -TimeoutSec 600
    } catch {
        if (Test-Path $part) { Remove-Item $part -Force }
        Warn "ההורדה נכשלה ($($_.Exception.Message)). מדלג. אפשר להוריד ידנית מ-$($d.url) ולשמור בשם $dest, ואז להריץ שוב את השלב."
        return $false
    }
    $h = (Get-FileHash $part -Algorithm SHA256).Hash
    if ($h -ne $d.sha) {
        Remove-Item $part -Force
        Warn "החתימה של הקובץ שירד מ-$($d.url) לא תואמת את הצפויה (ירד קובץ אחר ממה שנבדק). לא מתקין אותו. לבדוק את המקור ידנית."
        return $false
    }
    Move-Item $part $dest
    Ok "$($d.dest) ירד והחתימה תואמת"
    return $true
}
function Install-UserFonts($dir) {
    # מתקין למשתמש (בלי הרשאות מנהל) את כל קובצי הפונט שבתיקייה. לא דורס קובץ קיים. מחזיר כמה הותקנו.
    $dst = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
    New-Item -ItemType Directory -Force $dst | Out-Null
    $reg = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
    $n = 0
    Get-ChildItem $dir -File | Where-Object { $_.Extension -in '.ttf', '.otf' } | ForEach-Object {
        $target = Join-Path $dst $_.Name
        if (-not (Test-Path $target)) { Copy-Item $_.FullName $target }
        $kind = 'TrueType'; if ($_.Extension -eq '.otf') { $kind = 'OpenType' }
        $name = ($_.BaseName -replace '\[[^\]]*\]', '') + " ($kind)"
        New-ItemProperty -Path $reg -Name $name -Value $target -PropertyType String -Force | Out-Null
        $n++
    }
    return $n
}
function Ensure-Link {
    # יוצר או מרענן את הקישור הקבוע לשורש הפלאגין (אותו סקריפט שההוק של הפלאגין מריץ בכל פתיחת סשן).
    $r = (& powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $LinkHook -Root $PkgRoot -LinkPath $LinkPath -Report | Out-String).Trim()
    return $r
}
function Get-LinkTarget {
    try {
        $it = Get-Item -LiteralPath $LinkPath -Force -ErrorAction Stop
        if ($it.LinkType -eq 'Junction') { return ([string](@($it.Target)[0])).TrimEnd('\') }
        return '(תיקייה רגילה, לא קישור)'
    } catch { return '' }
}

# ---------------------------------------------------------------------------
# בדיקת מחשב (קריאה בלבד)
# ---------------------------------------------------------------------------
function Stage-Check {
    Say "`n== בדיקת מחשב (לא משנה כלום) ==" 'Cyan'
    $problems = 0
    $os = Get-CimInstance Win32_OperatingSystem
    Say ("  מערכת: {0} ({1})" -f $os.Caption, $os.Version)
    if ([Environment]::Is64BitOperatingSystem) { Ok '64 ביט' } else { $problems++; Warn 'נדרשת מערכת 64 ביט' }
    if ([int]$os.BuildNumber -ge 19041) { Ok "גרסת Windows מתאימה (build $($os.BuildNumber))" } else { $problems++; Warn "גרסת Windows ישנה (build $($os.BuildNumber)). נדרש Windows 10 2004 ומעלה, או Windows 11." }

    if (Has 'nvidia-smi') {
        $gpu = (nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>$null | Select-Object -First 1)
        Say "  כרטיס מסך: $gpu"
        if ($gpu -match '(\d+)\s*MiB') {
            $mb = [int]$Matches[1]
            if ($mb -ge 8000) { Ok "זיכרון כרטיס מסך $mb MB" }
            elseif ($mb -ge 6000) { Warn "זיכרון כרטיס מסך $mb MB: תמלול יעבוד, הסרת כתוביות והפרדת דוברים עלולות להיכשל על סרטונים ארוכים" }
            else { $problems++; Warn "זיכרון כרטיס מסך $mb MB: נמוך מדי. המערכת נבדקה על 12GB." }
        }
    } else {
        $problems++
        Warn 'nvidia-smi לא נמצא: אין כרטיס NVIDIA, או שהדרייבר לא מותקן. אם יש כרטיס: להתקין דרייבר NVIDIA עדכני ולהריץ שוב.'
        Warn 'בלי כרטיס NVIDIA: התמלול (cuda) והקידוד (h264_nvenc) בסקריפטים לא יעבדו כמו שהם. מה כן אפשר ומה לא: docs\INSTALL.md, הסעיף "בלי כרטיס מסך".'
    }

    $ram = [math]::Round($os.TotalVisibleMemorySize / 1MB)
    if ($ram -ge 16) { Ok "זיכרון $ram GB" } else { Warn "זיכרון $ram GB: מומלץ 16GB ומעלה" }

    $free = [math]::Round((Get-PSDrive C).Free / 1GB)
    if ($free -ge 60) { Ok "דיסק C פנוי: $free GB" }
    elseif ($free -ge 35) { Warn "דיסק C פנוי: $free GB. ההתקנה כ-25GB, וקבצי עבודה של וידאו גדלים מהר. מומלץ 60GB ומעלה." }
    else { $problems++; Warn "דיסק C פנוי: $free GB. לא מספיק (ההתקנה לבדה כ-25GB)." }

    if (Has 'winget') { Ok ("winget " + (winget --version)) } else { $problems++; Warn 'winget חסר: להתקין "App Installer" מחנות מיקרוסופט' }
    foreach ($t in 'git', 'python', 'ffmpeg', 'node', 'aria2c', 'claude') {
        if (Has $t) { Ok "$t כבר קיים: $((Get-Command $t).Source)" } else { Say "  ${t}: יותקן" }
    }

    if (Test-Path (Join-Path $env:USERPROFILE '.claude')) { Ok 'תיקיית .claude קיימת (Claude מותקן)' } else { Warn 'תיקיית .claude לא קיימת: לפתוח את Claude פעם אחת לפני ההתקנה' }
    if (Test-Path (Join-Path $PkgRoot '.claude-plugin\plugin.json')) { Ok "שורש הפלאגין: $PkgRoot" } else { $problems++; Warn "הסקריפט לא רץ מתוך הפלאגין (לא נמצא .claude-plugin\plugin.json מעל $Here)" }
    $lt = Get-LinkTarget
    if (-not $lt) { Say "  הקישור הקבוע ($LinkPath): עוד לא קיים. ייווצר בשלב 7, או בפתיחת הסשן הבא של Claude." }
    elseif ($lt -ieq $PkgRoot.TrimEnd('\')) { Ok "הקישור הקבוע מצביע לגרסה הזו של הפלאגין" }
    else { Warn "הקישור הקבוע מצביע ל-$lt, לא לגרסה הזו ($PkgRoot). יתעדכן בשלב 7 או בפתיחת הסשן הבא." }

    if (Test-Path $CfgFile) { Ok "קובץ הגדרות קיים: $CfgFile" } else { Say "  קובץ ההגדרות: ייווצר בשלב 8" }
    if (Test-Path 'G:\') { Ok 'כונן G: (Google Drive Desktop) מחובר' } else { Say '  כונן G: לא נמצא. נדרש רק אם תיקיות המקור והמוכן יושבות ב-Google Drive (paths.drive_root). אפשר גם תיקייה מקומית.' }
    if ($env:USERPROFILE -match '[^\x00-\x7F]') { Warn 'שם המשתמש ב-Windows אינו באנגלית. חלק מהכלים (aria2, HyperFrames) דורשים נתיב באנגלית: קבצי העבודה שלהם יישבו תחת C:\dev.' }
    if ($env:LOCALAPPDATA -and (Test-Path (Join-Path $env:LOCALAPPDATA 'Packages'))) {
        $msix = @(Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages') -Directory -Filter '*Claude*' -ErrorAction SilentlyContinue)
        if ($msix.Count) { Say '  Claude Desktop מותקן כחבילת MSIX: שלבי התקנה מריצים מחלון PowerShell רגיל, או מתוך הסשן דרך run-outside.ps1.' }
    }

    if ($problems -eq 0) { Say "`n  המחשב מתאים. אפשר להמשיך: -Stage all" 'Green' }
    else { Say "`n  נמצאו $problems דברים שצריך לטפל בהם לפני ההתקנה (מסומנים למעלה)." 'Yellow' }
    return $problems
}

# ---------------------------------------------------------------------------
# שלב 1: כלי בסיס (winget)
# ---------------------------------------------------------------------------
function Stage-1 {
    Say "`n== שלב 1: כלי בסיס ==" 'Cyan'
    if (-not (Has 'winget')) { Fail 'winget חסר' }
    Winget-Install 'Git.Git' $null
    Winget-Install 'Python.Python.3.12' '3.12.10'
    Winget-Install 'Python.Python.3.10' '3.10.11'   # רק כבסיס לסביבת הסרת הכתוביות
    Winget-Install 'Gyan.FFmpeg' '9.0.2'
    Winget-Install 'OpenJS.NodeJS.LTS' $null
    Winget-Install 'aria2.aria2' $null
    Refresh-Path
    if (-not (Test-Path $Py312)) { Fail "פייתון 3.12 לא נמצא ב-$Py312. אם הותקן במקום אחר, לעדכן את המשתנה Py312 בראש הסקריפט." }
    $ff = (ffmpeg -hide_banner -filters 2>$null | Out-String)
    foreach ($f in 'subtitles', 'arnndn', 'zoompan', 'sidechaincompress', 'loudnorm') {
        if ($ff -match "\b$f\b") { Ok "ffmpeg: פילטר $f" } else { Fail "ב-ffmpeg חסר הפילטר $f. נדרש build מלא (Gyan full)." }
    }
    $enc = (ffmpeg -hide_banner -encoders 2>$null | Out-String)
    if ($enc -match 'h264_nvenc') { Ok 'ffmpeg: קידוד על כרטיס המסך (h264_nvenc)' } else { Fail 'ב-ffmpeg חסר h264_nvenc' }
    $count = @(where.exe ffmpeg 2>$null).Count
    if ($count -gt 1) { Warn "יש $count עותקים של ffmpeg ב-PATH. הצינור משתמש בראשון. מומלץ להשאיר אחד." }
    Set-StageDone 1 'כלי בסיס'
}

# ---------------------------------------------------------------------------
# שלב 2: חבילות הוידאו בפייתון המערכת + בדיקת כרטיס המסך לתמלול
# ---------------------------------------------------------------------------
function Stage-2 {
    Say "`n== שלב 2: חבילות פייתון של הצינור ==" 'Cyan'
    New-Item -ItemType Directory -Force (Join-Path $CfgDir 'freeze') | Out-Null
    $before = Join-Path $CfgDir ("freeze\system-before-{0}.txt" -f (Get-Date -Format 'yyyyMMdd-HHmm'))
    & $Py312 -m pip freeze | Out-File -FilePath $before -Encoding utf8
    Run $Py312 @('-m', 'pip', 'install', '--upgrade', 'pip')
    # torch של המערכת נשאר CPU בכוונה: התמלול רץ על כרטיס המסך דרך ctranslate2, והצינור תלוי בגרסה הזו.
    Run $Py312 @('-m', 'pip', 'install', 'torch==2.14.1+cpu', 'torchaudio==2.11.0+cpu', '--index-url', 'https://download.pytorch.org/whl/cpu')
    Run $Py312 @('-m', 'pip', 'install', '-r', (Join-Path $Here 'requirements\requirements-system-312.txt'))
    $n = (& $Py312 -I -c "import ctranslate2;print(ctranslate2.get_cuda_device_count())" 2>$null)
    $nn = 0; [void][int]::TryParse("$n".Trim(), [ref]$nn)
    if ($nn -ge 1) { Ok "התמלול רואה את כרטיס המסך (ctranslate2: $nn)" }
    else { Fail "ctranslate2 לא רואה כרטיס מסך (קיבלתי: $n). לבדוק דרייבר NVIDIA ואת חבילות nvidia-*." }
    $t = (& $Py312 -I -c "import torch;print(torch.__version__)")
    if ($t -match 'cpu') { Ok "torch של המערכת: $t (CPU, כמתוכנן)" } else { Warn "torch של המערכת: $t. המערכת נבדקה עם גרסת CPU." }
    Run $Py312 @('-I', '-c', 'import faster_whisper, av, cv2, numpy, PIL, docx, pyluach, stable_whisper, scenedetect, yt_dlp, onnxruntime; print("imports ok")')
    Set-StageDone 2 'חבילות המערכת'
}

# ---------------------------------------------------------------------------
# שלב 3: סביבת כרטיס המסך (הפרדת דוברים, הפרדת קול)
# ---------------------------------------------------------------------------
function Stage-3 {
    Say "`n== שלב 3: סביבת pyannote-venv (כרטיס מסך) ==" 'Cyan'
    $venv = Join-Path $DevDir 'pyannote-venv'
    $vpy  = Join-Path $venv 'Scripts\python.exe'
    New-Item -ItemType Directory -Force $DevDir | Out-Null
    if (-not (Test-Path $vpy)) { Run $Py312 @('-m', 'venv', $venv) }
    Run $vpy @('-m', 'pip', 'install', '--upgrade', 'pip')
    Run $vpy @('-m', 'pip', 'install', 'torch==2.11.0', 'torchaudio==2.11.0', '--index-url', 'https://download.pytorch.org/whl/cu128')
    Run $vpy @('-m', 'pip', 'install', 'pyannote.audio==4.0.7', 'demucs==4.1.0', 'huggingface_hub==2.4.0')
    # מוקש ידוע: התקנת pyannote מחליפה את torch בגרסת CPU. מחזירים בכוח את גרסת כרטיס המסך.
    Run $vpy @('-m', 'pip', 'install', '--force-reinstall', '--no-deps', 'torch==2.11.0', 'torchaudio==2.11.0', '--index-url', 'https://download.pytorch.org/whl/cu128')
    $cuda = (& $vpy -c "import torch;print(torch.cuda.is_available())")
    if ("$cuda".Trim() -eq 'True') { Ok 'torch רואה את כרטיס המסך בסביבה' } else { Fail "torch.cuda.is_available() החזיר $cuda. ראו את הסקיל studio-knowledge, הקובץ references\pitfalls.md." }
    & $vpy -m pip freeze | Out-File -FilePath (Join-Path $venv 'requirements-frozen.txt') -Encoding utf8
    @"
סביבת pyannote-venv: הפרדת דוברים (pyannote.audio) והפרדת קול (Demucs) על כרטיס המסך.
נפרדת מפייתון המערכת בכוונה: שם torch הוא CPU, והצינור תלוי בו.
כל כלי חדש שצריך torch עם כרטיס מסך בפייתון 3.12 נכנס לכאן.
אחרי כל pip install בסביבה הזו:
  python -m pip install --force-reinstall --no-deps --index-url https://download.pytorch.org/whl/cu128 torch==2.11.0 torchaudio==2.11.0
  python -c "import torch;print(torch.cuda.is_available())"   חייב להחזיר True
הפרדת דוברים דורשת טוקן HuggingFace ואישור תנאי המודל בחשבון (שלב 14 במתקין).
"@ | Out-File -FilePath (Join-Path $venv 'README.txt') -Encoding utf8
    Set-StageDone 3 'pyannote-venv'
}

# ---------------------------------------------------------------------------
# שלב 4: הסרת כתוביות צרובות
# ---------------------------------------------------------------------------
function Stage-4 {
    Say "`n== שלב 4: הסרת כתוביות (video-subtitle-remover) ==" 'Cyan'
    if (-not (Test-Path $Py310)) { Fail "פייתון 3.10 לא נמצא ב-$Py310 (שלב 1)" }
    $repo = Join-Path $DevDir 'video-subtitle-remover'
    $venv = Join-Path $DevDir 'vsr-venv'
    $vpy  = Join-Path $venv 'Scripts\python.exe'
    New-Item -ItemType Directory -Force $DevDir | Out-Null
    if (-not (Test-Path (Join-Path $repo '.git'))) { Run 'git' @('clone', $VsrRepo, $repo) }
    Run 'git' @('-C', $repo, 'checkout', $VsrCommit)
    # לא מעתיקים venv ממחשב אחר: תמיד בונים מחדש.
    if (-not (Test-Path $vpy)) { Run $Py310 @('-m', 'venv', $venv) }
    Run $vpy @('-m', 'pip', 'install', '--upgrade', 'pip')
    Run $vpy @('-m', 'pip', 'install', 'torch==2.5.1', 'torchvision==0.20.1', '--index-url', 'https://download.pytorch.org/whl/cu121')
    Run $vpy @('-m', 'pip', 'install', 'paddlepaddle==3.0.0')
    Run $vpy @('-m', 'pip', 'install', '-r', (Join-Path $repo 'requirements.txt'))
    $cuda = (& $vpy -c "import torch;print(torch.cuda.is_available())")
    if ("$cuda".Trim() -eq 'True') { Ok 'סביבת הסרת הכתוביות רואה את כרטיס המסך' } else { Fail "torch.cuda.is_available() החזיר $cuda בסביבת vsr" }
    Warn 'קובץ ההגדרות של הכלי (config\config.json) נכתב רק מפייתון, לא מ-PowerShell (מוקש BOM). ראו הסקיל hebrew-video-studio:video-subtitle-remover.'
    Set-StageDone 4 'הסרת כתוביות'
}

# ---------------------------------------------------------------------------
# שלב 5: כלי הרצה בתיקייה קבועה מחוץ ל-Claude (יורדים מהמקור, עם בדיקת חתימה)
# ---------------------------------------------------------------------------
function Stage-5 {
    Say "`n== שלב 5: כלי הרצה ב-$ToolsDir ==" 'Cyan'
    foreach ($d in 'hyperframes', 'deepfilter', 'realesrgan', 'models\rnnoise', 'claude-cli') { New-Item -ItemType Directory -Force (Join-Path $ToolsDir $d) | Out-Null }
    $skipped = @()

    # DeepFilterNet 0.5.6 (ניקוי רעש מדיבור; כבוי כברירת מחדל בצינור)
    if (-not (Get-Verified 'deepfilter')) { $skipped += 'DeepFilterNet' }

    # Real-ESRGAN ncnn-vulkan 20220424 (הגדלת וידאו)
    if (Get-Verified 'realesrgan') {
        $exe = Join-Path $ToolsDir 'realesrgan\realesrgan-ncnn-vulkan.exe'
        if (-not (Test-Path $exe)) { Expand-Archive -Path (Join-Path $ToolsDir $Downloads.realesrgan.dest) -DestinationPath (Join-Path $ToolsDir 'realesrgan') -Force }
        if (Test-Path $exe) { Ok 'Real-ESRGAN ncnn-vulkan 20220424 נפרס' } else { $skipped += 'Real-ESRGAN (הפריסה נכשלה)' }
    } else { $skipped += 'Real-ESRGAN' }

    # מודלי RNNoise לפילטר arnndn של ffmpeg
    foreach ($k in 'rnnoise_bd', 'rnnoise_sh', 'rnnoise_std') { if (-not (Get-Verified $k)) { $skipped += $k } }

    # HyperFrames בגרסה נעולה, בתיקייה משלו (לא גלובלי)
    $hfDir = Join-Path $ToolsDir 'hyperframes'
    $pkg = Join-Path $hfDir 'package.json'
    if (-not (Test-Path $pkg)) {
        $pj = '{"name":"video-tools-hyperframes","version":"1.0.0","private":true,"dependencies":{"hyperframes":"' + $HyperframesVersion + '"}}'
        [System.IO.File]::WriteAllText($pkg, $pj, (New-Object System.Text.UTF8Encoding($false)))
    } else { Ok 'package.json של HyperFrames כבר קיים, לא נגעתי בו' }
    Push-Location $hfDir
    try { Run 'npm.cmd' @('install', '--no-audit', '--no-fund') } finally { Pop-Location }
    if (Test-Path (Join-Path $hfDir 'node_modules\.bin\hyperframes.cmd')) { Ok "HyperFrames (ביקשתי $HyperframesVersion)" } else { Fail 'HyperFrames לא הותקן' }
    if (-not (Test-Path (Join-Path $hfDir 'node_modules\puppeteer-core'))) { Warn 'puppeteer-core לא נמצא בתוך node_modules של HyperFrames. מנוע השכבות (overlay-engine) צריך אותו: למלא overlay.puppeteer_dir בהגדרות, או להתקין בתיקייה הזו: npm install puppeteer-core' }

    # Claude CLI: עותק מחוץ לאפליקציה, כדי שמשימות מתוזמנות יראו אותו
    Run 'npm.cmd' @('install', '-g', "@anthropic-ai/claude-code@$ClaudeCliVersion")
    $cli = Join-Path $env:APPDATA 'npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe'
    if (Test-Path $cli) {
        Copy-Item $cli (Join-Path $ToolsDir 'claude-cli\claude.exe') -Force; Ok "Claude CLI $ClaudeCliVersion הועתק ל-$ToolsDir\claude-cli"
        Warn 'נדרשת כניסה חד-פעמית: להריץ בחלון PowerShell רגיל את claude ולהתחבר לחשבון Claude של הארגון. בלי זה תיקון התמלול ובחירת הקטעים לא יעבדו מהמשימות המתוזמנות.'
    } else {
        $skipped += 'Claude CLI'
        Warn "claude.exe לא נמצא ב-$cli (אם ההתקנה נעשתה מתוך Claude Desktop, ייתכן שנכתבה לתיקייה וירטואלית). להריץ את השלב הזה מחלון PowerShell רגיל או דרך run-outside.ps1, או להעתיק ידנית את claude.exe ל-$ToolsDir\claude-cli."
    }
    $readme = Join-Path $ToolsDir 'README.txt'
    if (-not (Test-Path $readme)) {
        @"
תיקיית הכלים של סטודיו הווידאו. יושבת מחוץ לאפליקציית Claude בכוונה:
מה שמותקן מתוך סשן של Claude Desktop נכתב לפעמים לתיקייה וירטואלית ולא נראה למשימות מתוזמנות.
כלל: כלי חדש = תיקייה משלו כאן, לא ל-PATH הגלובלי, והסקריפט קורא לו בנתיב מלא. להוסיף כאן שורה לכל כלי.
claude-cli      Claude CLI (תיקון תמלול, בחירת קטעים). בעדכון: קודם npm, ואז להעתיק לכאן, ואז בדיקה.
hyperframes     HyperFrames בגרסה נעולה (package.json). הרצה: node_modules\.bin\hyperframes.cmd
deepfilter      ניקוי רעש מדיבור (audio_clean.py --deepfilter). כבוי כברירת מחדל.
realesrgan      הגדלת וידאו (upscale.py). לא לתמונה בודדת: יוצא פסיפס.
models\rnnoise  מודלים לפילטר arnndn של ffmpeg (audio_clean.py --rnnoise).
models\modnet   מסכת אדם לכותרת שמאחורי הדובר (title_auto.py behind). שלב 12 במתקין, אופציונלי.
"@ | Out-File -FilePath $readme -Encoding utf8
    }
    if ($skipped.Count) {
        Warn ("לא הותקנו בשלב הזה: " + ($skipped -join ', ') + ". הצינור הבסיסי עובד בלעדיהם; האפשרות שתלויה בכל אחד מהם תיעצר עם הודעה. להשלמה: -Stage 5 -Force")
        Set-StageDone 5 ("כלים ב-$ToolsDir; חסרים: " + ($skipped -join ', '))
    } else { Set-StageDone 5 "כלים ב-$ToolsDir" }
}

# ---------------------------------------------------------------------------
# שלב 6: פונטים (חינמיים, OFL) למשתמש - מתוך תיקיית fonts של הפלאגין
# ---------------------------------------------------------------------------
function Stage-6 {
    Say "`n== שלב 6: פונטים ==" 'Cyan'
    if (-not (Test-Path $FontsSrc)) { Fail "תיקיית הפונטים של הפלאגין לא נמצאה: $FontsSrc" }
    $n = Install-UserFonts $FontsSrc
    if ($n -lt 1) { Fail "לא נמצאו קובצי פונט ב-$FontsSrc" }
    Ok "$n קובצי פונט הותקנו למשתמש (HyperFrames ו-drawtext צריכים פונט מותקן; הכתוביות עובדות גם בלי)"
    if (Test-Path (Join-Path $FontsSrc 'NOT-INCLUDED.md')) { Warn "יש פונטים שלא מצורפים לפלאגין (רישיון). הרשימה: $FontsSrc\NOT-INCLUDED.md. התקנה: שלב 13 (אופציונלי)." }
    Set-StageDone 6 "$n פונטים"
}

# ---------------------------------------------------------------------------
# שלב 7: הקישור הקבוע לשורש הפלאגין
# ---------------------------------------------------------------------------
function Stage-7 {
    Say "`n== שלב 7: הקישור הקבוע לפלאגין ==" 'Cyan'
    if (-not (Test-Path $LinkHook)) { Fail "לא נמצא $LinkHook" }
    $r = Ensure-Link
    switch -Regex ($r) {
        '^created$' { Ok "נוצר קישור: $LinkPath -> $PkgRoot" }
        '^updated$' { Ok "הקישור עודכן לגרסה הנוכחית: $LinkPath -> $PkgRoot" }
        '^ok$'      { Ok "הקישור כבר מצביע לגרסה הנוכחית: $LinkPath" }
        '^skipped'  { Fail "בנתיב $LinkPath יש תיקייה או קובץ אמיתיים, לא קישור. לא נגעתי. לשנות להם שם (לא למחוק בלי לבדוק מה יש שם) ולהריץ שוב את השלב." }
        default     { Fail "יצירת הקישור נכשלה: $r" }
    }
    if (Test-Path (Join-Path $Scripts 'common.py')) { Ok "סקריפטי הצינור זמינים בנתיב הקבוע: $Scripts" } else { Fail "לא נמצא common.py ב-$Scripts" }
    Say '  ההוק של הפלאגין מרענן את הקישור בכל פתיחת סשן. אחרי עדכון גרסה בלי לפתוח סשן: -Stage 7 -Force'
    Set-StageDone 7 'קישור קבוע'
}

# ---------------------------------------------------------------------------
# שלב 8: קובץ ההגדרות, תיקיית הפרויקט ותיקיות האפיקים
# ---------------------------------------------------------------------------
function Stage-8 {
    Say "`n== שלב 8: הגדרות ותיקיות ==" 'Cyan'
    if (Test-Path $CfgFile) { Ok "קובץ ההגדרות כבר קיים, לא נגעתי בו: $CfgFile" }
    else {
        $c = Get-Content (Join-Path $Here 'config.template.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        $proj = Join-Path $env:USERPROFILE 'video-project'
        $c.paths.project_dir = $proj
        $c.paths.work_root   = Join-Path $proj 'work'
        $c.paths.fonts_dir   = Join-Path $proj 'fonts'
        $c.paths.tools_dir   = $ToolsDir
        $c.paths.state_dir   = Join-Path $env:USERPROFILE '.claude\state'
        $json = $c | ConvertTo-Json -Depth 10
        [System.IO.File]::WriteAllText($CfgFile, $json, (New-Object System.Text.UTF8Encoding($false)))   # בלי BOM: פייתון קורא את הקובץ
        Ok "נוצר קובץ הגדרות: $CfgFile"
    }
    $c = Get-Content $CfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($p in $c.paths.project_dir, $c.paths.work_root, $c.paths.fonts_dir, $c.paths.state_dir, $c.paths.ascii_work_dir) {
        if ($p) { New-Item -ItemType Directory -Force $p | Out-Null }
    }
    if ($c.paths.fonts_dir) {
        # עותק של הפונטים בתיקיית הפרויקט: הצינור קורא משם. קובץ קיים לא נדרס.
        Get-ChildItem $FontsSrc -File | Where-Object { $_.Extension -in '.ttf', '.otf', '.txt' } | ForEach-Object {
            $t = Join-Path $c.paths.fonts_dir $_.Name
            if (-not (Test-Path $t)) { Copy-Item $_.FullName $t }
        }
        Ok "הפונטים הועתקו ל-$($c.paths.fonts_dir)"
    }
    $secrets = [Environment]::ExpandEnvironmentVariables($c.secrets.local_cache_dir)
    if ($secrets) { New-Item -ItemType Directory -Force $secrets | Out-Null; Ok "תיקיית הסודות המקומית (מחוץ לדרייב ולגיט): $secrets" }

    $drive = $c.paths.drive_root
    if ($drive -and (Test-Path (Split-Path $drive -Qualifier))) {
        # שמות התיקיות נלקחים מ-drive_folders בהגדרות; ריק = ברירת המחדל שהקוד מצפה לה (CONFIG-KEYS.md)
        $df = $c.drive_folders
        function FolderName($key, $default) { $v = $null; if ($df) { $v = $df.$key }; if ($v) { return $v } else { return $default } }
        $formats = (FolderName 'daily_clip' 'הלכה יומית'), (FolderName 'reel' 'רילס'), (FolderName 'long_recordings' 'שיעורים'), (FolderName 'events' 'אירועים'), (FolderName 'shoot_day' 'יום צילום')
        foreach ($f in $formats) { foreach ($s in '1-מקור', '2-דוגמאות', '3-מוכן') { New-Item -ItemType Directory -Force (Join-Path $drive "$f\$s") | Out-Null } }
        $tin = FolderName 'transcribe_inbox' 'שליחה לתמלול'
        foreach ($s in '1-נכנס', 'בדיקה', '2-טופל') { New-Item -ItemType Directory -Force (Join-Path $drive "$tin\$s") | Out-Null }
        $music = Join-Path $drive (FolderName 'music' 'מוזיקה')
        foreach ($s in 'רגוע', 'מרומם', 'שמח') { New-Item -ItemType Directory -Force (Join-Path $music $s) | Out-Null }
        Ok "תיקיות האפיקים נוצרו תחת $drive"
        Warn "מוזיקה לא מצורפת לפלאגין. שמים קטעים שמותר לכם להשתמש בהם ב-$music (בתיקיות רגוע, מרומם, שמח), עם קובץ קרדיטים. הפירוט: docs\INSTALL.md."
        Warn 'רוצים שמות אחרים לתיקיות האפיקים? משנים ב-drive_folders בקובץ ההגדרות ומריצים שוב: -Stage 8 -Force (תיקיות קיימות לא נמחקות).'
        Warn 'מזהי התיקיות בדרייב (drive_ids) ממולאים ידנית בקובץ ההגדרות, מתוך כתובת כל תיקייה בדפדפן. נדרשים רק למסירה עם קישור.'
    } else { Warn "הכונן של paths.drive_root ($drive) לא זמין. לתקן את הנתיב בקובץ ההגדרות (אפשר גם תיקייה מקומית), או לחבר את Google Drive Desktop, ולהריץ שוב: -Stage 8 -Force" }
    Warn "עכשיו ממלאים את קובץ ההגדרות: $CfgFile (ההסבר לכל מפתח: install\CONFIG-KEYS.md; הסקיל studio-setup ממלא אותו איתכם בשיחה)"
    Set-StageDone 8 'הגדרות ותיקיות'
}

# ---------------------------------------------------------------------------
# שלב 9: הורדת מודל התמלול העברי
# ---------------------------------------------------------------------------
function Stage-9 {
    Say "`n== שלב 9: מודל התמלול ($AsrModel, כ-1.5GB) ==" 'Cyan'
    Run $Py312 @('-I', '-c', "from huggingface_hub import snapshot_download; p=snapshot_download('$AsrModel'); print(p)")
    Ok 'מודל התמלול העברי ירד'
    Say '  מודל הפרדת הדוברים לא יורד כאן: הוא דורש טוקן HuggingFace ואישור תנאים בחשבון. שלב 14 (אופציונלי).'
    Set-StageDone 9 'מודל תמלול'
}

# ---------------------------------------------------------------------------
# שלב 10: בדיקות קבלה (לא שולחות כלום לאף אחד)
# ---------------------------------------------------------------------------
function Stage-10 {
    Say "`n== שלב 10: בדיקות ==" 'Cyan'
    $tmp = Join-Path $env:TEMP ("video-install-test-" + (Get-Date -Format 'HHmmss'))
    New-Item -ItemType Directory -Force $tmp | Out-Null
    $bad = 0

    # 1. הקישור הקבוע, ותחביר של כל סקריפטי הפייתון בפלאגין (בלי לכתוב קובצי pyc לתוך הפלאגין)
    if (Test-Path (Join-Path $Scripts 'common.py')) {
        Ok "הנתיב הקבוע קיים: $Scripts"
        $chk = Join-Path $tmp 'syntax_check.py'
        $code = @'
import ast, glob, os, sys
root = sys.argv[1]
bad = 0
files = glob.glob(os.path.join(root, "skills", "*", "scripts", "**", "*.py"), recursive=True)
for f in files:
    try:
        ast.parse(open(f, encoding="utf-8-sig").read(), f)
    except Exception as e:
        bad += 1
        print("BAD", f, e)
print("checked", len(files), "bad", bad)
sys.exit(1 if bad or not files else 0)
'@
        [System.IO.File]::WriteAllText($chk, $code, (New-Object System.Text.UTF8Encoding($false)))
        $r = (& $Py312 -I $chk $LinkPath 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -eq 0) { Ok "תחביר הסקריפטים תקין ($($r.Split([char]10)[-1].Trim()))" } else { $bad++; Warn "יש סקריפטים שלא עוברים בדיקת תחביר: $r" }
    } else { $bad++; Warn "הנתיב הקבוע לא קיים: $Scripts (שלב 7)" }

    # 2. קידוד על כרטיס המסך
    $v = Join-Path $tmp 'nvenc.mp4'
    & ffmpeg -hide_banner -loglevel error -y -f lavfi -i 'testsrc2=size=1080x1920:rate=25:duration=3' -f lavfi -i 'sine=frequency=440:duration=3' -c:v h264_nvenc -preset p5 -c:a aac -shortest $v 2>$null
    if ((Test-Path $v) -and ((Get-Item $v).Length -gt 10000)) { Ok 'קידוד וידאו על כרטיס המסך' } else { $bad++; Warn 'קידוד h264_nvenc נכשל (דרייבר NVIDIA?)' }

    # 3. כתוביות בעברית (libass) עם פונט מהפלאגין. תיקיית הפונטים מועתקת לתיקיית הבדיקה כדי להימנע מנתיב עם נקודתיים בפילטר
    $ass = Join-Path $tmp 't.ass'
    @"
[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BorderStyle, Outline, Alignment, MarginV, Encoding
Style: D,Secular One,90,&H00FFFFFF,&H00000000,1,4,2,300,1
[Events]
Format: Layer, Start, End, Style, Text
Dialogue: 0,0:00:00.00,0:00:03.00,D,בדיקת כתוביות בעברית
"@ | Out-File -FilePath $ass -Encoding utf8
    New-Item -ItemType Directory -Force (Join-Path $tmp 'f') | Out-Null
    Copy-Item (Join-Path $FontsSrc 'SecularOne-Regular.ttf') (Join-Path $tmp 'f') -ErrorAction SilentlyContinue
    $out = Join-Path $tmp 'subs.mp4'
    Push-Location $tmp
    try { & ffmpeg -hide_banner -loglevel error -y -i nvenc.mp4 -vf "subtitles=t.ass:fontsdir=f" -c:v h264_nvenc -c:a copy subs.mp4 2>$null } finally { Pop-Location }
    if ((Test-Path $out) -and ((Get-Item $out).Length -gt 10000)) { Ok "צריבת כתוביות עבריות (לפתוח ולוודא בעין שהעברית בכיוון הנכון): $out" } else { $bad++; Warn 'צריבת כתוביות נכשלה' }

    # 4. מנוע התמלול נטען על כרטיס המסך (בלי תמלול של דיבור אמיתי)
    $code = "import os,sys;b=os.path.join(sys.prefix,'Lib','site-packages','nvidia');[os.add_dll_directory(os.path.join(b,d,'bin')) for d in ('cublas','cudnn','cuda_nvrtc') if os.path.isdir(os.path.join(b,d,'bin'))];from faster_whisper import WhisperModel;m=WhisperModel('$AsrModel',device='cuda',compute_type='float16');print('asr ok')"
    $r = (& $Py312 -I -c $code 2>&1 | Out-String)
    if ($r -match 'asr ok') { Ok 'מודל התמלול נטען על כרטיס המסך' } else { $bad++; Warn "מודל התמלול לא נטען: $($r.Trim().Split([char]10)[-1])" }

    # 5. HyperFrames ו-Claude CLI
    $hf = Join-Path $ToolsDir 'hyperframes\node_modules\.bin\hyperframes.cmd'
    if (Test-Path $hf) { Ok ("HyperFrames " + (& $hf --version 2>$null | Select-Object -First 1)) } else { $bad++; Warn 'HyperFrames חסר (שלב 5)' }
    $cli = Join-Path $ToolsDir 'claude-cli\claude.exe'
    if (Test-Path $cli) { Ok ("Claude CLI " + (& $cli --version 2>$null | Select-Object -First 1)) } else { $bad++; Warn 'Claude CLI חסר (שלב 5)' }

    # 6. קובץ ההגדרות: שדות הבסיס
    if (Test-Path $CfgFile) {
        $c = Get-Content $CfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $empty = @()
        if (-not $c.site.name) { $empty += 'site.name' }
        if (-not $c.site.speaker_name) { $empty += 'site.speaker_name' }
        if ($empty.Count) { $bad++; Warn ("בקובץ ההגדרות חסרים שדות חובה: " + ($empty -join ', ') + ". בלעדיהם אף סקריפט של הצינור לא רץ.") } else { Ok 'שדות החובה בקובץ ההגדרות מלאים' }
        $auto = @()
        if (-not $c.whatsapp.waha_base_url) { $auto += 'whatsapp.waha_base_url' }
        if (-not $c.n8n.webhooks.daily_clip_ready) { $auto += 'n8n.webhooks.daily_clip_ready' }
        if ($auto.Count) { Say ("  ריקים (נדרשים רק לאפיקים האוטומטיים ולשליחה לקבוצה): " + ($auto -join ', ') + ". עריכה ידנית בסשן עובדת בלעדיהם.") }
    } else { $bad++; Warn 'קובץ ההגדרות חסר (שלב 8)' }

    Say "`n  מה הבדיקות האלה לא בודקות: תמלול של דיבור אמיתי, שליחה לקבוצה, צד השרת, והאפיקים האוטומטיים. את אלה בודקים על סרטון אמיתי אחד, לפי docs\INSTALL.md (בדיקה ראשונה)." 'Yellow'
    if ($bad -eq 0) { Set-StageDone 10 'בדיקות עברו'; Say '  כל הבדיקות עברו.' 'Green' } else { Fail "$bad בדיקות נכשלו" }
}

# ---------------------------------------------------------------------------
# שלב 11: משימות מתוזמנות - נרשמות כבויות
# ---------------------------------------------------------------------------
function Stage-11 {
    Say "`n== שלב 11: משימות מתוזמנות (נרשמות כבויות) ==" 'Cyan'
    if (-not (Test-Path $CfgFile)) { Fail 'קובץ ההגדרות חסר (שלב 8)' }
    if (-not (Test-Path (Join-Path $Scripts 'common.py'))) { Fail "הנתיב הקבוע לא קיים: $Scripts (שלב 7)" }
    $c = Get-Content $CfgFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $prefix = $c.site.task_prefix; if (-not $prefix) { $prefix = 'Video' }
    $state = $c.paths.state_dir; if (-not $state) { $state = Join-Path $env:USERPROFILE '.claude\state' }
    $tasks = (Get-Content (Join-Path $Here 'tasks.json') -Raw -Encoding UTF8 | ConvertFrom-Json).tasks
    foreach ($t in $tasks) {
        $name = "$prefix-$($t.name)"
        if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Ok "$name כבר רשומה, לא נגעתי בה"; continue }
        # הסקריפט נקרא תמיד דרך הקישור הקבוע, לא דרך תיקיית המטמון של הפלאגין (הנתיב שלה משתנה בכל עדכון)
        $skill = $t.skill; if (-not $skill) { $skill = 'video-pipeline' }
        $script = Join-Path $LinkPath ("skills\{0}\scripts\{1}" -f $skill, $t.script)
        if (-not (Test-Path $script)) { Warn "הסקריפט $skill\scripts\$($t.script) לא נמצא, מדלג על $name"; continue }
        $log = Join-Path $state $t.log
        New-Item -ItemType Directory -Force (Split-Path $log -Parent) | Out-Null
        # conhost --headless: בלי זה קופץ חלון שחור בכל הרצה
        $inner = '"{0}" -I "{1}" {2} >> "{3}" 2>&1' -f $Py312, $script, $t.args, $log
        $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument ('--headless cmd.exe /c "{0}"' -f $inner)
        if ($t.schedule.type -eq 'minutes') {
            $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes ([int]$t.schedule.interval)) -RepetitionDuration (New-TimeSpan -Days 3650)
        } else {
            $trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $t.schedule.day -At $t.schedule.time
        }
        $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours ([int]$t.limit_hours))
        Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Description $t.description | Out-Null
        Disable-ScheduledTask -TaskName $name | Out-Null
        Ok "$name נרשמה, כבויה"
    }
    Warn 'המשימות רצות רק כשהמשתמש מחובר ל-Windows. אחרי הפעלה מחדש של המחשב צריך כניסה (ראו הסקיל studio-knowledge, הקובץ references\operations.md).'
    Warn 'מדליקים משימה רק אחרי: קובץ הגדרות מלא, הצד של השרת שהאפיק מדבר איתו פעיל, ובדיקה ידנית אחת של האפיק עברה. הדלקה: Enable-ScheduledTask -TaskName <שם>'
    Set-StageDone 11 'משימות רשומות, כבויות'
}

# ---------------------------------------------------------------------------
# שלב 12 (אופציונלי): מודל MODNet - הפרדת הדובר מהרקע, לכותרת שמאחורי הדובר
# ---------------------------------------------------------------------------
function Stage-12 {
    Say "`n== שלב 12 (אופציונלי): מודל MODNet (כ-25MB) ==" 'Cyan'
    Say '  מקור ההורדה: huggingface.co/Xenova/modnet (המרת ONNX של צד שלישי למודל של ZHKKKe/MODNet). רישיון: Apache-2.0 לפי כרטיס המודל שם ולפי הריפו המקורי.'
    if (Get-Verified 'modnet') {
        Ok "המודל במקום: $(Join-Path $ToolsDir $Downloads.modnet.dest). משמש את title_auto.py behind (אפשרות כבויה כברירת מחדל)."
        Set-StageDone 12 'MODNet'
    } else { Warn 'המודל לא הותקן. האפשרות "כותרת מאחורי הדובר" תיעצר עם הודעה; כל השאר עובד.' }
}

# ---------------------------------------------------------------------------
# שלב 13 (אופציונלי): פונטים שלא מצורפים לפלאגין (רישיון GPL) - הורדה ידנית, התקנה מכאן
# ---------------------------------------------------------------------------
function Stage-13 {
    Say "`n== שלב 13 (אופציונלי): פונטים שלא מצורפים לפלאגין ==" 'Cyan'
    New-Item -ItemType Directory -Force $FontsExtra | Out-Null
    $list = Join-Path $FontsSrc 'NOT-INCLUDED.md'
    $files = @(Get-ChildItem $FontsExtra -File | Where-Object { $_.Extension -in '.ttf', '.otf' })
    if ($files.Count -eq 0) {
        Say '  פונטים ברישיון GPL (למשל אותיות ספר מפרויקט Culmus: Hadasim CLM, Shofar, Drugulin CLM, Keter YG) לא מצורפים לפלאגין.'
        Say '  הם חינמיים, אבל הרישיון שלהם שונה משאר הפלאגין, ולכן כל ארגון מוריד אותם בעצמו.'
        if (Test-Path $list) { Say "  הרשימה המלאה, עם מקור ורישיון לכל פונט: $list" } else { Say '  מקור: https://culmus.sourceforge.io/ (לקרוא שם את תנאי הרישיון לפני שימוש).' }
        Say "  מה עושים: מורידים, פורסים, שמים את קובצי ה-ttf/otf ב-$FontsExtra, ומריצים שוב: -Stage 13"
        Warn 'לא נמצאו קובצי פונט בתיקייה. השלב לא סומן כבוצע. השפה החזותית עובדת גם עם הפונטים המצורפים.'
        return
    }
    $n = Install-UserFonts $FontsExtra
    $dstFonts = $null
    if (Test-Path $CfgFile) { $dstFonts = (Get-Content $CfgFile -Raw -Encoding UTF8 | ConvertFrom-Json).paths.fonts_dir }
    if ($dstFonts -and (Test-Path $dstFonts)) {
        foreach ($f in $files) { $t = Join-Path $dstFonts $f.Name; if (-not (Test-Path $t)) { Copy-Item $f.FullName $t } }
        Ok "$n פונטים הותקנו למשתמש והועתקו ל-$dstFonts"
    } else { Ok "$n פונטים הותקנו למשתמש"; Warn 'paths.fonts_dir לא קיים עדיין (שלב 8): אחרי שלב 8 להריץ שוב -Stage 13 -Force כדי להעתיק גם לתיקיית הפרויקט.' }
    Set-StageDone 13 "$n פונטים נוספים"
}

# ---------------------------------------------------------------------------
# שלב 14 (אופציונלי): מודל הפרדת הדוברים - דורש טוקן HuggingFace שהמשתמש מזין בעצמו
# ---------------------------------------------------------------------------
function Stage-14 {
    Say "`n== שלב 14 (אופציונלי): מודל הפרדת הדוברים ($DiarModel) ==" 'Cyan'
    $vpy = Join-Path $DevDir 'pyannote-venv\Scripts\python.exe'
    if (-not (Test-Path $vpy)) { Fail 'סביבת pyannote-venv חסרה (שלב 3)' }
    Say "  לפני השלב: 1) חשבון ב-huggingface.co. 2) לאשר את תנאי המודל בדף https://huggingface.co/$DiarModel . 3) ליצור טוקן קריאה (Settings > Access Tokens)."
    $setHere = $false
    if (-not $env:HF_TOKEN) {
        if (-not [Environment]::UserInteractive -or [Console]::IsInputRedirected) { Fail 'השלב הזה צריך חלון PowerShell רגיל (מזינים בו טוקן), או משתנה סביבה HF_TOKEN שהוגדר מראש. לא להריץ אותו דרך run-outside.ps1.' }
        $sec = Read-Host -AsSecureString '  הדביקו כאן את הטוקן של HuggingFace (לא מוצג ולא נשמר)'
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
        try { $env:HF_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
        $setHere = $true
    }
    try {
        if (-not $env:HF_TOKEN) { Fail 'לא הוזן טוקן' }
        # הטוקן עובר לפייתון רק דרך משתנה הסביבה של התהליך הזה: לא בשורת הפקודה, לא ביומן ולא בקובץ
        Run $vpy @('-c', "import os; from huggingface_hub import snapshot_download; print(snapshot_download('$DiarModel', token=os.environ['HF_TOKEN']))")
        Ok 'מודל הפרדת הדוברים ירד למטמון של HuggingFace'
    } finally {
        if ($setHere) { Remove-Item Env:\HF_TOKEN -ErrorAction SilentlyContinue }
    }
    Warn 'הטוקן לא נשמר. בזמן ריצה diarize.py צריך אותו שוב: משתנה הסביבה HF_TOKEN, או סוד בכספת ששמו רשום ב-secrets.names.huggingface_token (CONFIG-KEYS.md).'
    Set-StageDone 14 'מודל הפרדת דוברים'
}

# ---------------------------------------------------------------------------
# שלב 15 (אופציונלי): הסקילים החיצוניים הנלווים - המתקין מציג את הפקודות הרשמיות ובודק מה כבר מותקן
# ---------------------------------------------------------------------------
function Stage-15 {
    Say "`n== שלב 15 (אופציונלי): סקילים נלווים ==" 'Cyan'
    Say '  הסקילים האלה שייכים לפרויקטים אחרים ולא מצורפים לפלאגין. מתקינים אותם מהמקור, בפקודה הרשמית של כל אחד.'
    Say '  הפקודות נלקחו מה-README של כל ריפו. המתקין לא מריץ אותן בעצמו (חלקן פותחות בורר אינטראקטיבי): מריצים בחלון PowerShell רגיל, או בפקודת /plugin בתוך Claude Code.'
    $items = @(
        @{ n = 'HyperFrames (וידאו מ-HTML; Apache-2.0; דורש Node 22.19 ומעלה ו-FFmpeg)'; probe = 'hyperframes'
           c = @('claude plugin marketplace add heygen-com/hyperframes', 'claude plugin install hyperframes@hyperframes', 'או: npx skills add heygen-com/hyperframes') },
        @{ n = 'GSAP skills (אנימציה ב-GSAP; MIT)'; probe = 'gsap'
           c = @('npx skills add https://github.com/greensock/gsap-skills', 'או בתוך Claude Code: /plugin marketplace add greensock/gsap-skills') },
        @{ n = 'Motion design skill של LottieFiles (MIT)'; probe = 'motion-design'
           c = @('npx skills add LottieFiles/motion-design-skill') },
        @{ n = 'text-to-lottie של Diffusion Studio (MIT)'; probe = 'lottie'
           c = @('npx skills add diffusionstudio/lottie') },
        @{ n = 'סקילי האנימציה של Emil Kowalski (MIT)'; probe = 'emil'
           c = @('בתוך Claude Code: /plugin marketplace add emilkowalski/skills', 'ואז: /plugin install emil@emilkowalski', 'או: npx skills@latest add emilkowalski/skills') }
    )
    $roots = @((Join-Path $env:USERPROFILE '.claude\skills'), (Join-Path $env:USERPROFILE '.claude\plugins\cache'), (Join-Path $env:USERPROFILE '.agents\skills'))
    $found = 0
    foreach ($it in $items) {
        $hit = $null
        foreach ($r in $roots) {
            if (-not (Test-Path $r)) { continue }
            $hit = Get-ChildItem $r -Directory -Recurse -Depth 3 -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "*$($it.probe)*" -and $_.FullName -notlike "$PkgRoot*" -and $_.FullName -notlike '*hebrew-video-studio*' } | Select-Object -First 1
            if ($hit) { break }
        }
        if ($hit) { $found++; Ok "$($it.n): נמצא ($($hit.FullName))" }
        else {
            Say "  $($it.n): לא נמצא. התקנה:"
            foreach ($c in $it.c) { Say "      $c" 'White' }
        }
    }
    Say '  ספריית GSAP עצמה (gsap.min.js) לא מצורפת לפלאגין. היא ברישיון "no charge" של GreenSock (לא רישיון קוד פתוח רגיל): https://gsap.com/standard-license . טוענים אותה מ-https://cdn.jsdelivr.net/npm/gsap@3/dist/gsap.min.js או מתקינים ב-npm.'
    Warn 'סקיל חדש נטען רק אחרי הפעלה מחדש של Claude. הזיהוי כאן הוא לפי שם תיקייה בלבד, לא בדיקה שהסקיל עובד.'
    if ($found -eq $items.Count) { Set-StageDone 15 'סקילים נלווים נמצאו' } else { Say "  נמצאו $found מתוך $($items.Count). השלב יסומן כבוצע כשכולם יימצאו (לא חובה: הצינור הבסיסי לא תלוי בהם)." }
}

# ---------------------------------------------------------------------------
$names = @{
    1 = 'כלי בסיס (git, פייתון 3.12 ו-3.10, ffmpeg, Node, aria2)'
    2 = 'חבילות הפייתון של הצינור + בדיקת כרטיס המסך'
    3 = 'סביבת כרטיס המסך: הפרדת דוברים והפרדת קול'
    4 = 'הסרת כתוביות צרובות'
    5 = 'כלי הרצה (HyperFrames, Claude CLI, ניקוי רעש, הגדלה)'
    6 = 'פונטים'
    7 = 'הקישור הקבוע לפלאגין'
    8 = 'קובץ ההגדרות ותיקיות (פרויקט, אפיקים)'
    9 = 'מודל התמלול העברי'
    10 = 'בדיקות קבלה'
    11 = 'משימות מתוזמנות (כבויות)'
    12 = 'מודל MODNet (כותרת מאחורי הדובר)'
    13 = 'פונטים שלא מצורפים (רישיון GPL)'
    14 = 'מודל הפרדת הדוברים (טוקן HuggingFace)'
    15 = 'סקילים נלווים (HyperFrames, GSAP, Lottie, אנימציה)'
}
$LastCore = 11
$LastStage = 15
function Show-Status {
    Say "`n== מצב ההתקנה ==" 'Cyan'
    $s = Get-State
    foreach ($n in 1..$LastStage) {
        if ($n -eq ($LastCore + 1)) { Say '  -- אופציונלי (לא חלק מ-all) --' 'DarkGray' }
        if ($s.PSObject.Properties.Name -contains "stage$n") { Say ("  [בוצע {0}] שלב {1}: {2}  ({3})" -f $s."stage$n".done, $n, $names[$n], $s."stage$n".note) 'Green' }
        else { Say ("  [נשאר]            שלב {0}: {1}" -f $n, $names[$n]) }
    }
    $lt = Get-LinkTarget
    if (-not $lt) { Say "  הקישור הקבוע: לא קיים ($LinkPath)" 'Yellow' }
    elseif ($lt -ieq $PkgRoot.TrimEnd('\')) { Say "  הקישור הקבוע: תקין ($LinkPath -> $lt)" 'Green' }
    else { Say "  הקישור הקבוע: מצביע ל-$lt, והמתקין הזה רץ מ-$PkgRoot. לרענון: -Stage 7 -Force" 'Yellow' }
    if (Test-Path $CfgFile) { Say "  קובץ ההגדרות: $CfgFile" } else { Say '  קובץ ההגדרות: עוד לא נוצר (שלב 8)' }
    Say "  יומן: $LogFile"
}
function Invoke-Stage($n) {
    if ((Test-StageDone $n) -and -not $Force) { Say ("`nשלב {0} כבר בוצע, מדלג (להרצה חוזרת: -Force)" -f $n) 'DarkGray'; return }
    & "Stage-$n"
}

switch -Regex ($Stage) {
    '^status$' { Show-Status; break }
    '^check$'  { [void](Stage-Check); break }
    '^all$'    {
        $p = Stage-Check
        if ($p -gt 0 -and -not $Force) { Say "`nעוצר: יש בעיות בבדיקת המחשב. לטפל בהן, או להריץ עם -Force אם הן מובנות ומקובלות." 'Yellow'; break }
        foreach ($n in 1..$LastCore) { Invoke-Stage $n }
        Show-Status
        Say "`n  שלבים אופציונליים: -Stage 12 (MODNet), 13 (פונטים נוספים), 14 (הפרדת דוברים), 15 (סקילים נלווים)."
        break
    }
    '^\d+$'    { $n = [int]$Stage; if ($n -lt 1 -or $n -gt $LastStage) { Say "שלב לא קיים (1-$LastStage)" 'Red' } else { Invoke-Stage $n }; break }
    default    { Say "שימוש: -Stage check | status | all | <מספר שלב 1-$LastStage>   [-Force]" 'Yellow' }
}
