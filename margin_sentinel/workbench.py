"""One local review session. Keep the first export immutable and replay every edit from it."""
from __future__ import annotations

from base64 import b64decode
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re
from secrets import token_hex
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from . import __version__
from .banks import screen as screen_banks
from .config import DEFAULT_CONFIG, _finite_number, _unique_fields
from .dividers import candidates as divider_candidates, trial as divider_trial
from .netlist import read_bom, read_netlist
from .pipeline import scan_netlist
from .rail_drafts import draft_warnings, infer_rails
from .rail_pins import pin_review
from .recheck import recheck, restore_components
from .rules import UNKNOWN_REASON_LABEL
from .triage import triage

SAMPLE = Path(__file__).with_name("workbench.enet")
MAX_FILE = 16 * 1024 * 1024
# The browser can supply engineering inputs only. No resource path, model
# transport, plugin, expression, or arbitrary regular expression is accepted.
SETTINGS = {"name", "description", "severity", "checks", "rails", "part_ratings", "current_estimates",
            "capacitor_derating", "pin_limits", "topology"}


def encode(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode_file(data: str, label: str) -> bytes:
    if not isinstance(data, str):
        raise ValueError(f"{label} 缺失")
    try:
        raw = b64decode(data, validate=True)
    except ValueError as exc:
        raise ValueError(f"{label} 文件传输不完整") from exc
    if not 0 < len(raw) <= MAX_FILE:
        raise ValueError(f"{label} 为空或超过 16 MiB")
    return raw


def settings(raw: bytes | None) -> dict:
    cfg = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_fields) if raw is not None else {}
    if not isinstance(cfg, dict):
        raise ValueError("配置应为 JSON 对象")
    # Accept the exported settings as a new input for a fresh scan.
    if cfg.get("rail_name_patterns") == []:
        del cfg["rail_name_patterns"]
    if "part_ratings_cache" in cfg and cfg["part_ratings_cache"] in (DEFAULT_CONFIG["part_ratings_cache"], None):
        cache = cfg.pop("part_ratings_cache")
    else:
        cache = DEFAULT_CONFIG["part_ratings_cache"]
    if "llm" in cfg and isinstance(cfg["llm"], dict) and cfg["llm"].get("mode") == "none":
        del cfg["llm"]
    if extra := cfg.keys() - SETTINGS:
        raise ValueError(f"工作台不接受配置项 {sorted(extra)}。可删除后重试，或在受信任的环境中使用 CLI。")
    if not isinstance(cfg.get("name", ""), str):
        raise ValueError("配置名称须为字符串")
    return {"name": "workbench", **cfg, "rail_name_patterns": [], "part_ratings_cache": cache}


def validate_edits(choices: dict, nets: set[str]) -> dict:
    if not isinstance(choices, dict) or choices.keys() - nets:
        raise ValueError("补录中含有当前工程未连接的网络")
    for net, item in choices.items():
        if not isinstance(item, dict) or set(item) != {"volts", "note"}:
            raise ValueError(f"{net} 需要电压值和备注字段")
        _finite_number(item["volts"], net, positive=False)
        if not isinstance(item["note"], str) or len(item["note"]) > 240:
            raise ValueError(f"{net} 的备注限 240 字")
    return {net: item["volts"] for net, item in choices.items()}


def _net_names(data: dict) -> set[str]:
    return {net for c in data["snapshot"]["components"] for net in c["pins"].values()
            if net and net != "<unconnected>"}


