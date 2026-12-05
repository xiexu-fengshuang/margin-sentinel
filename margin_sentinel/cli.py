"""margin-sentinel command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .eda import EdaClient, EdaError
from .pipeline import scan_project


def _parse_rails(items: list[str] | None) -> dict[str, float]:
    rails: dict[str, float] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"--rail expects NET=VOLT, got {item!r}")
        net, value = item.split("=", 1)
        net = net.strip()
        if not net:
            raise ValueError(f"--rail has an empty net name: {item!r}")
        try:
            rails[net] = float(value)
        except ValueError as exc:
            raise ValueError(f"--rail voltage is not a number: {item!r}") from exc
    return rails


def _cmd_scan(args: argparse.Namespace) -> int:
    result = scan_project(
        project=Path(args.project),
        config_path=Path(args.config) if args.config else None,
        out_dir=Path(args.out),
        llm_mode=args.llm,
        llm_responses=Path(args.llm_responses) if args.llm_responses else None,
        llm_requests_out=Path(args.llm_requests_out) if args.llm_requests_out else None,
        eda_user=args.eda_user,
        display=args.display,
        work_root=Path(args.work_root) if args.work_root else None,
        keep_work=args.keep_work,
        report_name=args.report_name,
        rewrite_suggestions=args.rewrite_suggestions,
        rail_overrides=_parse_rails(args.rail),
        redact=args.redact,
    )
    report = result["report"]
    summary = report["summary"]
    payload = {
        "ok": True,
        "verdict": summary["verdict"],
        "summary": summary,
        "json": str(result["json_path"]),
        "markdown": str(result["markdown_path"]),
        "llm": report["llm"],
        "warnings": report["warnings"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.print_markdown:
        print(result["markdown"])

    fail_on = args.fail_on
    if fail_on == "violation" and summary["by_severity"]["violation"]:
        return 1
    if fail_on == "critical" and (summary["by_severity"]["violation"] or summary["by_severity"]["critical"]):
        return 1
    if fail_on in ("unknown", "incomplete") and summary["by_severity"]["unknown"]:
        return 1
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    client = EdaClient(user=args.eda_user, display=args.display)
    try:
        version = client.version()
        doctor = client.doctor()
    except EdaError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"ok": True, "version": version, "doctor": doctor}, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="margin-sentinel",
        description="裕量哨兵：嘉立创 EDA 专业版原理图电气安全裕量审查",
    )
    parser.add_argument("--version", action="version", version=f"margin-sentinel {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan one .eprj3 project and write JSON/Markdown reports")
    scan.add_argument("--project", required=True, help="path to an .eprj3 folder project")
    scan.add_argument("--config", help="rules config JSON (default: configs/default.json)")
    scan.add_argument("--out", default="reports", help="output directory (default: reports)")
    scan.add_argument("--report-name", help="base file name without extension")
    scan.add_argument(
        "--llm",
        default="none",
        choices=["none", "fixture", "openai", "host"],
        help="LLM adapter mode (default: none)",
    )
    scan.add_argument("--llm-responses", help="host/openai response bundle path (host mode)")
    scan.add_argument("--llm-requests-out", help="write host-mode extraction requests to this JSON file")
    scan.add_argument(
        "--rail",
        action="append",
        metavar="NET=VOLT",
        help="map a net name (including auto names like $1N17) to a voltage; repeatable",
    )
    scan.add_argument(
        "--rewrite-suggestions",
        action="store_true",
        help="let the adapter rewrite remediation text for non-pass findings",
    )
    scan.add_argument(
        "--redact",
        action="store_true",
        help="omit component table, net map, unmapped nets and config rail mappings (for projects that forbid reprinting)",
    )
    scan.add_argument("--eda-user", default="user", help="OS user that runs lceda-pro (default: user)")
    scan.add_argument("--display", default=":1", help="X display for the headless editor (default: :1)")
    scan.add_argument("--work-root", help="directory for temporary project copies")
    scan.add_argument("--keep-work", action="store_true", help="keep the temporary project copy and exports")
    scan.add_argument("--print-markdown", action="store_true", help="print the Markdown report to stdout")
    scan.add_argument(
        "--fail-on",
        default="never",
        choices=["never", "violation", "critical", "unknown", "incomplete"],
        help=(
            "exit code policy (default: never). violation: any violation; critical: violation or critical; "
            "unknown/incomplete: any unknown item. Note that incomplete designs are common when library "
            "ratings are missing, so unknown is intentionally opt-in."
        ),
    )
    scan.set_defaults(func=_cmd_scan)

    doctor = sub.add_parser("doctor", help="check the lceda-pro CLI environment")
    doctor.add_argument("--eda-user", default="user")
    doctor.add_argument("--display", default=":1")
    doctor.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (EdaError, ValueError, RuntimeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
