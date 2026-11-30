#!/usr/bin/env bash
# universal-downloader helper
# Based on the universal-downloader skill from github.com/hiyabh/claude-video-skills.
# Adapted for the hebrew-video-studio plugin and included with full credit (see NOTICE.md) (see NOTICE.md).
#
# Usage: ./download.sh <URL> [video|audio|playlist|subs|file|images]
# Default mode: video
#
# Only for content you own or have permission to download.
# TLS certificate verification stays ON. Set HVS_INSECURE_SSL=1 only on a network that
# inspects traffic and replaces certificates, and only if you understand the risk.

set -e

URL="${1:-}"
MODE="${2:-video}"
ROOT="${HOME}/Downloads/web"
ARCHIVE="${ROOT}/.archive.txt"

if [[ -z "$URL" ]]; then
  echo "Usage: $0 <URL> [video|audio|playlist|subs|file|images]"
  exit 1
fi

YTDLP=(python -m yt_dlp)
YT_TLS=()
CURL_TLS=()
GDL_TLS=()
if [[ "${HVS_INSECURE_SSL:-0}" == "1" ]]; then
  echo "WARNING: TLS certificate verification is OFF (HVS_INSECURE_SSL=1)." >&2
  YT_TLS=(--no-check-certificates)
  CURL_TLS=(--insecure)
  GDL_TLS=(--no-check-certificate)
fi

mkdir -p "$ROOT/$MODE"
cd "$ROOT/$MODE"

case "$MODE" in
  video)
    "${YTDLP[@]}" "${YT_TLS[@]}" \
      -f "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[height<=720]" \
      --merge-output-format mp4 \
      -o "%(title).200B [%(id)s].%(ext)s" \
      --download-archive "$ARCHIVE" \
      "$URL"
    ;;
  audio)
    "${YTDLP[@]}" "${YT_TLS[@]}" \
      -x --audio-format mp3 --audio-quality 0 \
      -o "%(title).200B [%(id)s].%(ext)s" \
      --download-archive "$ARCHIVE" \
      "$URL"
    ;;
  playlist)
    "${YTDLP[@]}" "${YT_TLS[@]}" \
      -o "%(playlist_title)s/%(playlist_index)03d - %(title).150B [%(id)s].%(ext)s" \
      --download-archive "$ARCHIVE" \
      --yes-playlist \
      "$URL"
    ;;
  subs)
    "${YTDLP[@]}" "${YT_TLS[@]}" \
      --write-subs --write-auto-subs --sub-langs "he,en.*,iw" \
      --convert-subs srt --skip-download \
      -o "%(title).200B [%(id)s].%(ext)s" \
      "$URL"
    ;;
  file)
    curl -L -O "${CURL_TLS[@]}" --retry 5 --retry-delay 2 "$URL"
    ;;
  images)
    command -v gallery-dl >/dev/null 2>&1 || { echo "gallery-dl missing. python -m pip install gallery-dl"; exit 2; }
    gallery-dl "${GDL_TLS[@]}" "$URL"
    ;;
  *)
    echo "Unknown mode: $MODE"
    exit 3
    ;;
esac

echo ""
echo "=== Saved to: $ROOT/$MODE/ ==="
ls -lh "$ROOT/$MODE/" | tail -5