@dataclass
class Snapshot:
    raw: bytes
    html: bytes
    sheet: bytes
    view: dict

    @classmethod
    def read(cls, path: Path, drafts: dict, disputes=()) -> Snapshot:
        """Use the same report, severity labels, constraints and ranking as the CLI."""
        raw = path.read_bytes()
        data = json.loads(raw)
        if not data["snapshot"]["components"]:
            raise ValueError("未找到可审查的器件，请检查 .enet 网表")
        result = triage(path, path.parent)
        details = json.loads(Path(result["json"]).read_bytes())
        # One item per check in this single-condition review. Use display
        # fields from the engine, never recompute thresholds in JavaScript.
        fields = ("id", "designator", "rule_label", "severity", "basis", "unknown_reason", "unknown_reason_label",
                  "measured", "limit", "ratio", "ratio_text", "limit_source", "measured_source",
                  "suggestion", "estimated", "assumptions", "value")
        rows = []
        components = {c["component_id"]: c["pins"] for c in data["snapshot"]["components"]}
        limits = {c["id"]: c for p in details["pairs"] for c in p["constraints"]}
        missing = {r["net"] for r in details["rails"]}
        for f in data["original"]["envelope"]:
            pins = components[f["id"].partition(":")[2]]
            keys = f["inputs"]["pin_pair"] if f["rule"] == "pin_voltage" else pins
            row = {k: f[k] for k in fields}
            if f["ratio"] is not None and f["limit_class"] == "absolute":
                policy = data["config"]["severity"]
                critical = f["inputs"].get("voltage_critical_at", policy["critical_at"])
                description = (f"临界线 {critical * 100:.10g}%，"
                               f"违规线 {policy['violation_at'] * 100:.10g}%")
                row["basis"] = re.sub(r"阈值 [0-9]+%", description, f["basis"], count=1)
            row["basis"] = row["basis"].replace("；应力模式 differential", "，按两端压差计算").replace(
                "；应力模式 to_ground", "，按对地电压计算")
            row["nets"] = sorted({pins[key] for key in keys if pins[key] and pins[key] != "<unconnected>"})
            # Use the exact eligible check IDs from triage. A missing voltage
            # on a different pin of the same part is not an input to this check.
            if f["id"] in details["input_labels"]:
                row["missing_rails"] = [net for net in row["nets"] if net in missing]
            mapped = data.get("schematic", {}).get("targets", {}).get(f["id"].partition(":")[2])
            if mapped and mapped["ref"] == f["designator"]:
                row["mapped"] = True
            if limit := limits.get(f["id"]):
                row["delta_limit"] = {k: limit[k] for k in ("violation_operator", "violation_v")}
            rows.append(row)
        changes = data.get("recheck", {})
        reasons = [{"reason": key, "label": UNKNOWN_REASON_LABEL.get(key, key), "checks": count}
                   for key, count in details["unresolved_by_reason"].items()]
        view = {
            "review_sha256": data["review_sha256"], "summary": result["summary"],
            "banks": screen_banks(data, drafts=drafts, disputed={x["net"] for x in disputes}),
            "dividers": divider_candidates(data),
            "checks": rows, "priorities": data["priorities"], "best": result["rail_plan"]["best"],
            "followup": {"reasons": sorted(reasons, key=lambda r: -r["checks"]),
                         "ratings": details["ratings"], "voltage_checks": len(details["input_labels"])},
            "conflicts": result["top_conflicts"], "bound_summary": result["bound_summary"],
            "intervals": details["bounds"]["intervals"],
            "draft_warnings": draft_warnings(drafts, details["bounds"]),
            "resolved": changes.get("resolved", 0), "new_unknown": changes.get("new_unknown", 0),
            "new_violations": changes.get("new_violations", 0),
        }
        return cls(raw, path.with_suffix(".html").read_bytes(), Path(result["html"]).read_bytes(), view)

    def divider(self, payload: dict) -> dict:
        net, rails = payload["net"], payload["rails"]
        row = next((r for r in self.view["dividers"] if r["net"] == net), None)
        if not row or not isinstance(rails, dict) or set(rails) != {a["net"] for a in row["arms"]}:
            raise ValueError("请选择当前报告里的分压支路，填写两个端点的电压。")
        if type(payload["assume_high_z"]) is not bool or row["other_pins"] and not payload["assume_high_z"]:
            raise ValueError("中点还连接其他引脚，试算前请确认高阻假设。")
        try:
            inputs = {k: _finite_number(v, k, positive=False) for k, v in rails.items()}
            load, minimum = payload["load_ohm"], payload["min_v"]
            loads = [] if load is None else [_finite_number(load, "load", positive=True)]
            if minimum is not None:
                minimum = _finite_number(minimum, "minimum", positive=False)
            return divider_trial([row], net, inputs, loads, payload["assume_high_z"], minimum)
        except (ValueError, ArithmeticError) as exc:
            raise ValueError("请确认端点电压不同、负载为正数，目标电压位于两端之间。") from exc

    def pending(self) -> dict:
        """Export outstanding checks only, without source files, notes or drawings."""
        fields = ("id", "designator", "rule_label", "unknown_reason", "unknown_reason_label", "missing_rails")
        return {
            "version": __version__, "review_sha256": self.view["review_sha256"],
            "total": self.view["summary"]["total"], "unknown": self.view["summary"]["by_severity"]["unknown"],
            **self.view["followup"], "best": self.view["best"],
            "checks": [{k: row[k] for k in fields if k in row}
                       for row in self.view["checks"] if row["severity"] == "unknown"],
        }


