"""Cross-check sparse two-rail coverage against exhaustive subsets and fresh ratings."""
from itertools import combinations
import json
from pathlib import Path
from random import Random

from margin_sentinel.config import load_config
from margin_sentinel.mcp_server import MCPServer
from margin_sentinel.normalize import Component
from margin_sentinel.pipeline import scan_netlist
from margin_sentinel.recheck import read_review
from margin_sentinel.review import plan_two_rails, rank_rails
from margin_sentinel.triage import analyze, triage
from scripts.paired_example import paired_runs

ROOT = Path(__file__).resolve().parents[1]


def plan(rows):
    return plan_two_rails(rows, rank_rails(rows))


def test_disjoint_top_two_miss_a_shared_return_and_do_not_change_the_review():
    parts = {}
    for i, (a, b) in enumerate([("A", "GND"), ("A", "GND"), ("B", "GND")] + [("HI", "LO")] * 4):
        key = "cap" + str(i)
        parts[key] = Component(key, f"C{i+1}", kind="capacitor", voltage_limit_v=10, pins={"1": a, "2": b})
    cfg = load_config(None)
    cfg["rails"] = {"GND": 0}
    report = analyze(parts, cfg, net="HI")
    p = report["rail_plan"]
    assert [r["net"] for r in report["rails"]] == ["A", "B", "HI", "LO"]
    assert p["first_two"]["covered"] == 3
    assert p["best"]["nets"] == ["HI", "LO"]
    assert p["best"]["joint"] == p["best"]["covered"] == 4
    assert p["gain"] == 1
    assert len(p["best"]["examples"]) == 3
    assert len(p["joint_checks"][0]["ids"]) == 4
    assert report["focus"]["companion"]["next"] == "LO"
    assert report["focus"]["companion"]["gain"] == 2
    assert report["summary"]["by_severity"]["unknown"] == 7
    assert cfg["rails"] == {"GND": 0}
    for values, pending, violations in (({"A": 5, "B": 3}, 4, 0), ({"HI": 12, "LO": 1}, 3, 4),
                                         ({"HI": 3, "LO": 3}, 7, 0)):
        result = analyze(parts, {**cfg, "rails": {**cfg["rails"], **values}})
        counts = result["summary"]["by_severity"]
        assert (counts["unknown"], counts["violation"]) == (pending, violations)


def test_no_spurious_inputs_or_complete_coverage_for_three_dependencies():
    assert not plan([])["best"]["nets"]
    rows = [("x", {"A", "B", "C"})]
    assert plan(rows)["more_missing"] == 1
    assert plan(rows)["best"]["nets"] == []
    assert plan(rows)["companions"] == []
    assert plan(rows + [("y", {"A"})])["best"]["nets"] == ["A"]


def test_sparse_ranking_matches_exhaustive_choices_and_fixed_first_net():
    random = Random(421)
    for _ in range(260):
        count = random.randint(1, 12)
        inputs = [f"NET-{i}" for i in range(count)]
        rows = [(str(i), set(random.sample(inputs, random.randint(1, min(count, 5)))))
                for i in range(random.randint(0, 40))]
        ranked = [r["net"] for r in rank_rails(rows)]
        obj = plan(rows)

        def covered(nets):
            return sum(deps <= set(nets) for _, deps in rows)

        assert sum(obj[k] for k in ("one_missing", "two_missing", "more_missing")) == len(rows)
        best = max((covered(c) for c in combinations(ranked, min(2, len(ranked)))))
        assert obj["best"]["covered"] == best == covered(obj["best"]["nets"])
        assert obj["gain"] == best - covered(ranked[:2])
        assert obj == plan(list(reversed(rows)))
        mates = {p["first"]: p for p in obj["companions"]}
        for first in ranked:
            choices = [n for n in ranked if n != first]
            scores = [covered([first, next_net]) for next_net in choices]
            if not scores or max(scores) == covered([first]):
                assert first not in mates
                continue
            companion = mates[first]
            assert companion["next"] == choices[scores.index(max(scores))]
            assert companion["covered"] == max(scores)
            assert companion["added"] == max(scores) - covered([first])
            assert companion["gain"] == max(scores) - scores[0]


