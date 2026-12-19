"""End-to-end review pipeline."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path
from typing import Any

from .config import dump_effective_config, load_config
from .eda import EdaClient, EdaError, prepare_workdir
from .evidence import find_datasheet, match_rating
from .llm import build_adapter, read_datasheet_text, scrub_secrets
from .netlist import merge_boms, merge_netlists, net_index, read_bom, read_netlist
from .normalize import Component, RatingInputError, normalize_components, parse_positive_rating
from .part_cache import load_part_cache
from .report import build_report, render_markdown, write_json, write_markdown
from .rules import evaluate
from .schematic import build_schematic
from .study import export_study, load_study, run_study, validate_targets
from .supply import supply_rejection
from .topology import apply_current_estimates


def _validate_options(report_name: str | None, datasheets: Path | None) -> None:
    if report_name is not None and (
        not report_name.strip() or report_name in {".", ".."} or re.search(r'[\\/:*?"<>|\x00-\x1f]', report_name)
    ):
        raise ValueError("--report-name must be a base file name, without a path")
    if datasheets is not None and not Path(datasheets).is_dir():
        raise ValueError("--datasheets must point to an existing local directory")


_ABSOLUTE_MAX_SECTION = re.compile(
    r"(?i)(?:"
    r"abs(?:olute)?\.?\s*max(?:imum)?(?:\s+ratings?)?"
    r"|maximum\s+absolute\s+ratings?"
    r"|maximum\s+ratings?"
    r"|绝对最大额定值|最大额定值|极限参数"
    r")"
)


def _section_text(source_section: dict[str, str] | None, field: str) -> str:
    if not isinstance(source_section, dict):
        return ""
    value = source_section.get(field)
    return value.strip() if isinstance(value, str) else ""


def _current_rating_rejection(
    source_section: dict[str, str] | None,
    limit_class: dict[str, str] | None,
) -> str:
    section = _section_text(source_section, "current_rating_a")
    if not section:
        return "missing_source_section"
    if not _ABSOLUTE_MAX_SECTION.search(section):
        return "section_not_absolute_maximum"
    declared = _section_text(limit_class, "current_rating_a").lower()
    declared = re.sub(r"[^a-z0-9]+", "_", declared).strip("_")
    if declared and declared not in {"absolute_max", "abs_max"}:
        return "limit_class_not_absolute_maximum"
    return ""


def _check_extraction(
    part: str,
    values: dict[str, Any],
    source_section: dict[str, str] | None = None,
    limit_class: dict[str, str] | None = None,
    datasheet_text: str | None = None,
    *,
    require_supply: bool = False,
) -> dict[str, Any]:
    """Apply extracted voltage/power limits; keep current as metadata only.

    Voltage and power are validated before either is applied. Extraction-sourced
    current ratings are never written to ``current_limit_a``: datasheets commonly
    list a typical operating current rather than an absolute maximum rating. The
    value is retained in ``values`` only when its source section is an
    absolute-maximum section.
    """
    voltage = parse_positive_rating(values.get("voltage_max_v"), "voltage_max_v", part)
    power = parse_positive_rating(values.get("power_w"), "power_w", part)

    sanitized = dict(values)
    rejected: dict[str, str] = {}
    if values.get("current_rating_a") is not None:
        try:
            parse_positive_rating(values.get("current_rating_a"), "current_rating_a", part)
        except RatingInputError:
            rejected["current_rating_a"] = "invalid_value"
            sanitized["current_rating_a"] = None
        else:
            reason = _current_rating_rejection(source_section, limit_class)
            if reason:
                rejected["current_rating_a"] = reason
                sanitized["current_rating_a"] = None
            else:
                rejected["current_rating_a"] = "extraction_current_not_used"

    lines = {}
    matches = {}
    for field, value in (("voltage_max_v", voltage), ("power_w", power)):
        if value is None:
            continue
        declared = _section_text(limit_class, field).lower()
        if declared and declared not in {"absolute_max", "abs_max", "absolute", "rated"}:
            rejected[field] = "not_absolute_or_rated"
        elif datasheet_text is not None:
            section = _section_text(source_section, field)
            match = match_rating(datasheet_text, value, field, section)
            if require_supply and field == "voltage_max_v" and not match["reason"]:
                reason = supply_rejection(datasheet_text, value, match, section)
                if reason:
                    match.update(reason=reason, match="rejected")
            matches[field] = match
            if match["reason"]:
                rejected[field] = match["reason"]
            else:
                lines[field] = match["line"]
        if field in rejected:
            sanitized[field] = None
    return {"rejected": rejected, "values": sanitized, "source_lines": lines, "matches": matches,
            "_voltage": voltage, "_power": power}


def _fill_missing(comp: Component, checked: dict[str, Any]) -> dict[str, Any]:
    voltage, power, rejected = checked["_voltage"], checked["_power"], checked["rejected"]
    applied: list[str] = []
    if comp.voltage_limit_v is None and voltage is not None and "voltage_max_v" not in rejected:
        comp.voltage_limit_v = voltage
        comp.voltage_limit_source = "llm extraction"
        applied.append("voltage")
    if comp.power_limit_w is None and power is not None and "power_w" not in rejected:
        comp.power_limit_w = power
        comp.power_limit_source = "llm extraction"
        applied.append("power")
    return {**{k: v for k, v in checked.items() if not k.startswith("_")}, "applied": applied}


def _apply_extraction(
    comp: Component,
    values: dict[str, Any],
    source_section: dict[str, str] | None = None,
    limit_class: dict[str, str] | None = None,
    datasheet_text: str | None = None,
) -> dict[str, Any]:
    """Validate one extraction and apply only fields that lack a stronger source."""
    part = comp.supplier_part or comp.part or comp.designator
    checked = _check_extraction(part, values, source_section, limit_class, datasheet_text,
                                require_supply=comp.kind in {"ic", "module"})
    return _fill_missing(comp, checked)


def _load_rules(
    config_path: Path | None,
    rail_overrides: dict[str, float] | None,
    disable_topology: bool = False,
) -> tuple[dict, Path]:
    # The wheel has its own private resource directory. A source checkout
    # keeps the editable configs, caches and example extracts at its root.
    package = Path(__file__).resolve().parent
    repo_root = package / "resources"
    if not (repo_root / "configs" / "default.json").is_file():
        repo_root = package.parent
    if config_path is None:
        candidate = repo_root / "configs" / "default.json"
        config_path = candidate if candidate.exists() else None
    cfg = load_config(config_path)
    if rail_overrides:
        rails = dict(cfg.get("rails") or {})
        rails.update({str(k): float(v) for k, v in rail_overrides.items()})
        cfg["rails"] = rails
    if disable_topology:
        # Recorded in the report's config block, so a reader can see why no
        # estimated current appears.
        cfg["topology"] = {**(cfg.get("topology") or {}), "enabled": False}
    return cfg, repo_root


def _load_cached_ratings(cfg: dict[str, Any], repo_root: Path, warnings: list[str]) -> dict[str, Any]:
    cache_cfg = cfg.get("part_ratings_cache")
    if cache_cfg is None:
        return {}
    cache_dir = Path(str(cache_cfg.get("dir") or "data/part_ratings"))
    if not cache_dir.is_absolute():
        cache_dir = repo_root / cache_dir
    ratings, cache_warnings = load_part_cache(
        cache_dir,
        max_age_days=cache_cfg.get("max_age_days"),
    )
    warnings.extend(cache_warnings)
    return ratings


def _extract_datasheet_ratings(
    components: dict[str, Component],
    repo_root: Path,
    adapter: Any,
    warnings: list[str],
    datasheets: Path | None = None,
) -> dict[str, Any]:
    llm_meta: dict[str, Any] = {
        "mode": adapter.mode,
        "vendor": adapter.vendor,
        "vendor_label": adapter.vendor_label,
        "protocol": adapter.protocol,
        "model": adapter.model,
        "endpoint": adapter.endpoint,
        "extractions": [],
        "errors": [],
        "request_file": None,
    }
    if adapter.mode == "none":
        return llm_meta
    directory = (Path(datasheets) if datasheets is not None else repo_root / "fixtures/datasheets").resolve()
    # One request ID must map to one part and one document, even if a board
    # contains hundreds of copies. Each component still has independent limits.
    groups: dict[str, list[Component]] = {}
    for comp in components.values():
        part = comp.supplier_part or comp.part
        if part:
            groups.setdefault(part, []).append(comp)
    matched = attempts = 0
    for part, parts in groups.items():
        paths = {find_datasheet(directory, comp) for comp in parts}
        if not any(paths):
            continue
        matched += len(parts)
        if (None in paths or len(paths) != 1 or len({p.part for p in parts if p.part}) > 1):
            message = f"datasheet {part}: conflicting part names or files"
            warnings.append(message)
            llm_meta["errors"].append({"part": part, "source": adapter.vendor, "error": message})
            continue
        path = paths.pop()
        try:
            original = read_datasheet_text(path)
            text = original[:adapter.text_limit]
            truncated = len(text) < len(original)
            if not text.strip():
                raise ValueError("empty datasheet text")
            if truncated:
                warnings.append(f"datasheet {path.name}: only the first {len(text)} characters were used")
            fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest()
            attempts += 1
            result = adapter.extract_ratings(part, text, f"datasheet:{part}")
        except (RuntimeError, ValueError, OSError) as exc:
            message = scrub_secrets(str(exc))
            warnings.append(f"datasheet {path.name}: {message}")
            llm_meta["errors"].append(
                {"part": part, "datasheet": path.name, "source": adapter.vendor, "error": message}
            )
            continue
        if result is None:
            continue
        # Validate the response and search the document only once. The
        # decision to fill or preserve a field remains component-specific.
        try:
            checked = _check_extraction(part, result.values, result.source_section, result.limit_class, text,
                                        require_supply=any(p.kind in {"ic", "module"} for p in parts))
        except RatingInputError as exc:
            message = scrub_secrets(str(exc))
            warnings.append(f"datasheet {path.name}: {message}")
            llm_meta["errors"].append({
                "part": part, "datasheet": path.name, "source": result.source, "error": message,
            })
            continue
        for field, reason in checked["rejected"].items():
            decision = "not used by the rule engine" if field == "current_rating_a" else "rejected"
            warnings.append(f"datasheet {path.name}: {field} {decision} ({reason})")
        for comp in parts:
            outcome = _fill_missing(comp, checked)
            llm_meta["extractions"].append(
                {
                    "part": part,
                    "designator": comp.designator,
                    "component_id": comp.component_id,
                    "datasheet": path.name,
                    "source": result.source,
                    "values": outcome["values"],
                    "source_lines": outcome["source_lines"],
                    "matches": outcome["matches"],
                    "truncated": truncated,
                    "host_hash_matched": (True if adapter.mode == "host" and "text_sha256" in result.raw else None),
                    "text_sha256": fingerprint,
                    "source_section": result.source_section,
                    "limit_class": result.limit_class,
                    "evidence": result.evidence,
                    "confidence": result.confidence,
                    "applied": outcome["applied"],
                    "rejected": outcome["rejected"],
                }
            )
    llm_meta["matched_components"] = matched
    llm_meta["extraction_requests"] = attempts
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
    study_plan: dict | None,
    schematic: dict | None = None,
) -> dict[str, Any]:
    study = run_study(study_plan, components, cfg) if study_plan else None
    if schematic and study:
        study["schematic"] = schematic
    apply_current_estimates(components, cfg)
    findings = evaluate(components, cfg)
    if not findings:
        warnings.append('没有可执行的检查项，请检查网表、器件属性和 checks 配置。')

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
    study_output = None
    if study:
        study_output = export_study(study, report, out_dir, report_name)
        report["study"] = {key: study_output[key] for key in ("original", "candidate") if key in study_output}
    write_json(report, json_path)
    write_markdown(report, md_path)

    return {
        **({"study": study_output, "study_findings": study["original"]["envelope"]} if study else {}),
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
    eda_binary: str | None = None,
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
    disable_topology: bool = False,
    study_path: Path | None = None,
    review: bool = False,
    schematic: bool = False,
    board: str | None = None,
    datasheets: Path | None = None,
) -> dict[str, Any]:
    if board is not None and (not isinstance(board, str) or not board.strip()):
        raise ValueError("--board must be a nonempty board name")
    if schematic and redact:
        raise ValueError("--schematic contains complete page images and cannot be used with --redact")
    project = Path(project)
    display_path = display_path or str(project)
    project = project.resolve()
    if not project.is_dir() or project.suffix != ".eprj3":
        raise ValueError(f"not an .eprj3 folder project: {project}")

    _validate_options(report_name, datasheets)
    if review and redact:
        raise ValueError("--review includes component and net details and cannot be used with --redact")
    study_plan = load_study(study_path, redact)
    if review and not study_plan:
        study_plan = {"conditions": {}}
    cfg, repo_root = _load_rules(config_path, rail_overrides, disable_topology)

    if schematic and not study_plan:
        study_plan = {"conditions": {}}
    eda = EdaClient(binary=eda_binary, user=eda_user, display=display)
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
        export = eda.export_project(work_project, exports, schematic=schematic, board=board)
        warnings.extend(export.warnings)

        netlists: list[dict[str, Any]] = []
        boms: list[list[dict[str, str]]] = []
        exported_paths: set[Path] = set()
        for page in export.pages:
            if page.get("skipped"):
                warnings.append(f"{page.get('board')}/{page.get('page')}: {page['skipped']}")
                continue
            net_path = Path(page["netlist"]["file"])
            # JLCEDA exports a complete schematic even with a single page active.
            if net_path in exported_paths:
                continue
            exported_paths.add(net_path)
            netlists.append(read_netlist(net_path))
            bom = page.get("bom")
            if bom and bom.get("saved") and Path(bom["file"]).exists():
                boms.append(read_bom(Path(bom["file"])))
            else:
                warnings.append(f"{page.get('board')}/{page.get('page')}: BOM missing")

        if not netlists:
            raise EdaError("no netlist could be exported; check the project pages")

        if board is not None and report_name is None:
            suffix = re.sub(r"[^\w.-]", "_", board)[:48]
            report_name = f"{project.stem}-{suffix}-{hashlib.sha256(board.encode()).hexdigest()[:8]}"
        merged, merge_warnings = merge_netlists(netlists)
        warnings.extend(merge_warnings)
        bom_rows = merge_boms(boms, warnings)
        cached_ratings = _load_cached_ratings(cfg, repo_root, warnings)
        components = normalize_components(
            merged["components"],
            bom_rows,
            cfg.get("part_ratings") or {},
            cfg.get("current_estimates") or {},
            cached_ratings,
        )
        validate_targets(study_plan, components, cfg, netlists, boms)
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
        llm_meta = _extract_datasheet_ratings(components, repo_root, adapter, warnings, datasheets)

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
            study_plan=study_plan,
            schematic=build_schematic(export, components, warnings) if schematic else None,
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
    disable_topology: bool = False,
    study_path: Path | None = None,
    review: bool = False,
    datasheets: Path | None = None,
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

    _validate_options(report_name, datasheets)
    if review and redact:
        raise ValueError("--review includes component and net details and cannot be used with --redact")
    study_plan = load_study(study_path, redact)
    if review and not study_plan:
        study_plan = {"conditions": {}}
    cfg, repo_root = _load_rules(config_path, rail_overrides, disable_topology)
    raw = read_netlist(netlist)
    warnings: list[str] = []
    bom_rows = read_bom(Path(bom)) if bom is not None else []
    cached_ratings = _load_cached_ratings(cfg, repo_root, warnings)
    components = normalize_components(
        raw["components"],
        merge_boms([bom_rows], warnings) if bom_rows else [],
        cfg.get("part_ratings") or {},
        cfg.get("current_estimates") or {},
        cached_ratings,
    )
    validate_targets(study_plan, components, cfg, [raw], [bom_rows])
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
    llm_meta = _extract_datasheet_ratings(components, repo_root, adapter, warnings, datasheets)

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
        study_plan=study_plan,
    )