@dataclass
class Review:
    base: Snapshot
    current: Snapshot
    source: dict
    config: dict
    edits: dict
    nets: set[str]

    @classmethod
    def load(cls, files: dict | None) -> Review:
        sample = files is None
        if sample:
            inputs = {"netlist": SAMPLE.read_bytes()}
        else:
            if not isinstance(files, dict) or "netlist" not in files or files.keys() - {"netlist", "bom", "config"}:
                raise ValueError("请选择一个 .enet 网表，可附带 BOM 和配置")
            inputs = {k: decode_file(v, k) for k, v in files.items()}
        config = settings(inputs.get("config"))
        with TemporaryDirectory(prefix="margin-scan-") as tmp:
            out = Path(tmp)
            netlist = out / ("boundary.enet" if sample else "design.enet")
            netlist.write_bytes(inputs["netlist"])
            raw = read_netlist(netlist)
            if not raw["components"]:
                raise ValueError("网表中没有器件")
            bom = None
            if "bom" in inputs:
                bom = out / "parts.csv"
                bom.write_bytes(inputs["bom"])
                rows = read_bom(bom)
                if not rows:
                    raise ValueError("BOM 未读到位号，请使用带 Designator 列的嘉立创 EDA 制表符分隔文件")
                refs = {str((c.get("props") or {}).get("Designator") or key)
                        for key, c in raw["components"].items()}
                bom_refs = {ref for r in rows for ref in re.split(r"[,\s]+", r["Designator"]) if ref}
                if not refs.intersection(bom_refs):
                    raise ValueError("BOM 与网表没有匹配的位号，请选择同一版本的导出文件")
            path = out / "settings.json"
            path.write_bytes(encode(config))
            report = scan_netlist(netlist, bom=bom, config_path=path, review=True, out_dir=out,
                                  display_path=netlist.name, llm_mode="none")
            draft = infer_rails(raw, DEFAULT_CONFIG, domain_hints=True)
            base = Snapshot.read(Path(report["study"]["json"]), draft["rails"], draft["conflicts"])
        return cls.start(base, config, draft, {k: sha(v) for k, v in inputs.items()}, sample=sample)

    @classmethod
    def start(cls, base: Snapshot, config: dict, draft: dict, hashes: dict, *,
              sample: bool = False, project: dict | None = None) -> Review:
        data = json.loads(base.raw)
        nets = _net_names(data)
        configured = config.get("rails", {})
        # The voltage editor and capacitor screen must reject the same competing proposals.
        # A confirmed user value may still override a suggestion.
        drafts, disputes = dict(draft["rails"]), list(draft["conflicts"])
        if drafts:
            _, blocked = pin_review(restore_components(data["snapshot"]), drafts)
            for net in sorted(blocked.keys() & drafts.keys()):
                disputes.append({"net": net, "candidates": [drafts.pop(net)], "reason": blocked[net]})
                base.view["draft_warnings"].pop(net, None)
        source = {
            "sample": sample, "sha256": hashes, "project": project,
            "components": len(data["snapshot"]["components"]), "net_count": len(nets),
            "defaults": data["snapshot"]["defaults"],
            "configured": {k: v for k, v in configured.items() if k in nets},
            "drafts": drafts, "disputes": disputes,
            "warnings": data["warnings"] + draft["warnings"],
            "summary": base.view["summary"], "base_sha256": data["review_sha256"],
            "checks": {r["id"]: r["severity"] for r in base.view["checks"]},
            "severity": data["config"]["severity"], "checks_enabled": data["config"]["checks"],
        }
        if extras := configured.keys() - nets:
            source["warnings"].append(f"配置中有 {len(extras)} 个网名没有连接，未参与计算。")
        return cls(base, base, source, config, {}, nets)

    def apply(self, choices: dict) -> Review:
        # An empty edit set restores the exact initial export. A failed
        # calculation or transfer never replaces the last successful result.
        rails = validate_edits(choices, self.nets)
        current = self.base
        if rails:
            with TemporaryDirectory(prefix="margin-replay-") as tmp:
                out = Path(tmp)
                report = out / "base.study.json"
                report.write_bytes(self.base.raw)
                updated = recheck(report, out, rails=rails)
                current = Snapshot.read(Path(updated["study"]["json"]), self.source["drafts"], self.source["disputes"])
        return Review(self.base, current, self.source, self.config, choices, self.nets)

    def drawings(self, check_id: str) -> list:
        """Return only the pages of the exact component behind this check."""
        check = next((x for x in self.base.view["checks"] if x["id"] == check_id), None)
        if not check or not check.get("mapped"):
            raise ValueError("该项没有可靠的图纸位置")
        index = json.loads(self.base.raw)["schematic"]
        uid = check_id.partition(":")[2]
        target = index["targets"][uid]
        rows = []
        for point in target.get("units", [target]):
            page = index["pages"][point["page"]]
            rows.append({"title": page["title"], "unit": point.get("unit"), "x": point["x"],
                         "y": point["y"], "ref": target["ref"], "page": point["page"],
                         "viewBox": page.get("viewBox"), "svg": page.get("svg")})
        return rows

    def bundle(self) -> bytes:
        """Bundle normalized evidence only, excluding the uploaded files and paths."""
        entries = {
            "base.study.json": self.base.raw, "base.study.html": self.base.html,
            "triage.html": self.current.sheet, "settings.json": encode(self.config),
            "pending.json": encode(self.current.pending()),
            "banks.json": encode(self.current.view["banks"]),
            "evidence.json": encode({
                "version": __version__, "source": self.source, "edits": self.edits,
                "review_sha256": self.current.view["review_sha256"],
                "draft_warnings": self.current.view["draft_warnings"],
            }),
        }
        note = ("裕量哨兵 · 本机审查记录\n\n"
                "base.study.html 是初次审查。triage.html 列出本次结果的缺项、压差阈值与必要条件。\n"
                "pending.json 按本次报告列出待确认项、主要原因、料号分组与优先核对的网络。"
                "覆盖数只统计可补齐所缺电压的检查，不代表通过数。\n"
                "banks.json 列出电容组和幅值上偏试算。建议未自动写入判定。\n"
                "证据与输入摘要见 evidence.json。settings.json 是初次扫描设置，网名推测不会自动生效。\n"
                "报告包含器件、网名和填写的备注，请按工程资料保管。文件摘要用于核对内容，不能证明来源。\n"
                "所有输入按假设工况处理，复算不能替代实物验证和工程签核。\n")
        if self.source["project"]:
            note += "本包还包含原理图图页和器件坐标，发送给他人前请确认有权分享。\n"
        if self.edits:
            entries.update({
                "updated.study.json": self.current.raw, "updated.study.html": self.current.html,
                "inputs.json": encode({"review_sha256": self.source["base_sha256"],
                                       "rails": validate_edits(self.edits, self.nets)}),
            })
            note += ("\n补录结论见 updated.study.html。用相同版本的裕量哨兵在解压目录下复算\n"
                     "python -m margin_sentinel.cli recheck --report base.study.json --inputs inputs.json --out replay\n"
                     "可对比生成的 review_sha256 与 evidence.json 中的 review_sha256。\n")
        entries["使用说明.txt"] = note.encode("utf-8-sig")
        entries["SHA256SUMS.txt"] = "".join(f"{sha(entries[k])}  {k}\n" for k in sorted(entries)).encode()
        stream = io.BytesIO()
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            for name, content in entries.items():
                archive.writestr(name, content)
        return stream.getvalue()


