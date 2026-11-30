# Sends one video to the reels upload WhatsApp group (whatsapp.groups.reels_upload) from the send session (whatsapp.session_send).
# All values come from the video config file: $env:VIDEO_CONFIG, or %USERPROFILE%\.claude\video-config\config.json.
# Usage: send_to_group.ps1 -File C:\path\video.mp4 -CaptionFile C:\path\caption.txt [-Mode video|file] [-Name reel.mp4] [-Group <chatId>] [-Session <name>]
# Mode video = plays inline (sendVideo). Mode file = sent as a document, WhatsApp does not touch the quality (sendFile).
# The key is read from the vault at run time and never printed. Caption file must be UTF-8.
param([Parameter(Mandatory=$true)][string]$File, [Parameter(Mandatory=$true)][string]$CaptionFile, [string]$Mode = 'video', [string]$Name = 'reel.mp4',
      [string]$Group = '', [string]$Session = '')
try {
  $cfgPath = $env:VIDEO_CONFIG; if (-not $cfgPath) { $cfgPath = Join-Path $env:USERPROFILE '.claude\video-config\config.json' }
  if (-not (Test-Path $cfgPath)) { throw "config file not found: $cfgPath" }
  $cfg = [IO.File]::ReadAllText($cfgPath, [Text.Encoding]::UTF8) | ConvertFrom-Json
  if (-not $Group) { $Group = [string]$cfg.whatsapp.groups.reels_upload }
  if (-not $Session) { $Session = [string]$cfg.whatsapp.session_send }
  $waha = ([string]$cfg.whatsapp.waha_base_url).TrimEnd('/')
  $keyName = [string]$cfg.secrets.names.waha_api_key_send
  if ($Session -eq [string]$cfg.whatsapp.session_read -and $Session -ne [string]$cfg.whatsapp.session_send) { $keyName = [string]$cfg.secrets.names.waha_api_key_read }
  if (-not ($Group -and $Session -and $waha -and $keyName)) { throw 'missing config: whatsapp.groups.reels_upload / whatsapp.session_send / whatsapp.waha_base_url / secrets.names.waha_api_key_send' }
  $sec = [Environment]::ExpandEnvironmentVariables([string]$cfg.secrets.local_cache_dir); if (-not $sec) { $sec = Join-Path $env:USERPROFILE '.claude-secrets' }
  $tokFile = [string]$cfg.secrets.vault_token_file; if (-not $tokFile) { $tokFile = 'vault-token.txt' }
  $bws = [string]$cfg.secrets.bws_exe; if (-not $bws) { $bws = Join-Path $sec 'bws\bws.exe' }
  $env:BWS_ACCESS_TOKEN = (Get-Content (Join-Path $sec $tokFile) -Raw).Trim()
  $all = (& $bws secret list -o json | ConvertFrom-Json)
  $k = $null; foreach ($s in $all) { if ($s.key -eq $keyName) { $k = [string]$s.value } }
  $all = $null; Remove-Item Env:BWS_ACCESS_TOKEN -ErrorAction SilentlyContinue
  if (-not $k) { throw "secret $keyName not found in the vault" }
  $hdr = @{ 'X-Api-Key' = $k; 'User-Agent' = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0' }
  $cap = [IO.File]::ReadAllText($CaptionFile, [Text.Encoding]::UTF8)
  $capJson = ($cap | ConvertTo-Json)
  $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($File))
  $ep = 'sendVideo'; if ($Mode -eq 'file') { $ep = 'sendFile' }
  $head = @{ session = $Session; chatId = $Group } | ConvertTo-Json -Compress
  $sb = New-Object Text.StringBuilder
  [void]$sb.Append($head.TrimEnd('}') + ',"file":{"mimetype":"video/mp4","filename":' + ($Name | ConvertTo-Json) + ',"data":"')
  [void]$sb.Append($b64); $b64 = $null
  [void]$sb.Append('"},"caption":' + $capJson + '}')
  $bytes = [Text.Encoding]::UTF8.GetBytes($sb.ToString()); $sb = $null
  "body MB: $([int]($bytes.Length / 1MB))"
  $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$waha/api/$ep" -Headers $hdr -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 600
  "status: $($r.StatusCode) ($ep)"
} catch { "error: $($_.Exception.GetType().Name) $($_.Exception.Response.StatusCode.value__) $($_.Exception.Message)" }
finally { $k = $null; $hdr = $null; $bytes = $null }
