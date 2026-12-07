#!/usr/bin/env python3
"""Add one real public project to ``real-cases/`` in a single run.

Run this on the Linux machine that has ``lceda-pro`` (the headless export is
Linux-only). Everything it produces afterwards (redacted reports, the labels
sheet) can be reviewed and summarised on any machine.

Steps performed:

1. scan the ``.eprj3`` project twice with the live editor and keep the
   exported netlists/BOMs of every schematic page: once with the default
   config (no rail mapping -> baseline) and, when ``--config`` is given, once
   with that config (the confirmed rail mapping);
2. write redacted reports to ``real-cases/<name>/reports/`` and copy the raw
   exports to ``real-cases/<name>/exports/`` (ignored by git: they contain the
   upstream design);
3. write ``real-cases/<name>/source.json`` with the run metadata;
4. write a blank labels sheet ``real-cases/<name>/labels/<name>.csv``.

Usage:
    python3 scripts/add_real_case.py \\
        --project /path/to/Board.eprj3 --name board \\
        --config configs/board.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.pipeline import scan_project  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "false_positive_report", ROOT / "scripts" / "false_positive_report.py"
)
if _spec is None or _spec.loader is None:  # pragma: no cover
    raise RuntimeError("cannot load scripts/false_positive_report.py")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
init_labels = _module.init_labels


def _copy_exports(work_root: Path, exports_dir: Path) -> list[str]:
    """Copy exported netlists and BOMs from every run directory; return names."""
    exports_dir.mkdir(parents=True, exist_ok=True)
    copied: list[str] = []
    for run_dir in sorted(p for p in work_root.iterdir() if p.is_dir()):
        source = run_dir / "exports"
        if not source.is_dir():
            continue
        for path in sorted(source.iterdir()):
            if path.is_file() and (path.name.endswith("_netlist.enet") or path.name.endswith("_bom.csv")):
                shutil.copy2(path, exports_dir / path.name)
                copied.append(path.name)
    return copied


def add_real_case(
    project: Path,
    name: str,
    config: Path | None,
    out_root: Path = ROOT / "real-cases",
    eda_user: str = "user",
    display: str = ":1",
    redact: bool = True,
) -> dict[str, Any]:
    project = Path(project)
    case_dir = out_root / name
    reports_dir = case_dir / "reports"
    work_root = case_dir / "work"
    shutil.rmtree(work_root, ignore_errors=True)
    work_root.mkdir(parents=True, exist_ok=True)

    runs: dict[str, Path | None] = {"default": None}
    if config is not None:
        runs["mapped"] = Path(config)
    report_paths: list[Path] = []
    summaries: dict[str, Any] = {}
    try:
        for key, config_path in runs.items():
            result = scan_project(
                project=project,
                config_path=config_path,
                out_dir=reports_dir,
                report_name=f"{name}-{key}",
                redact=redact,
                keep_work=True,
                work_root=work_root,
                eda_user=eda_user,
                display=display,
            )
            summaries[key] = result["report"]["summary"]
            report_paths.append(Path(result["json_path"]))
        exports = _copy_exports(work_root, case_dir / "exports")
    finally:
        # the raw project copies are large and must never be committed
        shutil.rmtree(work_root, ignore_errors=True)

    source = {
        "name": name,
        "project": project.name,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "redacted": redact,
        "runs": {key: {"config": str(path) if path else "default", **summaries[key]} for key, path in runs.items()},
        "exports": exports,
        "source_url": "",
        "license": "",
        "allow_reprint": None,
        "note": "Fill source_url, license and allow_reprint before publishing the reports.",
    }
    (case_dir / "source.json").write_text(json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
    labels_path = case_dir / "labels" / f"{name}.csv"
    rows = init_labels(report_paths, labels_path)
    return {"case_dir": case_dir, "reports": [str(p) for p in report_paths], "exports": exports, "labels": str(labels_path), "label_rows": rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project", required=True, type=Path, help="the converted .eprj3 folder project")
    parser.add_argument("--name", required=True, help="case name used for folders and report file names")
    parser.add_argument("--config", type=Path, help="config with the confirmed rail mapping (optional)")
    parser.add_argument("--eda-user", default="user")
    parser.add_argument("--display", default=":1")
    parser.add_argument("--no-redact", action="store_true", help="keep component tables in the reports (only for projects that allow reprinting)")
    args = parser.parse_args(argv)
    try:
        result = add_real_case(
            args.project, args.name, args.config, eda_user=args.eda_user, display=args.display, redact=not args.no_redact
        )
    except (RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
