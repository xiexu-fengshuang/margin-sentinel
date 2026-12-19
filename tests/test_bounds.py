"""Independent checks for constraints involving unmeasured DC potentials."""
from decimal import Decimal
import json
import math
from pathlib import Path
from random import Random

import pytest

from margin_sentinel import bounds
from margin_sentinel.cli import main
from margin_sentinel.config import load_config, PIN_IDENTITY
from margin_sentinel.normalize import Component
from margin_sentinel.recheck import read_review
from margin_sentinel.triage import analyze, triage

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "demo/bridge.study.html"


def cap(ref, a, b, value=10, *, strict=True):
    return Component(ref, ref, kind="capacitor", voltage_limit_v=value, pins={"1": a, "2": b},
                     voltage_limit_class="absolute" if strict else "operating")


def model(*parts, rails=None, **opts):
    cfg = load_config(None)
    cfg.update(rails=rails or {}, **opts)
    return analyze({p.component_id: p for p in parts}, cfg)


def verify_proof(graph):
    for proof in graph["conflicts"]:
        steps = [graph["edges"][i] for i in proof["path"]]
        assert all(a["end"] == b["start"] for a, b in zip(steps, steps[1:]))
        a, b = steps[0], steps[-1]
        if a["start_v"] is None:
            assert a["start"] == b["end"] and b["end_v"] is None
        else:
            assert b["end_v"] is not None
        given = Decimal(str(b["end_v"] or 0)) - Decimal(str(a["start_v"] or 0))
        allowed = sum(Decimal(str(e.get("limit_v_decimal", e["limit_v"]))) for e in steps)
        assert float(given) == proof["required_v"] and float(allowed) == proof["allowed_v"]
        assert given > allowed or given == allowed and any(e["strict"] for e in steps)


@pytest.mark.parametrize("case,alt,code,expected", [
    ("基准", False, 1, (14, 10)), ("边界重合", False, 1, (10, 10)),
    ("降压", False, 0, (8, 10)), ("基准", True, 0, (8, 16)),
])
def test_public_interactive_examples_and_opt_in_gate(tmp_path, capsys, case, alt, code, expected):
    args = ["triage", "--report", str(BRIDGE), "--condition", case, "--out", str(tmp_path)]
    if alt:
        args.append("--candidate")
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert main(args + ["--fail-on-conflict"]) == code
    assert result == json.loads(capsys.readouterr().out)
    assert result["summary"]["by_severity"] == {"unknown": 2, "critical": 0, "violation": 0, "pass": 0}
    graph = read_review(Path(result["json"]))["bounds"]
    assert graph["summary"]["conflicts"] == code
    assert result["review_sha256"] == read_review(BRIDGE)["review_sha256"]
    page = read_review(ROOT / "demo/bridge.html")
    shown, = [r["sheet"] for r in page["cases"] if r["sheet"]["candidate"] == alt
              and r["sheet"]["condition"] == case]
    assert shown == read_review(Path(result["html"])) == read_review(Path(result["json"]))
    if code:
        row = result["top_conflicts"][0]["midpoint"]
        assert result["top_conflicts"][0]["refs"] == ["C2", "C1"]
        verify_proof(graph)
    else:
        row, = result["top_intervals"]
    assert row["net"] == "MID" and row["lower"]["strict"] and row["upper"]["strict"]
    assert (row["lower"]["v"], row["upper"]["v"]) == expected


def test_do_not_contaminate_other_branches_or_promote_an_existing_violation():
    data = model(cap("C1", "A", "BUS"), cap("C2", "GND", "A"), cap("C3", "GND", "B"),
                 cap("C4", "GND", "BUS"), cap("C5", "Y", "Z"), rails={"BUS": 21})
    assert data["summary"]["by_severity"]["violation"] == 1
    graph = data["bounds"]
    verify_proof(graph)
    assert graph["summary"] == {"checks": 4, "groups": 3, "nets": 4, "bounded": 1, "one_sided": 0,
                                "unbounded": 2, "conflicts": 1, "conflicted_nets": 1,
                                "skipped_nets": 0, "status": "conflict"}
    assert all(e["ref"] != "C4" for e in graph["edges"])
    b, y, z = graph["intervals"]
    assert b["net"] == "B" and (b["lower"]["v"], b["upper"]["v"]) == (-10, 10)
    assert y["lower"] is y["upper"] is z["lower"] is z["upper"] is None


@pytest.mark.parametrize("strict", [True, False])
def test_decimal_equality_parallel_edges_and_transitive_strictness(strict):
    parts = [cap("C1", "A", "HI", .1, strict=False), cap("C2", "LO", "A", .2, strict=False),
             cap("C3", "HI", "A", .1, strict=strict)]
    graph = model(*parts, rails={"LO": -.1, "HI": .2})["bounds"]
    assert graph == model(*reversed(parts), rails={"LO": -.1, "HI": .2})["bounds"]
    assert graph["summary"]["checks"] == 3 and len(graph["edges"]) == 2
    if strict:
        verify_proof(graph)
        assert graph["conflicts"][0]["excess_v"] == 0
    else:
        row, = graph["intervals"]
        assert row["lower"]["v"] == row["upper"]["v"] == .1
        assert not row["lower"]["strict"] and not row["upper"]["strict"]