class Session:
    """Serialize requests in the HTTP layer. Reject stale tabs even for the same file."""

    def __init__(self):
        self.review: Review | None = None
        self.revision = token_hex(16)
        self.closed = False

    def state(self, review: Review | None, revision: str) -> bytes:
        data = None
        if review:
            data = {"source": review.source, "nets": sorted(review.nets),
                    "edits": review.edits, **review.current.view}
        return encode({"ok": True, "revision": revision, "review": data, "version": __version__})

    def request(self, action: str, payload: dict) -> tuple[str, bytes]:
        if self.closed or not isinstance(payload, dict):
            raise ValueError("会话已结束或请求无效")
        if action == "state" and not payload:
            return "json", self.state(self.review, self.revision)
        keys = {"divider": {"net", "rails", "load_ohm", "min_v", "assume_high_z"},
                "scan": {"files"}, "apply": {"edits"}, "sample": set(), "clear": set(),
                "bundle": set(), "report": set(), "triage": set(), "close": set(), "drawing": {"id"}}
        if action not in keys or set(payload) != keys[action] | {"revision"}:
            raise ValueError("操作或字段不受支持")
        if payload["revision"] != self.revision:
            raise ValueError("结果已在其他页面更新，请刷新后重试")
        if action in {"sample", "scan"}:
            if action == "scan" and not isinstance(payload["files"], dict):
                raise ValueError("请选择网表")
            new = Review.load(payload.get("files"))
        elif action in {"clear", "close"}:
            new = None
            self.closed = action == "close"
        elif not self.review:
            raise ValueError("请先导入网表")
        elif action == "apply":
            new = self.review.apply(payload["edits"])
        elif action == "divider":
            return "json", encode({"ok": True, "experiment": self.review.current.divider(payload)})
        elif action == "drawing":
            return "json", encode({"ok": True, "drawings": self.review.drawings(payload["id"])})
        elif action == "bundle":
            return "zip", self.review.bundle()
        else:
            return "html", self.review.current.html if action == "report" else self.review.current.sheet
        revision = token_hex(16)
        response = self.state(new, revision)
        self.review, self.revision = new, revision
        return "json", response
