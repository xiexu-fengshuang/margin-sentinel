"""margin-sentinel command line interface."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from . import __version__
from .eda import EdaClient, EdaError
from .llm import list_vendors, llm_modes
from .pipeline import scan_netlist, scan_project
from .schematic import locate
from .recheck import recheck
from .triage import triage
from .study import BASE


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
            voltage = float(value)
        except ValueError as exc:
            raise ValueError(f"--rail voltage is not a number: {item!r}") from exc
        if not math.isfinite(voltage):
            raise ValueError(f"--rail voltage must be finite: {item!r}")
        if net in rails:
            raise ValueError(f"duplicate --rail for {net}")
        rails[net] = voltage
    return rails


def _cmd_scan(args: argparse.Namespace) -> int:
    if bool(args.project) == bool(args.netlist):
        raise ValueError("specify exactly one of --project (live EDA) or --netlist (offline)")
    if args.board is not None and not args.project:
        raise ValueError("--board requires --project")
    if args.schematic and not args.project:
        raise ValueError("--schematic requires --project")
    if args.bom and not args.netlist:
        raise ValueError("--bom is only valid together with --netlist")

    if args.llm == "codex" and args.rewrite_suggestions:
        raise ValueError("codex only extracts ratings; omit --rewrite-suggestions")
    common = dict(
        config_path=Path(args.config) if args.config else None,
        out_dir=Path(args.out),
        llm_mode=args.llm,
        datasheets=Path(args.datasheets) if args.datasheets else None,
        report_name=args.report_name,
        rewrite_suggestions=args.rewrite_suggestions,
        rail_overrides=_parse_rails(args.rail),
        redact=args.redact,
        display_path=args.project or args.netlist,
        llm_model=args.llm_model,
        llm_base_url=args.llm_base_url,
        llm_api_key_env=args.llm_api_key_env,
        disable_topology=args.no_topology,
        review=args.review,
        study_path=Path(args.study) if args.study else None,
    )
    if args.netlist:
        result = scan_netlist(
            netlist=Path(args.netlist),
            bom=Path(args.bom) if args.bom else None,
            llm_responses=Path(args.llm_responses) if args.llm_responses else None,
            llm_requests_out=Path(args.llm_requests_out) if args.llm_requests_out else None,
            **common,
        )
    else:
        result = scan_project(
            project=Path(args.project),
            schematic=args.schematic,
            board=args.board,
            llm_responses=Path(args.llm_responses) if args.llm_responses else None,
            llm_requests_out=Path(args.llm_requests_out) if args.llm_requests_out else None,
            eda_user=args.eda_user,
            display=args.display,
            eda_binary=args.eda_binary,
            work_root=Path(args.work_root) if args.work_root else None,
            keep_work=args.keep_work,
            **common,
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
    if "study" in result:
        payload["study"] = result["study"]
        summary = result["study"]["original"]
        payload["baseline"] = payload["summary"]
        payload["summary"] = summary
        payload["verdict"] = payload["summary"]["verdict"]
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if args.print_markdown:
        print(result["markdown"])

    return _gate(summary, args.fail_on)


def _gate(summary: dict, fail_on: str) -> int:
    if fail_on == "violation" and summary["by_severity"]["violation"]:
        return 1
    if fail_on == "critical" and (summary["by_severity"]["violation"] or summary["by_severity"]["critical"]):
        return 1
    unresolved = summary.get("unresolved_checks", summary["by_severity"]["unknown"])
    if fail_on in ("unknown", "incomplete") and (not summary["total"] or unresolved):
        return 1
    return 0


def _cmd_recheck(args: argparse.Namespace) -> int:
    result = recheck(Path(args.report), Path(args.out), rails=_parse_rails(args.rail),
                     inputs=Path(args.inputs) if args.inputs else None,
                     study=Path(args.study) if args.study else None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return _gate(result["summary"], args.fail_on)


def _cmd_triage(args: argparse.Namespace) -> int:
    result = triage(Path(args.report), Path(args.out), condition=args.condition, candidate=args.candidate,
                    net=args.net)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.fail_on_conflict:
        if result["bound_summary"]["conflicts"]:
            return 1
        if result["bound_summary"]["skipped_nets"]:
            return 2
    return 0


def _cmd_options(args: argparse.Namespace) -> int:
    from .options import options

    print(json.dumps(options(Path(args.report), Path(args.out)), indent=2, ensure_ascii=False))
    return 0


def _divider_payload(args: argparse.Namespace) -> dict:
    from . import dividers, spice

    data = dividers.screen(args.report)
    payload = {"ok": True, "model": "ideal_dc_divider", "measured": False, "writeback": False, **data}
    if args.net is None:
        if args.rail or args.load_ohm or args.assume_high_z or args.ngspice or args.min_v is not None:
            raise ValueError("select a divider with --net before specifying trial inputs or --ngspice")
    else:
        try:
            loads = [float(raw) for raw in args.load_ohm or []]
        except ValueError as exc:
            raise ValueError("--load-ohm expects a numeric resistance in ohms") from exc
        exp = dividers.trial(data["candidates"], args.net, _parse_rails(args.rail), loads,
                             args.assume_high_z, args.min_v)
        payload["experiment"] = exp
        if args.ngspice:
            cases = dividers.spice_cases(exp)
            run = spice.simulate(cases, args.ngspice)
            run["max_abs_error"] = spice.compare(cases, exp["trials"], run["results"])
            payload["ngspice"] = run
    return payload


def _cmd_banks(args: argparse.Namespace) -> int:
    from .banks import from_report

    try:
        data = from_report(args.report, args.rise_pct)
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError(f"invalid capacitor bank snapshot: {exc}") from exc
    print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


def _cmd_dividers(args: argparse.Namespace) -> int:
    try:
        payload = _divider_payload(args)
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError(f"invalid divider snapshot: {exc}") from exc
    print(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


def _cmd_locate(args: argparse.Namespace) -> int:
    result = locate(Path(args.report), args.ref, args.session, unit=args.unit, binary=args.eda_binary,
                    user=args.eda_user, display=args.display)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    client = EdaClient(binary=args.eda_binary, user=args.eda_user, display=args.display)
    try:
        version = client.version()
        doctor = client.probe() if args.probe else client.doctor()
    except EdaError as exc:
        print(
            json.dumps(
                {"ok": False, "binary": client.binary, "error": str(exc)},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    print(
        json.dumps(
            {"ok": True, "binary": client.binary, "version": version, "doctor": doctor},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _cmd_vendors(args: argparse.Namespace) -> int:
    vendors = list_vendors()
    if args.protocol:
        vendors = [vendor for vendor in vendors if vendor["protocol"] == args.protocol]
    payload = {
        "ok": True,
        "modes": llm_modes(),
        "additional_modes": {
            "codex": "Codex CLI login · datasheet extraction only · CLI only",
            "openai-responses": "OpenAI Responses API · set --llm-model",
        },
        "count": len(vendors),
        "vendors": vendors,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_workbench(args: argparse.Namespace) -> int:
    from .workbench_server import launch

    return launch(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="margin-sentinel",
        description="裕量哨兵：嘉立创 EDA 专业版原理图电气安全裕量审查",
    )
    parser.add_argument("--version", action="version", version=f"margin-sentinel {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    bench = sub.add_parser("workbench", help="在本机浏览器审查 .enet 网表、补录电压并导出报告")
    bench.add_argument("source", nargs="?", type=Path, help="可选 .enet 文件或 .eprj3 工程目录")
    bench.add_argument("--config", type=Path, help="本机工作台的规则配置 JSON")
    bench.add_argument("--bom", type=Path, help="与 .enet 一起导出的 BOM")
    bench.add_argument("--board", help="多板 .eprj3 工程中的板名")
    bench.add_argument("--eda-binary", help="支持 CLI 的嘉立创 EDA 专业版可执行文件")
    bench.add_argument("--work-root", type=Path, help="编辑器允许写入的工程目录")
    bench.add_argument("--no-browser", action="store_true", help="只打印本机链接，不自动打开浏览器")
    bench.set_defaults(func=_cmd_workbench)

    scan = sub.add_parser("scan", help="scan one .eprj3 project (or an exported .enet) and write JSON/Markdown reports")
    scan.add_argument("--project", help="path to an .eprj3 folder project (live lceda-pro export)")
    scan.add_argument(
        "--netlist",
        help="offline mode: path to a JLCEDA JSON .enet netlist exported by lceda-pro (no editor needed)",
    )
    scan.add_argument("--board", help="exact board name, required for projects with multiple schematic boards")
    scan.add_argument("--schematic", action="store_true", help="embed original schematic images and component coordinates in the study (project only)")
    scan.add_argument("--review", action="store_true", help="save a single-condition offline review and replay snapshot")
    scan.add_argument("--study", help="JSON conditions, independent corners and optional candidate ratings. --fail-on gates the original across all conditions")
    scan.add_argument("--bom", help="offline mode: BOM CSV exported together with --netlist")
    scan.add_argument("--config", help="rules config JSON (default: configs/default.json)")
    scan.add_argument("--out", default="reports", help="output directory (default: reports)")
    scan.add_argument("--report-name", help="base file name without extension")
    scan.add_argument(
        "--llm",
        default="none",
        choices=llm_modes(),
        help="LLM adapter (default: none); codex calls Codex CLI, openai-responses uses /responses",
    )
    scan.add_argument("--datasheets", help="use only this local directory of <supplier_part or MPN>.txt/.md/.pdf with --llm")
    scan.add_argument("--llm-responses", help="host mode: response bundle written by the host agent")
    scan.add_argument("--llm-requests-out", help="host mode: write extraction requests to this JSON file")
    scan.add_argument("--llm-model", help="select a model for the vendor API or Codex CLI")
    scan.add_argument("--llm-base-url", help="override the API base URL (e.g. a local gateway)")
    scan.add_argument("--llm-api-key-env", help="environment variable that holds the API key")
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
    scan.add_argument(
        "--no-topology",
        action="store_true",
        help="skip series-circuit current estimation (topology:led_series and topology:divider)",
    )
    scan.add_argument("--eda-user", default="user", help="OS user that runs the editor CLI (default: user)")
    scan.add_argument("--display", default=":1", help="X display for the headless editor (default: :1)")
    scan.add_argument(
        "--eda-binary",
        help="editor CLI executable (default: $MARGIN_EDA_BINARY, else lceda-pro, else easyeda-pro)",
    )
    scan.add_argument("--work-root", help="temporary copy root (or MARGIN_EDA_WORK_ROOT)")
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

    rerun = sub.add_parser("recheck", help="recompute a frozen study without EDA or model calls")
    rerun.add_argument("--report", required=True, help="path to a .study.json or .study.html containing a snapshot")
    rerun.add_argument("--inputs", help="rail updates exported from the matching HTML report")
    rerun.add_argument("--rail", action="append", metavar="NET=VOLT", help="override a baseline voltage")
    rerun.add_argument("--study", help="replace the conditions and candidate plan")
    rerun.add_argument("--out", default="reports")
    rerun.add_argument("--fail-on", default="never",
                       choices=["never", "violation", "critical", "unknown", "incomplete"])
    rerun.set_defaults(func=_cmd_recheck)

    priorities = sub.add_parser("triage", help="rank evidence gaps and derive two-terminal DC stress thresholds")
    priorities.add_argument("--report", required=True, help="path to a .study.json or .study.html")
    priorities.add_argument("--condition", default=BASE, help="exact condition name, default: baseline")
    priorities.add_argument("--candidate", action="store_true", help="use the hypothetical candidate ratings")
    priorities.add_argument("--net", help="focus the agent summary on one exact net name, preserving full reports")
    priorities.add_argument("--fail-on-conflict", action="store_true",
                            help="exit 1 on proven DC conflicts involving missing rails, 2 if analysis is incomplete")
    priorities.add_argument("--out", default="reports")
    priorities.set_defaults(func=_cmd_triage)

    banks = sub.add_parser("banks", allow_abbrev=False, help="screen grounded capacitor groups without writing voltages")
    banks.add_argument("--report", required=True, type=Path, help="verified .study.json or .study.html")
    banks.add_argument("--rise-pct", type=float, default=5, help="increase voltage magnitude by 0–100 percent")
    banks.set_defaults(func=_cmd_banks)

    divider = sub.add_parser("dividers", allow_abbrev=False, help="list DC divider candidates or run a read-only ideal model")
    divider.add_argument("--report", required=True, type=Path, help="verified .study.json or .study.html from scan --review")
    divider.add_argument("--net", help="exact midpoint net for a hypothetical trial; omit to list candidates")
    divider.add_argument("--rail", action="append", metavar="NET=VOLT", help="trial voltage for either outer net, repeatable")
    divider.add_argument("--load-ohm", action="append", metavar="OHMS",
                         help="add a midpoint-to-low load alongside the open-circuit baseline; repeat for separate trials")
    divider.add_argument("--min-v", type=float, help="derive a load resistance floor for a minimum midpoint voltage")
    divider.add_argument("--assume-high-z", action="store_true",
                         help="assume external midpoint pins draw no current in the trial")
    divider.add_argument("--ngspice", type=Path, help="path to a trusted ngspice console executable for DC comparison")
    divider.set_defaults(func=_cmd_dividers)

    compare = sub.add_parser("options", help="compare every subset of a study's proposed rating changes")
    compare.add_argument("--report", required=True, help="frozen .study.json or .study.html with 1–8 candidate parts")
    compare.add_argument("--out", default="reports", help="output folder for comparison HTML and minimum study plans")
    compare.set_defaults(func=_cmd_options)

    lookup = sub.add_parser("locate", help="find a component in a schematic report, optionally select in an open EDA session")
    lookup.add_argument("--report", required=True, help="path to .study.json or .study.html from scan --schematic")
    lookup.add_argument("--ref", required=True, help="exact component designator")
    lookup.add_argument("--unit", help="exact subpart name for one symbol of a split component")
    lookup.add_argument("--session", help="existing EDA session ID (omit for offline lookup)")
    lookup.add_argument("--eda-binary")
    lookup.add_argument("--eda-user", default="user")
    lookup.add_argument("--display", default=":1")
    lookup.set_defaults(func=_cmd_locate)

    doctor = sub.add_parser("doctor", help="check the lceda-pro CLI environment")
    doctor.add_argument("--probe", action="store_true", help="open a temporary headless session, verify the bridge and close it")
    doctor.add_argument("--eda-user", default="user")
    doctor.add_argument("--display", default=":1")
    doctor.add_argument("--eda-binary", help="editor CLI executable (default: lceda-pro, else easyeda-pro)")
    doctor.set_defaults(func=_cmd_doctor)

    vendors = sub.add_parser("vendors", help="list the supported LLM vendors and protocols as JSON")
    vendors.add_argument(
        "--protocol",
        choices=["openai_compat", "anthropic", "google", "cohere"],
        help="only show vendors using this wire protocol",
    )
    vendors.set_defaults(func=_cmd_vendors)

    return parser


def _ensure_utf8_stdout() -> None:
    """Write UTF-8 whenever stdout is not already UTF-8.

    On Windows a redirected stdout defaults to the ANSI code page (e.g. GBK).
    The report contains characters such as ``−`` (U+2212) that GBK cannot
    encode, so ``--print-markdown > report.md`` would fail with
    ``UnicodeEncodeError`` after the scan had already completed. The Windows
    console itself uses Unicode regardless of the code page, so this only
    changes redirected output, which becomes UTF-8 JSON/Markdown.
    """
    stream = sys.stdout
    encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
    if encoding in ("utf8", "utf8mb4"):
        return
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _ensure_utf8_stdout()
    try:
        return args.func(args)
    except (EdaError, ValueError, RuntimeError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
