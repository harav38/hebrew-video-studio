# Sends one video by public URL to the reels upload WhatsApp group (whatsapp.groups.reels_upload) from the send session.
# WAHA rejects request bodies over ~50MB (413), so large files are passed as a URL on the public files server (server.public_files_base_url).
# All values come from the video config file: $env:VIDEO_CONFIG, or %USERPROFILE%\.claude\video-config\config.json.
# Usage: send_url.ps1 -Url https://<files server>/<dir>/<file>.mp4 -CaptionFile C:\path\caption.txt [-Mode video|file] [-Name x.mp4] [-Group <chatId>] [-Session <name>]
param([Parameter(Mandatory=$true)][string]$Url, [Parameter(Mandatory=$true)][string]$CaptionFile, [string]$Mode = 'video', [string]$Name = 'reel.mp4',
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
  $ep = 'sendVideo'; if ($Mode -eq 'file') { $ep = 'sendFile' }
  $obj = @{ session = $Session; chatId = $Group; file = @{ mimetype = 'video/mp4'; filename = $Name; url = $Url }; caption = $cap }
  $bytes = [Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 5))
  $r = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$waha/api/$ep" -Headers $hdr -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 600
  "status: $($r.StatusCode) ($ep) $Name"
} catch { "error: $($_.Exception.GetType().Name) $($_.Exception.Response.StatusCode.value__) $($_.Exception.Message)" }
finally { $k = $null; $hdr = $null; $bytes = $null }
