"""Generate the browser's differential test cases from Python forward checks."""
from __future__ import annotations

import json
import math
from pathlib import Path
from random import Random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from margin_sentinel import __version__
from margin_sentinel.config import load_config
from margin_sentinel.normalize import Component
from margin_sentinel.recheck import read_review, restore_components, verified_review
from margin_sentinel.rules import evaluate
from margin_sentinel.triage import analyze, render_sheet, triage


def references():
    """One network pair per design. Use the full component rules for the oracle."""
    pins = {"1": "HI", "2": "LO"}
    resistor = Component("r", "R1", pins=pins, kind="resistor", resistance_ohm=9500,
                         voltage_limit_v=100, power_limit_w=.25, current_limit_a=.008)
    ceramic = Component("c", "C1", pins=pins, kind="capacitor", voltage_limit_v=50,
                        capacitor_profile="ceramic_class2")
    operating = Component("o", "C2", pins=pins, kind="capacitor", voltage_limit_v=20,
                          voltage_limit_class="operating")
    devices = [resistor, ceramic, operating]
    rng = Random(5140)
    for label, parts, custom in [
        ("default", devices[:2], False), ("derated", devices, True),
        ("operating", [operating], False),
    ]:
        components = {c.component_id: c for c in parts}
        config = load_config(None)
        config["rails"] = {"HI": 49, "LO": 0}
        if custom:
            config["severity"] = {"critical_at": .72, "violation_at": .95}
            config["capacitor_derating"] = {"ceramic_class2": {"critical_at": .55}}
        body = analyze(components, config)
        body.update(version=__version__, review_sha256="test", project=label,
                    candidate=False, condition="base", scope="test", warnings=[])
        pair, = body["pairs"]
        assert pair["nets"] == ["HI", "LO"]
        values = [(0, 0), (3.3, 3.3), (-5, -5), (0, -5), (-49, 0), (1.8, -3.3)]
        for row in pair["constraints"]:
            for x in [row["critical_v"], row["violation_v"]]:
                if x is not None:
                    for value in [x*.99999, math.nextafter(x, 0), x, math.nextafter(x, math.inf), x*1.00001]:
                        values.extend([(value, 0), (0, value), (-2, value-2)])
        values.extend((rng.uniform(-80, 80), rng.uniform(-80, 80)) for _ in range(64))
        cases = []
        for hi, lo in values:
            config["rails"] = {"HI": hi, "LO": lo}
            expected = {f["id"]: [f["severity"], f["ratio"]] for f in evaluate(components, config)}
            assert set(expected) == {r["id"] for r in pair["constraints"]}
            cases.append([hi, lo, expected])
        yield {"label": label, "html": render_sheet(body), "cases": cases}


def board_vectors(report: Path, work: Path):
    """Probe each real component group separately. Fixtures are not board operating points."""
    saved, checksum = verified_review(report)
    data = read_review(Path(triage(report, work)["json"]))
    if data["review_sha256"] != checksum:
        raise ValueError("trial references do not belong to this review")
    components = restore_components(saved["snapshot"])
    cfg = {**saved["config"], "_review_defaults": saved["snapshot"]["defaults"]}
    # Test just the independent two-terminal rules. Remove unrelated pin-pair
    # overrides when reducing to a subset of components.
    cfg.pop("pin_limits", None)
    vectors = []
    seen = set()
    for pair in data["pairs"]:
        a, b = pair["nets"]
        ids = [r["id"] for r in pair["constraints"]]
        if len(ids) != len(set(ids)) or seen.intersection(ids):
            raise ValueError("duplicate differential check")
        seen.update(ids)
        part_ids = {k.split(":", 1)[1] for k in ids}
        parts = {k: components[k] for k in part_ids}
        limit = pair["violation_v"]
        checks = []
        for hi, lo in [(0, 0), (.99999*limit, 0), (limit, 0), (1.00001*limit, 0), (0, limit)]:
            local = {**cfg, "rails": {**cfg["rails"], a: hi, b: lo}}
            result = {f["id"]: f["severity"] for f in evaluate(parts, local)}
            checks.append([hi, lo, [result[k] for k in ids]])
        vectors.append(checks)
    if not vectors or len(seen) != data["coverage"]["inverted"]:
        raise ValueError("empty or incomplete differential coverage")
    # Always take the JavaScript from the trusted repository template.
    return {"html": render_sheet(data), "vectors": vectors}, {
        "pairs": len(vectors), "checks": len(seen), "inputs": 5*len(vectors),
        "comparisons": 10*len(seen),
    }


def verify_board(report: Path, work: Path):
    payload, counts = board_vectors(report, work)
    result = subprocess.run(
        ["node", str(ROOT / "scripts/test_board_trials.cjs")],
        input=json.dumps(payload, allow_nan=False).encode("utf-8"),
        stdout=subprocess.PIPE, check=True, timeout=300, cwd=ROOT,
    )
    actual = json.loads(result.stdout)
    if actual != counts:
        raise ValueError("incomplete DOM trial run")
    return counts


if __name__ == "__main__":
    print(json.dumps(list(references()), allow_nan=False))
