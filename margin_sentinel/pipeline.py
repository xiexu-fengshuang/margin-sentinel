"""End-to-end review pipeline."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .config import dump_effective_config, load_config
from .eda import EdaClient, EdaError, prepare_workdir
from .llm import build_adapter, read_datasheet_text, scrub_secrets
from .netlist import merge_boms, merge_netlists, net_index, read_bom, read_netlist
from .normalize import Component, RatingInputError, normalize_components, parse_positive_rating
from .report import build_report, render_markdown, write_json, write_markdown
from .rules import evaluate


def _find_datasheet(fixtures_root: Path, comp: Component) -> Path | None:
    candidates = [comp.supplier_part, comp.part]
    for name in candidates:
        if not name:
            continue
        for suffix in (".txt", ".md", ".pdf"):
            path = fixtures_root / "fixtures" / "datasheets" / f"{name}{suffix}"
            if path.exists():
                return path
    return None


def _apply_extraction(comp: Component, values: dict[str, Any]) -> list[str]:
    """Apply model-extracted ratings atomically after validating every value."""
    part = comp.supplier_part or comp.part or comp.designator
    voltage = parse_positive_rating(values.get("voltage_max_v"), "voltage_max_v", part)
    power = parse_positive_rating(values.get("power_w"), "power_w", part)
    current = parse_positive_rating(values.get("current_rating_a"), "current_rating_a", part)

    applied: list[str] = []
    if comp.voltage_limit_v is None and voltage is not None:
        comp.voltage_limit_v = voltage
        comp.voltage_limit_source = "llm extraction"
        applied.append("voltage")
    if comp.power_limit_w is None and power is not None:
        comp.power_limit_w = power
        comp.power_limit_source = "llm extraction"
        applied.append("power")
    if comp.current_limit_a is None and current is not None:
        comp.current_limit_a = current
        comp.current_limit_source = "llm extraction"
        applied.append("current")
    return applied


def _load_rules(config_path: Path | None, rail_overrides: dict[str, float] | None) -> tuple[dict, Path]:
    repo_root = Path(__file__).resolve().parent.parent
    if config_path is None:
        candidate = repo_root / "configs" / "default.json"
        config_path = candidate if candidate.exists() else None
    cfg = load_config(config_path)
    if rail_overrides:
        rails = dict(cfg.get("rails") or {})
        rails.update({str(k): float(v) for k, v in rail_overrides.items()})
        cfg["rails"] = rails
    return cfg, repo_root


def _extract_datasheet_ratings(
    components: dict[str, Component],
    repo_root: Path,
    adapter: Any,
    warnings: list[str],
) -> dict[str, Any]:
    llm_meta: dict[str, Any] = {
        "mode": adapter.mode,
        "vendor": adapter.vendor,
        "model": adapter.model,
        "endpoint": adapter.endpoint,
        "extractions": [],
        "errors": [],
        "request_file": None,
    }
    for comp in components.values():
        path = _find_datasheet(repo_root, comp)
        if path is None:
            continue
        part = comp.supplier_part or comp.part
        request_id = f"datasheet:{part}"
        try:
            text = read_datasheet_text(path)
            result = adapter.extract_ratings(part, text, request_id)
        except (RuntimeError, ValueError) as exc:
            message = scrub_secrets(str(exc))
            warnings.append(f"datasheet {path.name}: {message}")
            llm_meta["errors"].append(
                {"part": part, "datasheet": path.name, "source": adapter.vendor, "error": message}
            )
            continue
        if result is None:
            continue
        try:
            applied = _apply_extraction(comp, result.values)
        except RatingInputError as exc:
            message = scrub_secrets(str(exc))
            warnings.append(f"datasheet {path.name}: {message}")
            llm_meta["errors"].append(
                {
                    "part": part,
                    "datasheet": path.name,
                    "source": result.source,
                    "error": message,
                    "values": result.values,
                }
            )
            continue
        llm_meta["extractions"].append(
            {
                "part": part,
                "datasheet": path.name,
                "source": result.source,
                "values": result.values,
                "evidence": result.evidence,
                "confidence": result.confidence,
                "applied": applied,
            }
        )
    return llm_meta


def _finish_review(
    *,
    project_path: Path,
    project_meta: dict[str, Any],
    pages: list[dict[str, Any]],
    components: dict[str, Component],
    cfg: dict[str, Any],
    eda_version: str,
    llm_meta: dict[str, Any],
    warnings: list[str],
    net_index: dict[str, list[dict[str, str]]],
    out_dir: Path,
    report_name: str,
    rewrite_suggestions: bool,
    redact: bool,
    adapter: Any,
) -> dict[str, Any]:
    findings = evaluate(components, cfg)

    if rewrite_suggestions and adapter.mode != "none":
        for finding in findings:
            if finding["severity"] == "pass":
                continue
            try:
                result = adapter.rewrite_suggestion(finding)
            except (RuntimeError, ValueError) as exc:
                warnings.append(f"LLM suggestion rewrite failed: {scrub_secrets(str(exc))}")
                continue
            if result and result.evidence:
                finding["suggestion"] = result.evidence
                finding["suggestion_source"] = result.source

    if hasattr(adapter, "flush_requests"):
        request_file = adapter.flush_requests()
        if request_file:
            llm_meta["request_file"] = str(request_file)

    report = build_report(
        project_path=project_path,
        project_meta=project_meta,
        pages=pages,
        components=components,
        findings=findings,
        cfg=dump_effective_config(cfg),
        eda_version=eda_version,
        llm_meta=llm_meta,
        warnings=warnings,
        net_index=net_index,
        redact=redact,
    )

    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{report_name}.json"
    md_path = out_dir / f"{report_name}.md"
    write_json(report, json_path)
    write_markdown(report, md_path)

    return {
        "report": report,
        "json_path": json_path,
        "markdown_path": md_path,
        "markdown": render_markdown(report),
    }


def scan_project(
    project: Path,
    config_path: Path | None,
    out_dir: Path,
    llm_mode: str = "none",
    llm_responses: Path | None = None,
    llm_requests_out: Path | None = None,
    eda_user: str | None = "user",
    display: str = ":1",
    work_root: Path | None = None,
    keep_work: bool = False,
    report_name: str | None = None,
    rewrite_suggestions: bool = False,
    rail_overrides: dict[str, float] | None = None,
    redact: bool = False,
    display_path: str | None = None,
    llm_model: str | None = None,
    llm_base_url: str | None = None,
    llm_api_key_env: str | None = None,
) -> dict[str, Any]:
    project = Path(project)
    display_path = display_path or str(project)
    project = project.resolve()
    if not project.is_dir() or project.suffix != ".eprj3":
        raise ValueError(f"not an .eprj3 folder project: {project}")

    cfg, repo_root = _load_rules(config_path, rail_overrides)

    eda = EdaClient(user=eda_user, display=display)
    eda_version = eda.version()

    work_project, exports = prepare_workdir(
        project,
        work_root,
        eda_user=eda.user,
        eda_home=eda.home,
    )
    run_dir = work_project.parent
    warnings: list[str] = []
    try:
        export = eda.export_project(work_project, exports)
        warnings.extend(export.warnings)

        netlists: list[dict[str, Any]] = []
        boms: list[list[dict[str, str]]] = []
        for page in export.pages:
            if page.get("skipped"):
                warnings.append(f"{page.get('board')}/{page.get('page')}: {page['skipped']}")
                continue
            net_path = Path(page["netlist"]["file"])
            netlists.append(read_netlist(net_path))
            bom = page.get("bom")
            if bom and bom.get("saved") and Path(bom["file"]).exists():
                boms.append(read_bom(Path(bom["file"])))
            else:
                warnings.append(f"{page.get('board')}/{page.get('page')}: BOM missing")

        if not netlists:
            raise EdaError("no netlist could be exported; check the project pages")

        merged, merge_warnings = merge_netlists(netlists)
        warnings.extend(merge_warnings)
        bom_rows = merge_boms(boms, warnings)
        components = normalize_components(
            merged["components"],
            bom_rows,
            cfg.get("part_ratings") or {},
            cfg.get("current_estimates") or {},
        )
        nets = net_index(merged["components"])

        adapter = build_adapter(
            llm_mode,
            cfg.get("llm") or {},
            repo_root,
            responses_path=llm_responses,
            requests_out=llm_requests_out,
            model=llm_model,
            base_url=llm_base_url,
            api_key_env=llm_api_key_env,
        )
        llm_meta = _extract_datasheet_ratings(components, repo_root, adapter, warnings)

        return _finish_review(
            project_path=Path(display_path),
            project_meta=export.project,
            pages=export.pages,
            components=components,
            cfg=cfg,
            eda_version=eda_version,
            llm_meta=llm_meta,
            warnings=warnings,
            net_index=nets,
            out_dir=out_dir,
            report_name=report_name or project.stem,
            rewrite_suggestions=rewrite_suggestions,
            redact=redact,
            adapter=adapter,
        )
    finally:
        if not keep_work:
            shutil.rmtree(run_dir, ignore_errors=True)


def scan_netlist(
    netlist: Path,
    bom: Path | None = None,
    config_path: Path | None = None,
    out_dir: Path = Path("reports"),
    llm_mode: str = "none",
    llm_responses: Path | None = None,
    llm_requests_out: Path | None = None,
    report_name: str | None = None,
    rewrite_suggestions: bool = False,
    rail_overrides: dict[str, float] | None = None,
    redact: bool = False,
    display_path: str | None = None,
    llm_model: str | None = None,
    llm_base_url: str | None = None,
    llm_api_key_env: str | None = None,
) -> dict[str, Any]:
    """Review an exported JLCEDA .enet netlist without launching the editor.

    This is the offline path for reviewers who do not have ``lceda-pro``
    installed. It reads the same JSON netlist and BOM that the editor exports,
    so the rule engine, report format and unknown-item handling are identical.
    """
    netlist = Path(netlist)
    display_path = display_path or str(netlist)
    if not netlist.is_file():
        raise ValueError(f"netlist file not found: {netlist}")
    if bom is not None and not Path(bom).is_file():
        raise ValueError(f"BOM file not found: {bom}")

    cfg, repo_root = _load_rules(config_path, rail_overrides)
    raw = read_netlist(netlist)
    warnings: list[str] = []
    bom_rows = read_bom(Path(bom)) if bom is not None else []
    components = normalize_components(
        raw["components"],
        merge_boms([bom_rows], warnings) if bom_rows else [],
        cfg.get("part_ratings") or {},
        cfg.get("current_estimates") or {},
    )
    nets = net_index(raw["components"])

    adapter = build_adapter(
        llm_mode,
        cfg.get("llm") or {},
        repo_root,
        responses_path=llm_responses,
        requests_out=llm_requests_out,
        model=llm_model,
        base_url=llm_base_url,
        api_key_env=llm_api_key_env,
    )
    llm_meta = _extract_datasheet_ratings(components, repo_root, adapter, warnings)

    return _finish_review(
        project_path=Path(display_path),
        project_meta={"friendlyName": netlist.stem, "boards": []},
        pages=[{"board": "offline", "page": netlist.name, "skipped": None}],
        components=components,
        cfg=cfg,
        eda_version="offline (no lceda-pro)",
        llm_meta=llm_meta,
        warnings=warnings,
        net_index=nets,
        out_dir=out_dir,
        report_name=report_name or netlist.stem,
        rewrite_suggestions=rewrite_suggestions,
        redact=redact,
        adapter=adapter,
    )