def test_two_unknowns_mixed_power_current_and_negative_anchor():
    r = Component("r", "R1", kind="resistor", pins={"1": "A", "2": "B"}, resistance_ohm=4,
                  current_limit_a=.5, power_limit_w=1)
    parts = [r, cap("C1", "A", "HI", 1), cap("C2", "LO", "B", 3)]
    g = model(*parts, rails={"LO": -4, "HI": 2})["bounds"]
    verify_proof(g)
    proof, = g["conflicts"]
    assert proof["excess_v"] == 0 and len(proof["path"]) == 3
    assert g["edges"][proof["path"][1]]["rule"] == "current"
    r.current_estimate_a = .3
    g = model(*parts, rails={"LO": -4, "HI": 1})["bounds"]
    assert not g["conflicts"]
    assert [(i["net"], i["lower"]["v"], i["upper"]["v"]) for i in g["intervals"]] == [
        ("A", 0, 1), ("B", -2, -1)]
    assert "power" in {e["rule"] for e in g["edges"]}
    assert "current" not in {e["rule"] for e in g["edges"]}


def test_sqrt_rounds_outwards_and_policy_multiplier_is_applied_before_sqrt():
    r = Component("r", "R1", kind="resistor", pins={"1": "GND", "2": "N"},
                  resistance_ohm=4, power_limit_w=1)
    g = model(r, severity={"violation_at": .5, "critical_at": .4})["bounds"]
    upper = g["intervals"][0]["upper"]
    assert upper["v"] == math.sqrt(2)
    from decimal import localcontext
    with localcontext() as ctx:
        ctx.prec = 100
        assert Decimal(upper["v_decimal"]) ** 2 > 2


def test_no_supported_equations_when_known_unconnected_or_disabled():
    for kwargs in ({"rails": {"A": 11}}, {"checks": {"voltage": False}}):
        data = model(cap("C1", "GND", "A"), cap("C2", "X", "<unconnected>"), **kwargs)
        assert data["bounds"]["summary"]["status"] == "no_constraints"


def pin(pos, neg, mode="operating", ref="U1", low=4.65, high=5.5):
    target = json.loads((ROOT / "examples/operating/config.json").read_text(encoding="utf-8"))["pin_limits"]["U1"]
    spec = target["limits"]["VIN"]
    spec.update(mode=mode, max_v=high)
    if mode == "operating":
        spec["min_v"] = low
    else:
        del spec["min_v"]
    part = Component(ref, ref, kind="ic", pins={"1": pos, "EP": neg}, pin_names={"1": "VIN", "EP": "PowerPAD"},
                     **{k: target[k] for k in PIN_IDENTITY})
    return part, {ref: target}


@pytest.mark.parametrize("pos,neg,mode,expected", [
    ("N", "R", "forward", (None, 4.5)), ("N", "R", "upper", (None, 4.5)),
    ("R", "N", "upper", (-6.5, None)), ("N", "R", "magnitude", (-6.5, 4.5)),
    ("N", "R", "operating", (3.65, 4.5)), ("R", "N", "operating", (-6.5, -5.65)),
])
def test_bound_directions_preserve_pin_identity(pos, neg, mode, expected):
    part, cfg = pin(pos, neg, mode)
    g = model(part, rails={"R": -1}, pin_limits=cfg)["bounds"]
    row, = g["intervals"]
    assert tuple(row[k]["v"] if row[k] else None for k in ("lower", "upper")) == expected
    assert all(row[k]["strict"] == (mode != "operating") for k in ("lower", "upper") if row[k])
    assert g["summary"]["one_sided"] == int(None in expected)
    assert all("pin.VIN:" in e["id"] and "config:pin_limits" in e["limit_source"] for e in g["edges"])


def test_missing_pin_connection_cannot_supply_a_bound():
    part, cfg = pin("<unconnected>", "GND")
    assert not model(part, pin_limits=cfg)["bounds"]["edges"]


def test_floating_cycle_needs_no_ground_reference():
    a, acfg = pin("X", "Y")
    b, bcfg = pin("Y", "X", ref="U2")
    g = model(a, b, pin_limits={**acfg, **bcfg})["bounds"]
    verify_proof(g)
    proof, = g["conflicts"]
    assert proof["required_v"] == 0 and proof["allowed_v"] == -9.3
    assert proof["start"] == proof["end"] and not proof["strict"] and "midpoint" not in proof


