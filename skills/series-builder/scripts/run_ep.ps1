# run_ep.ps1 <key> [-NoVideo] [-SkipCap] [-Work <dir>] [-Keep]  - עטיפה ל-run_ep.py (PowerShell). תיקיית העבודה: -Work או $env:SERIES_WORK
param(
    [Parameter(Mandatory = $true)][string]$Key,
    [string]$Work,
    [switch]$NoVideo,
    [switch]$SkipCap,
    [switch]$Keep,
    [int]$Procs = 4
)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$a = @('-I', '-X', 'utf8', (Join-Path $here 'run_ep.py'), $Key, '--procs', $Procs)
if ($Work) { $a += @('--work', $Work) }
if ($NoVideo) { $a += '--novideo' }
if ($SkipCap) { $a += '--skipcap' }
if ($Keep) { $a += '--keep' }
& python @a
exit $LASTEXITCODE
