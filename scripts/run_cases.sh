#!/usr/bin/env bash
# Re-generate the three reference reports under reports/.
set -euo pipefail
cd "$(dirname "$0")/.."

DISPLAY="${DISPLAY:-:1}"
export DISPLAY

for key in normal marginal violation; do
  project="$(find "cases/$key" -maxdepth 1 -name '*.eprj3' -print -quit)"
  if [ -z "$project" ]; then
    echo "missing case project: cases/$key/*.eprj3" >&2
    exit 1
  fi
  python3 -m margin_sentinel.cli scan \
    --project "$project" \
    --config configs/default.json \
    --out reports \
    --report-name "$key" \
    --llm none \
    --display "$DISPLAY"
done