def test_operating_lower_bound_can_conflict_with_a_capacitor_at_exact_limit():
    part, cfg = pin("N", "GND")
    g = model(part, cap("C", "N", "GND", 4.65), pin_limits=cfg)["bounds"]
    assert g["conflicts"][0]["strict"] and g["conflicts"][0]["excess_v"] == 0
    verify_proof(g)


def test_self_loop_on_identical_nets_is_not_assigned_a_fake_voltage():
    part, cfg = pin("N", "N")
    g = model(part, pin_limits=cfg)["bounds"]
    assert len(g["conflicts"][0]["path"]) == 1
    verify_proof(g)


def test_partial_analysis_is_explicit_and_does_not_pass_the_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bounds, "MAX_RELAXATIONS", 0)
    assert main(["triage", "--report", str(BRIDGE), "--out", str(tmp_path), "--fail-on-conflict"]) == 2
    data = json.loads(capsys.readouterr().out)
    assert data["bound_summary"]["status"] == "incomplete"
    assert data["bound_summary"]["skipped_nets"] == 1
    assert data["top_conflicts"] == data["top_intervals"] == []


def test_seeded_networks_match_independent_simple_path_enumeration(monkeypatch):
    """Do not use the solver's reduction, weights or shortest paths as the oracle."""
    rand = Random(4412)
    cfg = {"rails": {"P": 3, "Q": -2}}
    fixed = cfg["rails"]
    nodes = ["A", "B", "C", "D"]
    endpoints = [*nodes, *fixed]
    for _ in range(250):
        # Keep unknowns connected, then add arbitrary directed inequalities.
        arcs = [(nodes[i], nodes[i+1], rand.randint(-2, 5), bool(rand.getrandbits(1))) for i in range(3)]
        for _ in range(rand.randrange(12)):
            u, v = rand.choices(endpoints, k=2)
            if u not in fixed or v not in fixed:
                arcs.append((u, v, rand.randint(-3, 6), bool(rand.getrandbits(1))))
        def inequalities(*_):
            for i, (u, v, limit, strict) in enumerate(arcs):
                yield u, v, Decimal(limit), strict, dict(id=str(i), ref=str(i), rule="pin_voltage",
                                                       rule_label="", limit_source="", formula="")
        monkeypatch.setattr(bounds, "_constraints", inequalities)
        graph = bounds.network_bounds({}, cfg, [], [])
        # Enumerate simple paths between the original (unfolded) terminals.
        lower, upper, impossible = {}, {}, []
        def walk(start, current, visited, weight, open_end):
            for u, v, limit, strict in arcs:
                if u != current:
                    continue
                total, is_open = weight + limit, strict or open_end
                if v == start:
                    impossible.append(total < 0 or (total == 0 and is_open))
                if v in visited:
                    continue
                if start in fixed and v in fixed:
                    need = fixed[v] - fixed[start]
                    impossible.append(need > total or need == total and is_open)
                    continue
                if start in fixed:
                    upper.setdefault(v, []).append((fixed[start] + total, not is_open))
                elif v in fixed:
                    lower.setdefault(start, []).append((fixed[v] - total, is_open))
                    continue
                walk(start, v, visited | {v}, total, is_open)
        for node in endpoints:
            walk(node, node, {node}, 0, False)
        assert bool(graph["conflicts"]) == any(impossible), arcs
        verify_proof(graph)
        if graph["conflicts"]:
            continue
        assert len(graph["intervals"]) == 4
        for item in graph["intervals"]:
            v = item["net"]
            a, b = item["lower"], item["upper"]
            assert ((a["v"], a["strict"]) if a else None) == max(lower.get(v, []), default=None)
            assert ((b["v"], not b["strict"]) if b else None) == min(upper.get(v, []), default=None)

def test_mcp_returns_the_conflict_as_evidence_with_the_original_unknowns(tmp_path):
    from margin_sentinel.mcp_server import MCPServer
    response = MCPServer().handle({"jsonrpc": "2.0", "method": "tools/call", "id": 1, "params": {
        "name": "margin_sentinel_triage", "arguments": {"report": str(BRIDGE), "out_dir": str(tmp_path)}
    }})["result"]
    assert not response.get("isError")
    result = json.loads(response["content"][0]["text"])
    assert result == triage(BRIDGE, tmp_path)
    assert result["summary"]["by_severity"]["unknown"] == 2
    assert result["bound_summary"]["status"] == "conflict"
    assert result["top_conflicts"][0]["allowed_v"] == 20
    assert "bounds" not in result


def test_long_path_keeps_all_evidence():
    parts = [cap("C"+str(i), "N"+str(i), "N"+str(i+1), 1) for i in range(80)]
    full = model(*parts, rails={"N0": -5, "N80": 75})["bounds"]
    conflict, = full["conflicts"]
    assert len(conflict["path"]) == 80 and conflict["excess_v"] == 0
    assert len(full["edges"]) == 160
    verify_proof(full)
