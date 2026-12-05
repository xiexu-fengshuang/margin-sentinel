#!/usr/bin/env bash
# Reproduce the EDA-Pager real-case review (download -> import -> scan).
#
# The upstream project is GPL 3.0 but the OSHWHub API reports
# allow_reprint=false, so this script keeps the source under the ignored
# real-cases/downloads/ tree and never commits it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DL="$ROOT/real-cases/downloads"
ZIP="$DL/eda-pager.zip"
URL="https://image.lceda.cn/oshwhub/project/attachments/767338361df04355b444ff52186ffc18.zip"
IMPORT_DIR="/home/user/LCEDA-Pro/projects/real-eda-pager"
TARGET="$ROOT/real-cases/eda-pager/EDA-Pager.eprj3"

mkdir -p "$DL"
if [[ ! -f "$ZIP" ]]; then
  echo "downloading $URL"
  curl -4 -L --retry 3 --max-time 300 -o "$ZIP" "$URL"
fi
if [[ ! -d "$DL/eda-pager" ]]; then
  unzip -q -o "$ZIP" -d "$DL/eda-pager"
fi

EPRO2="$(find "$DL/eda-pager" -name '*.epro2' -print -quit)"
if [[ -z "$EPRO2" ]]; then
  echo "no .epro2 found under $DL/eda-pager" >&2
  exit 1
fi

# The editor runs as the non-root user and reads files from its home tree;
# stage a copy there so non-ASCII paths under /data do not break the API.
STAGE="/home/user/margin-real-import"
mkdir -p "$STAGE"
EPRO2_STAGED="$STAGE/$(basename "$EPRO2")"
cp -f "$EPRO2" "$EPRO2_STAGED"
chmod 644 "$EPRO2_STAGED"

rm -rf "$IMPORT_DIR"
cd "$ROOT"
python3 - "$EPRO2_STAGED" "$IMPORT_DIR" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, ".")
from margin_sentinel.eda import EdaClient

epro2, folder = sys.argv[1], sys.argv[2]
eda = EdaClient()
session = eda.open_editor()
try:
    result = eda.invoke(
        session,
        Path("scripts/import_project.js").resolve(),
        {"path": epro2, "folderPath": folder, "fileType": "EasyEDA Pro"},
        timeout_s=180,
    )
    print(result)
finally:
    eda.close_session(session)
PY

rm -rf "$TARGET"
cp -a "$IMPORT_DIR/EDA-Pager" "$TARGET"

python3 -m margin_sentinel.cli scan \
  --project "$TARGET" \
  --config "$ROOT/configs/eda-pager.json" \
  --out "$ROOT/real-cases/eda-pager/reports" \
  --report-name eda-pager-mapped \
  --work-root /home/user/margin-work \
  --redact
