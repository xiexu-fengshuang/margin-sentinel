#!/usr/bin/env python3
"""Build the three deterministic .eprj3 validation projects with lceda-pro.

The projects are created headlessly through the editor's extension API and then
copied into ``cases/<name>/``. Re-running with --force replaces them.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from margin_sentinel.eda import EdaClient  # noqa: E402

CASES = {
    "normal": {
        "friendly": "MarginNormal",
        "name": "margin-normal",
        "description": "5V rail, 1k/10k bleeder resistors and 100nF decoupling capacitor",
        "expected": {"verdict": "pass", "violation": 0, "critical": 0, "unknown": 0},
        "components": [
            {"ref": "C1", "device": "CC0603KRX7R9BB104", "x": 650, "y": 610, "nets": {"1": "GND", "2": "VCC_5V"}},
            {"ref": "R1", "device": "0603WAF1001T5E", "x": 400, "y": 610, "nets": {"1": "GND", "2": "VCC_5V"}},
            {"ref": "R2", "device": "0603WAF1002T5E", "x": 400, "y": 810, "nets": {"1": "GND", "2": "VCC_5V"}},
        ],
    },
    "marginal": {
        "friendly": "MarginMarginal",
        "name": "margin-marginal",
        "description": "40V rail with a 50V capacitor exactly at the 80% derating threshold",
        "expected": {"verdict": "warn", "violation": 0, "critical": 1, "unknown": 0},
        "components": [
            {"ref": "C1", "device": "CC0603KRX7R9BB104", "x": 650, "y": 610, "nets": {"1": "GND", "2": "VIN_40V"}},
            {"ref": "R1", "device": "0603WAF1003T5E", "x": 400, "y": 610, "nets": {"1": "GND", "2": "VIN_40V"}},
            {"ref": "R2", "device": "0603WAF1003T5E", "x": 400, "y": 810, "nets": {"1": "GND", "2": "VIN_40V"}},
        ],
    },
    "violation": {
        "friendly": "MarginViolation",
        "name": "margin-violation",
        "description": "48V rail with 50V capacitor and 1k/100mW resistor, plus an unmapped sense net",
        "expected": {"verdict": "fail", "violation": 1, "critical": 1, "unknown": 2},
        "components": [
            {"ref": "C1", "device": "CC0603KRX7R9BB104", "x": 650, "y": 610, "nets": {"1": "GND", "2": "VIN_48V"}},
            {"ref": "R1", "device": "0603WAF1001T5E", "x": 400, "y": 610, "nets": {"1": "GND", "2": "VIN_48V"}},
            {"ref": "R3", "device": "0603WAF1003T5E", "x": 400, "y": 810, "nets": {"1": "GND"}, "dangling": ["2"]},
        ],
    },
}


def project_dir(friendly: str) -> Path:
    return Path("/home/user/LCEDA-Pro/projects") / friendly


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="replace existing case projects")
    parser.add_argument("--only", choices=sorted(CASES), help="build a single case")
    args = parser.parse_args()

    eda = EdaClient()
    version = eda.version()
    session = eda.open_editor()
    suffix = datetime.now().strftime("%m%d%H%M%S")
    built = []
    try:
        for key, spec in CASES.items():
            if args.only and key != args.only:
                continue
            target = ROOT / "cases" / key
            existing = list(target.glob("*.eprj3"))
            if existing and not args.force:
                print(f"[skip] {key}: {existing[0]} exists (use --force)")
                continue
            friendly = f"{spec['friendly']}{suffix}"
            project_name = f"{spec['name']}-{suffix}"
            src = project_dir(friendly)
            if src.exists():
                shutil.rmtree(src)
            if target.exists():
                shutil.rmtree(target)

            result = eda.invoke(
                session,
                ROOT / "scripts" / "build_case.js",
                {
                    "friendly": friendly,
                    "name": project_name,
                    "description": spec["description"],
                    "components": spec["components"],
                },
                timeout_s=180,
            )

            if not src.exists():
                raise RuntimeError(f"project folder not found after build: {src}")
            target.mkdir(parents=True, exist_ok=True)
            dest = target / f"{friendly}.eprj3"
            shutil.copytree(src, dest)
            for path in target.rglob("*"):
                path.chmod(0o755 if path.is_dir() else 0o644)
            (target / "case.json").write_text(
                json.dumps(
                    {
                        "key": key,
                        "friendly": friendly,
                        "rail": spec["components"][0]["nets"].get("2"),
                        "description": spec["description"],
                        "expected": spec["expected"],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            nets = []
            for comp in result.get("placed", []):
                for wire in comp.get("wires", []):
                    if wire.get("net"):
                        nets.append(wire["net"])
            built.append({"case": key, "project": str(dest), "nets": sorted(set(nets))})
            print(f"[ok] {key}: {dest} nets={sorted(set(nets))}")
    finally:
        eda.close_session(session)

    print(json.dumps({"eda": version, "built": built}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
