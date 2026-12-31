"""Reproduce the judged scenarios from source with one standard-library command."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.recheck import read_review
from margin_sentinel.review import digest
from scripts.agent_case import check_page as check_agent
from scripts.agent_matrix import check_page as check_matrix
from scripts.bridge_example import CASES, sweep
from scripts.divider_lab import check_page as check_dividers
from scripts.codex_trial import TRACE as CODEX_TRIAL, verify as verify_trial
from scripts.verify_codex import SAVED as CODEX_RATING, verify as verify_rating
from scripts.lab_notes import check_page as check_notes
from scripts.model_lab import check_page
from scripts.paired_example import paired_runs


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def cli(*args, expected=0):
    proc = subprocess.run([sys.executable, "-m", "margin_sentinel.cli", *map(str, args)],
                          cwd=ROOT, capture_output=True, encoding="utf-8")
    require(proc.returncode == expected,
            f"{args[0]}: exit {proc.returncode}, expected {expected}\n{proc.stderr[:1000]}")
    output = json.loads(proc.stdout)
    require(output["ok"], f"{args[0]} did not complete")
    return output


def report(result):
    data = read_review(Path(result["study"]["html"]))
    checksum = data.pop("review_sha256")
    require(checksum == digest(data) == result["study"]["review_sha256"], "study checksum mismatch")
    return data


def check_pins(out: Path):
    """Supplement the six recorded scenarios with an independent signed DC case."""
    directory = ROOT / "examples/pins"
    result = cli("scan", "--netlist", directory/"bench.enet", "--config", directory/"config.json",
                 "--study", directory/"plan.json", "--report-name", "pins", "--out", out,
                 "--fail-on", "violation", expected=1)
    data = report(result)
    rows = {r["name"]: {f["id"]: f for f in r["findings"]} for r in data["original"]["runs"]}
    part = rows["源极下移"]["voltage:switch"]
    gate = rows["源极下移"]["pin.VGS:switch"]
    require(part["severity"] == "pass" and gate["severity"] == "violation"
            and gate["ratio"] == 1.0833 and gate["inputs"]["signed_v"] == 13
            and rows["栅极负偏"]["pin.VGS:switch"]["inputs"]["signed_v"] == -13
            and rows["基准"]["pin.VOUT_HI:regulator"]["ratio"] == 0
            and rows["输入掉电"]["pin.VOUT_HI:regulator"]["ratio"] == 11
            and rows["输出负偏"]["pin.VOUT_LO:regulator"]["severity"] == "violation",
            "pin references or polarity changed")
    print("+    Q1   part 26.7% vs VGS 108.3%   |   U2 output held after supply loss   |   gate exit 1")
    return {"conditions": len(rows), "part_ratio": part["ratio"], "vgs_ratio": gate["ratio"],
            "pin_checks": result["summary"]["by_rule"]["pin_voltage"], "exit": 1}


def check_window(out: Path):
    """A low absolute-stress ratio can still leave an input below its working minimum."""
    source = ROOT / "examples/operating"
    result = cli("scan", "--netlist", source/"bench.enet", "--config", source/"config.json",
                 "--study", source/"plan.json", "--report-name", "operating", "--out", out,
                 "--llm", "host", "--llm-responses", ROOT/"docs/host-run/ip5306-bound.json",
                 "--fail-on", "violation", expected=1)
    doc = report(result)
    rows = {r["name"]: {f["rule"]: f for f in r["findings"]} for r in doc["original"]["runs"]}
    status = [(case["voltage"]["severity"], case["pin_voltage"]["severity"],
               case["pin_voltage"]["inputs"]["margin_v"]) for case in rows.values()]
    require(status == [("critical", "pass", .35), ("pass", "violation", -.2),
                       ("pass", "critical", 0), ("critical", "critical", 0),
                       ("critical", "violation", -.1), ("violation", "violation", -.6)],
            "absolute ceiling and operating interval disagree with expected results")
    require(doc["extractions"][0]["host_hash_matched"] and
            doc["extractions"][0]["source_lines"]["voltage_max_v"] == 10,
            "expected a bound IP5306 VIN extraction")
    published = read_review(ROOT / "demo/operating.study.html")
    checksum = published.pop("review_sha256")
    require(checksum == digest(doc) and doc == published, "published operating input differs")
    print("+    VIN  4.45 V is at 74.2% of 6 V but 200 mV below the 4.65 V minimum   |   gate exit 1")
    return {"conditions": len(rows), "margins_v": [s[2] for s in status], "exit": 1}


def check_paired(out: Path):
    """Regenerate the public pairing demo and verify each displayed CLI outcome."""
    sample = ROOT / "examples/paired"
    first = cli("scan", "--netlist", sample/"bench.enet", "--config", sample/"config.json",
                "--review", "--report-name", "paired", "--out", out)
    source = first["study"]["html"]
    published = read_review(ROOT / "demo/paired.html")
    expected = published.pop("paired_runs")
    sheet = cli("triage", "--report", source, "--out", out)
    require(read_review(Path(sheet["json"])) == published, "paired checklist changed")
    plan = sheet["rail_plan"]
    require(plan["first_two"]["covered"] == 3 and plan["best"]["covered"] == 4
            and plan["best"]["nets"] == ["HI", "LO"] and plan["gain"] == 1,
            "unexpected two-rail recommendation")
    require(len(expected) == 8 and paired_runs(Path(source), out) == expected,
            "published pair hypotheses differ from a fresh replay")
    seen = []
    for row in expected:
        # The fixture is checked against its fixed inputs. Never execute text from HTML.
        args = [arg for net, v in row["rails"].items() for arg in ("--rail", f"{net}={v:g}")]
        result = cli("recheck", "--report", source, "--out", out, *args)
        data = report(result)
        findings = data["original"]["runs"][0]["findings"]
        checks = [{"ref": f["designator"], "severity": f["severity"],
                   "reason": f["unknown_reason"], "ratio": f["ratio"]}
                  for f in sorted(findings, key=lambda f: f["designator"])]
        require(result["recheck"]["parent_sha256"] == published["review_sha256"]
                and result["study"]["review_sha256"] == row["review_sha256"]
                and result["summary"]["by_severity"] == row["counts"] and checks == row["checks"],
                "paired command disagrees with the displayed experiment")
        seen.append([row["counts"][k] for k in ("pass", "violation", "critical", "unknown")])
    require(seen == [[3, 0, 0, 4], [2, 0, 0, 5], [2, 0, 0, 5], [1, 0, 0, 6], [1, 0, 0, 6],
                     [0, 4, 0, 3], [0, 0, 4, 3], [0, 0, 0, 7]], "unexpected two-rail results")
    print("+    HI/LO  4 covered vs 3 ranked   |   8 CLI rechecks including equal potentials")
    return {"pairs": 6, "runs": len(seen), "gain": plan["gain"], "covered": plan["best"]["covered"]}


def check_bridge(out: Path):
    case = ROOT / "examples/bridge"
    run = cli("scan", "--netlist", case/"bench.enet", "--config", case/"config.json",
              "--study", case/"plan.json", "--report-name", "bridge", "--out", out)
    source = Path(run["study"]["html"])
    report(run)
    require(read_review(source) == read_review(ROOT / "demo/bridge.study.html"), "bridge report changed")
    preview = read_review(ROOT / "demo/bridge.html")["cases"]
    require(len(preview) == len(CASES), "bridge preview missing cases")
    evidence = []
    for i, (label, condition, candidate) in enumerate(CASES):
        args = ["triage", "--report", source, "--out", out, "--condition", condition, "--fail-on-conflict"]
        if candidate:
            args.append("--candidate")
        sheet = cli(*args, expected=int(i < 2))
        require(sheet["review_sha256"] == run["study"]["review_sha256"]
                and sheet["summary"]["by_severity"]["unknown"] == 2, "a missing midpoint was inferred")
        full = read_review(Path(sheet["json"]))
        values = sweep(source, condition, candidate)
        require(preview[i] == {"sheet": full, "label": label, "sweep": values}
                and read_review(Path(sheet["html"])) == full, "bridge viewer differs from source")
        if i < 2:
            proof, = sheet["top_conflicts"]
            require(proof["required_v"] == values["bus_v"] and proof["allowed_v"] == 20
                    and proof["strict"] and proof["refs"] == ["C2", "C1"], "wrong bridge proof")
            row = proof["midpoint"]
        else:
            row, = sheet["top_intervals"]
        lo, hi = row["lower"], row["upper"]
        require((lo["v"], hi["v"]) == [(14, 10), (10, 10), (8, 10), (8, 16)][i]
                and lo["strict"] and hi["strict"], "wrong midpoint constraint")
        for point in values["points"]:
            inside = lo["v"] < point["mid_v"] < hi["v"]
            violation = any(point[k][2] == "violation" for k in ("C1", "C2"))
            require(inside != violation, "forward sweep contradicts the inverse constraint")
        evidence.append({"label": label, "samples": len(values["points"]), "exit": int(i < 2),
                         "bounds": sheet["bound_summary"]})
    print("+    MID  24 V and 20 V conflicts   |   18 V needs (8,10) V   |   176 forward samples")
    return evidence


def check_codex(out: Path):
    verify_rating(json.loads(CODEX_RATING.read_bytes()), out/"codex-rating")
    trial = verify_trial(json.loads(CODEX_TRIAL.read_bytes()))
    require(trial == {"calls": 6, "objectives": 4, "combinations": 16}, "Codex trace changed")
    for case, page, expected in (("bus", "options", ["C1", "R1"]), ("corners", "options-corners", ["R1"])):
        src = ROOT/f"demo/{case}.study.html"
        result = cli("options", "--report", src, "--out", out)
        require(result["clear"]["solutions"] == [expected] and result["pass"]["minimum"] == 3,
                "minimum ratings changed")
        require(Path(result["html"]).read_text(encoding="utf-8") ==
                (ROOT/f"demo/{page}.html").read_text(encoding="utf-8"), "options page differs")
        replay = cli("recheck", "--report", src, "--out", out, "--study", result["clear"]["study"])
        counts = replay["study"]["candidate"]["by_severity"]
        require(counts["violation"] == counts["unknown"] == 0 and counts["critical"] == 3-len(expected)
                and replay["verdict"] == "fail", "selected study cannot be reproduced")
    print("+    Codex replay  |   VIN 6 V, 6 MCP calls, 4 goals verified against 16 combinations")
    return trial


def check(out: Path, *, live=False, work_root=None):
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    case = ROOT / "examples/study"
    response = ROOT / "docs/host-run/ip5306-bound.json"
    base = ("scan", "--netlist", case/"bus.enet", "--out", out, "--config", case/"config.json",
            "--llm", "host", "--datasheets", ROOT/"fixtures/datasheets")
    evidence = {"version": __version__, "mode": "live" if live else "offline"}

    schematic = ROOT / "demo/marginal.study.html"
    if live:
        doctor = cli("doctor", "--probe")
        status = doctor["doctor"]
        require(status["connected"] and status["versionMatch"], "editor readiness failed")
        evidence["editor"] = {"version": doctor["version"], "connected": status["connected"],
                              "versionMatch": status["versionMatch"]}
        options = ["--work-root", work_root.resolve()] if work_root else []
        project = next((ROOT/"cases/marginal").glob("*.eprj3"))
        result = cli("scan", "--project", project, "--schematic", "--study", ROOT/"demo/conditions.json",
                     "--report-name", "marginal", "--out", out, "--fail-on", "violation", *options, expected=1)
        require(not result["warnings"], f"live export warnings: {result['warnings']}")
        require(result["study"]["schematic"]["previews"] == 1, "expected one exported SVG")
        schematic = Path(result["study"]["html"])
    hit = cli("locate", "--report", schematic, "--ref", "C1")
    point = hit["location"]
    data = read_review(schematic)
    require(digest({k:v for k,v in data.items() if k != "review_sha256"}) == data["review_sha256"],
            "schematic report checksum mismatch")
    require([point["x"], point["y"]] == [650,610], "unexpected C1 location")
    ratios = [next(f["ratio"] for f in data[k]["envelope"] if f["id"] == "voltage:gge1")
              for k in ("original", "candidate")]
    require(ratios == [1.04,0.65], "C1 comparison changed")
    evidence["schematic"] = dict(page=hit["page"], x=point["x"], y=point["y"], ratios=ratios,
                                 source="fresh export" if live else "saved export")
    print(f"1/6  C1   {hit['page']}  (650, 610)   104% -> 65%   [{evidence['schematic']['source']}]")

    req = out / "requests.json"
    missing = cli(*base, "--report-name", "missing", "--study", case/"plan.json", "--llm-requests-out", req)
    request, = json.loads(req.read_text(encoding="utf-8"))["requests"]
    require(missing["study"]["candidate"]["verdict"] == "incomplete", "U1 passed without evidence")
    require(request["id"] == "datasheet:C181692", "unexpected host request")
    # Negative control: leave the absolute-max claim intact and substitute the
    # operating value from another section of the same datasheet.
    wrong = json.loads(response.read_text(encoding="utf-8"))
    wrong[request["id"]]["voltage_max_v"] = 5.5
    wrong[request["id"]]["evidence"] = "故意填错的测试输入，把 5.5 V 推荐值标为绝对最大值。"
    fabricated = out / "negative-control.json"
    fabricated.write_text(json.dumps(wrong, ensure_ascii=False, indent=2), encoding="utf-8")
    reject = cli(*base, "--report-name", "rejected", "--review", "--llm-responses", fabricated,
                 "--fail-on", "unknown", expected=1)
    trace, = reject["llm"]["extractions"]
    require(trace["rejected"].get("voltage_max_v") == "not_absolute_or_rated" and not trace["applied"],
            "accepted an operating value as absolute")
    evidence["negative_control"] = {"voltage_v": 5.5, "reason": trace["rejected"]["voltage_max_v"],
                                    "exit": 1, "verdict": reject["verdict"]}
    print("2/6  U1   no response -> incomplete   |   5.5 V mislabelled as absolute -> rejected")

    checked = cli(*base, "--report-name", "bus", "--study", case/"plan.json",
                  "--llm-responses", response, "--fail-on", "violation", expected=1)
    trace, = checked["llm"]["extractions"]
    require(trace["host_hash_matched"] and trace["text_sha256"] == request["text_sha256"]
            and trace["values"]["voltage_max_v"] == 6 and trace["source_lines"]["voltage_max_v"] == 10,
            "source text no longer matches the host response")
    require(checked["study"]["candidate"]["verdict"] == "pass" and checked["verdict"] == "fail",
            "candidate must not override the original gate")
    evidence["host"] = {"part": trace["part"], "text_sha256": request["text_sha256"],
                        "voltage_v": trace["values"]["voltage_max_v"], "line": trace["source_lines"]["voltage_max_v"],
                        "requests": checked["llm"]["extraction_requests"]}
    print("3/6  U1   6 V confirmed at line 10   |   text SHA-256 matches the saved host response")

    corners = cli(*base, "--report-name", "corners", "--study", case/"corners.json",
                  "--llm-responses", response, "--fail-on", "violation", expected=1)
    doc = report(corners)
    def power(variant, name):
        run = next(r for r in doc[variant]["runs"] if r["name"] == name)
        return next(f["ratio"] for f in run["findings"] if f["id"] == "power:bleed")
    values = [power("original","标称阻值"), power("original","边界 3"), power("candidate","边界 3")]
    require(values == [0.9604, 1.0109, 0.5055] and doc["corner_summary"]["additional_violations"] == 1
            and corners["baseline"]["verdict"] == "pass" and corners["study"]["candidate"]["verdict"] == "pass",
            "corner gate or candidate result changed")
    evidence["corner"] = {"cases": doc["corner_summary"]["count"], "r1_ratios": values,
                          "additional_violations": 1, "exit": 1}
    print("4/6  R1   96.0% -> 101.1% at -5%   |   500 mW scenario 50.5%   |   gate exit 1")

    initial = cli("scan", "--netlist", case/"bus.enet", "--out", out, "--report-name", "review",
                  "--config", case/"missing.json", "--llm", "host", "--llm-responses", response, "--review")
    result = cli("recheck", "--report", initial["study"]["html"], "--inputs", ROOT/"demo/rails.json",
                 "--out", out, "--fail-on", "violation", expected=1)
    change = result["recheck"]
    require(change["resolved"] == 9 and result["summary"]["by_severity"] ==
            {"violation":2, "critical":1, "pass":6, "unknown":0}, "unexpected recheck result")
    evidence["recheck"] = {"before": initial["summary"]["by_severity"], "after": result["summary"]["by_severity"],
                           "source_hash": change["parent_sha256"], "exit": 1}
    print("5/6  9 unresolved -> 2 violations, 1 critical and 6 passing   |   gate exit 1")
    sheet = cli("triage", "--report", corners["study"]["html"], "--condition", "边界 3", "--out", out)
    group = next(g for g in sheet["top_pairs"] if g["nets"] == ["BUS", "GND"])
    check = group["first_violation"]
    require(sheet["review_sha256"] == corners["study"]["review_sha256"]
            and check["ref"] == "R1" and check["rule"] == "power" and check["severity"] == "violation"
            and check["resistance_ohm"] == 9500 and check["limit"] == .25
            and abs(group["violation_v"] - (9500*.25)**.5) < 1e-10,
            "inverse threshold disagrees with the forward power check")
    evidence["threshold"] = {"ref": check["ref"], "delta_v": group["delta_v"],
                             "violation_v": group["violation_v"], "inverted": sheet["coverage"]["inverted"]}
    require(read_review(Path(sheet["html"])) == read_review(Path(sheet["json"])), "threshold files differ")
    print("6/6  R1   49 V exceeds the calculated 48.734 V differential threshold")
    evidence["pins"] = check_pins(out)
    evidence["operating"] = check_window(out)
    evidence["bridge"] = check_bridge(out)
    evidence["paired"] = check_paired(out)
    evidence["codex"] = check_codex(out)
    evidence["agent"] = check_agent()
    require(evidence["agent"] == {"model_calls": 3, "tool_calls": 9, "extra_checks": 2,
                                  "chosen": "VLOGIC", "used": "BUS"}, "MCP review changed")
    print("+    Qwen replay   |   9 MCP calls and 2 single-net comparisons   |   BUS exposes 2 violations")
    matrix = evidence["matrix"] = check_matrix()
    first, second = matrix["baseline"], matrix["retry"]
    require((first["complete"], second["complete"], first["inferences"] + second["inferences"],
             first["mcp"] + second["mcp"], first["corrected"] + second["corrected"]) == (3, 4, 25, 67, 6)
            and matrix["excerpts"] == {"calls": 86, "retried": 10, "applied": 18,
                                       "wrong_applied": 0, "incomplete": 0}, "agent matrix changed")
    print("+    8 agent sessions   |   25 saved replies, 67 MCP calls   |   3/4 then 4/4 complete")
    print("+    Conditional retry   |   86 saved replies   |   18/24 supported ratings, 0 misapplied")
    evidence["dividers"] = check_dividers()
    print("+    Divider replay   |  ", evidence["dividers"])
    evidence["notes"] = check_notes()
    print("+    Capacitor groups and closed-loop replay   |  ", evidence["notes"])
    evidence["lab"] = check_page()
    require(evidence["lab"] == {"samples": 10, "models": 4, "calls": 304, "applied": 19, "positive_other": 36},
            "local model evidence changed")
    print("+    4 models, 304 recorded requests   |   19 applied, 36 distractors blocked after A/B swaps")
    (out/"evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("OK   All expectations verified. Open", out/"corners.study.html")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT/"demo/out/check")
    parser.add_argument("--live", action="store_true", help="probe EDA and regenerate the marginal schematic")
    parser.add_argument("--work-root", type=Path, help="existing EDA projects root for --live")
    options = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    check(options.out, live=options.live, work_root=options.work_root)