def test_repeated_pins_and_disconnected_inputs_do_not_inflate_pairs():
    parts = {
        "r": Component("r", "R1", kind="resistor", pins={"1": "HI", "2": "LO", "3": "LO"},
                       resistance_ohm=1000, power_limit_w=.25, voltage_limit_v=10, current_limit_a=.1),
        "c": Component("c", "C1", kind="capacitor", pins={"1": "N", "2": "<unconnected>"},
                       voltage_limit_v=10),
        "chip": Component("chip", "U1", kind="ic", pins={"1": "X", "2": "Y"}, current_limit_a=.2),
    }
    sheet = analyze(parts, load_config(None))
    assert [r["net"] for r in sheet["rails"]] == ["HI", "LO"]
    row, = sheet["rail_plan"]["joint_checks"]
    assert row["ids"] == ["current:r", "power:r", "voltage:r"]
    assert sheet["rail_plan"]["best"]["covered"] == 3
    assert sheet["input_labels"]["power:r"] == "R1 · 功率裕量"


def test_pin_checks_use_only_the_selected_endpoints_of_a_three_net_device(tmp_path):
    folder = ROOT / "examples/pins"
    cfg = json.loads((folder/"config.json").read_text(encoding="utf-8"))
    for net in ("DRIVE", "RETURN", "LOAD"):
        del cfg["rails"][net]
    config = tmp_path/"input.json"
    config.write_text(json.dumps(cfg), encoding="utf-8")
    source = scan_netlist(folder/"bench.enet", out_dir=tmp_path, config_path=config, review=True)
    result = triage(Path(source["study"]["json"]), tmp_path)
    plan = read_review(Path(result["html"]))["rail_plan"]
    assert plan["two_missing"] == 2 and plan["more_missing"] == 1
    assert plan["best"]["covered"] == 1
    assert {frozenset(r["nets"]): r["ids"] for r in plan["joint_checks"]} == {
        frozenset(["DRIVE", "RETURN"]): ["pin.VGS:switch"],
        frozenset(["LOAD", "RETURN"]): ["pin.VDS:switch"],
    }


def test_pair_plan_and_focused_mcp_response_do_not_include_every_edge(tmp_path):
    folder = ROOT / "examples/paired"
    run = scan_netlist(folder/"bench.enet", config_path=folder/"config.json",
                       out_dir=tmp_path, review=True, report_name="paired")
    source = Path(run["study"]["html"])
    original = source.read_bytes()
    server = MCPServer()

    def invoke(**kw):
        response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "margin_sentinel_triage",
                       "arguments": {"report": str(source), "out_dir": str(tmp_path), **kw}}})
        return json.loads(response["result"]["content"][0]["text"])

    full = invoke()
    single = invoke(net="LO")
    assert full["rail_plan"]["best"]["covered"] == 4
    assert full["rail_plan"]["first_two"]["covered"] == 3
    assert not {"joint_checks", "companions"} & full["rail_plan"].keys()
    assert "rail_plan" not in single and "input_labels" not in single and "input_labels" not in full
    assert single["focus"]["rail_view"] == Path(full["html"]).as_uri() + "#rail=LO"
    assert single["focus"]["companion"]["next"] == "HI"
    assert single["focus"]["companion"]["added"] == 4
    assert full["html"] == single["html"]
    expected = read_review(ROOT / "demo/paired.html")
    runs = paired_runs(source, tmp_path)
    assert expected.pop("paired_runs") == runs
    assert expected == read_review(Path(full["json"]))
    assert len({r["review_sha256"] for r in runs}) == len(runs) == 8
    assert runs[-1]["counts"]["unknown"] == 7
    assert sum(c["reason"] == "zero_voltage_differential" for c in runs[-1]["checks"]) == 4
    assert original == source.read_bytes()
