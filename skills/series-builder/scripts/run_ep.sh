#!/bin/bash
# run_ep.sh <key> [novideo|skipcap] [more run_ep.py flags]  - עטיפה ל-run_ep.py (Git Bash). תיקיית העבודה: SERIES_WORK או --work
HERE="$(cd "$(dirname "$0")" && pwd)"
K="$1"; shift
MODE=""
case "$1" in
  novideo) MODE="--novideo"; shift ;;
  skipcap) MODE="--skipcap"; shift ;;
esac
python -I -X utf8 "$HERE/run_ep.py" "$K" $MODE "$@"
