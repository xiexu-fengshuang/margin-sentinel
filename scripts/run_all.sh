#!/usr/bin/env bash
# Start Xvfb on the requested display if needed, then run the test suite.
set -euo pipefail
cd "$(dirname "$0")/.."

DISPLAY="${DISPLAY:-:1}"
export DISPLAY
socket="/tmp/.X11-unix/X${DISPLAY#:}"
if [ ! -S "$socket" ]; then
  if ! command -v Xvfb >/dev/null 2>&1; then
    echo "Xvfb is required for headless lceda-pro tests" >&2
    exit 1
  fi
  Xvfb "$DISPLAY" -screen 0 1920x1080x24 -ac +extension GLX +render -noreset -nolisten tcp \
    >/tmp/margin-sentinel-xvfb.log 2>&1 &
  for _ in $(seq 1 25); do
    [ -S "$socket" ] && break
    sleep 0.2
  done
fi

exec python3 -m pytest "$@"
