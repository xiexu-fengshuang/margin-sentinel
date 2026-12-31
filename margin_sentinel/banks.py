"""Ground-referenced capacitor screening. No estimates enter the original verdict."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import math
from pathlib import Path

from .config import DEFAULT_CONFIG
from .rail_drafts import domain_voltage
from .rail_pins import pin_review
from .recheck import restore_components, verified_review
from .rules import classify, named_rail, rail_voltage, voltage_critical_at


def _proposal(net, cfg, draft, disputed, proof, conflict):
    v, source = rail_voltage(net, cfg)
    if source == "config rails":
        return v, "当前配置或补录"
    if conflict:
        return None, conflict
    if net in disputed:
        return None, "候选电压冲突，需核实"
    if draft is not None:
        hint = draft.get(net)
        if hint:
            v = hint["voltage_v"]
            source = ("器件属性建议" if any(e["source"] in ("power_symbol", "component_output_voltage")
                                       for e in hint["evidence"]) else "网名建议")
    elif v is None:  # CLI snapshots do not retain arbitrary component properties.
        token = named_rail(net, DEFAULT_CONFIG["rail_name_patterns"])
        v = token[0] if token else domain_voltage(net)
        source = "网名建议"
    if proof:
        if v is not None and v != proof["voltage_v"]:
            return None, "引脚标注与建议冲突，需核实"
        return proof["voltage_v"], "网名与多个供电引脚相符"
    if v is None:
        return None, "缺电压依据"
    return v, "网名建议" if source == "rail name" else source


def screen(doc, *, rise_pct=5, drafts=None, disputed=(), use_pins=True):
    """Compare the nominal and adverse supply magnitude on the same fixed snapshot."""
    if type(rise_pct) not in (float, int) or not 0 <= rise_pct <= 100:
        raise ValueError("supply increase must be 0–100 percent")
    cfg = {**doc["config"], "_review_defaults": doc["snapshot"]["defaults"]}
    result = {"review_sha256": doc["review_sha256"], "rise_pct": rise_pct,
              "total": 0, "screened": 0, "changed": 0, "groups": [], "writeback": False}
    if not cfg["checks"].get("voltage", True):
        return result
    components = restore_components(doc["snapshot"])
    evidence, blocked = pin_review(components, drafts) if use_pins else ({}, {})
    selected = defaultdict(list)
    for c in components.values():
        if c.kind != "capacitor" or len(c.pins) != 2:
            continue
        ends = set(c.pins.values())
        if (len(ends) != 2 or "GND" not in ends or "<unconnected>" in ends or not all(ends)
                or not all(type(x) in (int, float) and math.isfinite(x) and x > 0
                           for x in (c.capacitance_f, c.voltage_limit_v))):
            continue
        net, = ends - {"GND"}
        selected[net].append(c)
    ground, _ = rail_voltage("GND", cfg)
    for net, caps in selected.items():
        proof = evidence.get(net)
        v, source = _proposal(net, cfg, drafts, disputed, proof, blocked.get(net))
        if ground != 0:
            v, source = None, "GND 未固定为 0 V"
        elif v == 0:
            v, source = None, "同电位，需核实连接"
        high = None if v is None else float(Decimal(str(v))*(1+Decimal(str(rise_pct))/100))
        if high is not None and not math.isfinite(high):
            raise ValueError("supply outside supported range")
        rows = []
        for c in caps:
            cls, limit = c.voltage_limit_class, c.voltage_limit_v
            critical, profile = voltage_critical_at(c, cfg, cls)
            boundary = (None if cls == "operating" else
                        float(Decimal(str(limit)) * Decimal(str(critical))))
            ratio = None if v is None else abs(high)/limit
            row = {"ref": c.designator, "id": "voltage:" + c.component_id, "limit_v": limit,
                   "critical_v": boundary, "limit_class": cls, "profile": profile,
                   "limit_source": c.voltage_limit_source, "ratio": ratio, "nominal": None, "high": None}
            if ratio is not None:
                row.update(nominal=classify(abs(v)/limit, cfg, cls, critical),
                           high=classify(ratio, cfg, cls, critical))
            rows.append(row)
        rows.sort(key=lambda r: (r["nominal"] == r["high"], r["critical_v"] or r["limit_v"], r["ref"]))
        changed = sum(r["nominal"] != r["high"] for r in rows)
        result["total"] += len(rows)
        result["screened"] += len(rows) if v is not None else 0
        result["changed"] += changed
        result["groups"].append({
            "net": net, "reference": "GND", "voltage_v": v, "high_v": high, "source": source,
            "pins": proof["pins"] if proof else [], "changed": changed,
            "critical_v": min((r["critical_v"] for r in rows if r["critical_v"] is not None), default=None),
            "limit_v": min(r["limit_v"] for r in rows), "rows": rows})
    result["groups"].sort(key=lambda g: (not any(r["high"] == "violation" for r in g["rows"]),
                                         -g["changed"], g["voltage_v"] is None, -len(g["rows"]), g["net"]))
    return result


def from_report(path: Path, rise_pct=5):
    doc, sha = verified_review(path)
    return screen({**doc, "review_sha256": sha}, rise_pct=rise_pct)
