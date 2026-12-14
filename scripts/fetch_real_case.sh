#!/usr/bin/env bash
# Reproduce EDA-Pager without removing or replacing any existing EDA project.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

ARCHIVE=real-cases/downloads/eda-pager.zip
URL="https://image.lceda.cn/oshwhub/project/attachments/767338361df04355b444ff52186ffc18.zip"
PROJECT=real-cases/eda-pager/EDA-Pager.eprj3
if [[ "$(id -u)" == 0 ]]; then
  DEFAULT_ROOT=/home/user/LCEDA-Pro/projects
else
  DEFAULT_ROOT="$HOME/LCEDA-Pro/projects"
fi
WORK_ROOT="${MARGIN_EDA_WORK_ROOT:-$DEFAULT_ROOT}"

if [[ ! -d "$PROJECT" ]]; then
  mkdir -p real-cases/downloads
  if [[ ! -f "$ARCHIVE" ]]; then
    curl -fL --retry 3 --max-time 300 --remove-on-error -o "$ARCHIVE" "$URL"
  fi
  python3 scripts/import_pager.py --archive "$ARCHIVE" --work-root "$WORK_ROOT"
else
  echo "Reusing local project $PROJECT. To import a fresh copy use scripts/import_pager.py --output."
fi

python3 -m margin_sentinel.cli scan \
  --project "$PROJECT" --config configs/eda-pager.json --redact \
  --work-root "$WORK_ROOT" --out demo/out/eda-pager --report-name eda-pager-mapped
