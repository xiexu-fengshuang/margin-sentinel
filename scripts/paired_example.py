"""Reference the same seven-capacitor snapshot for every two-input experiment."""
from itertools import combinations
from pathlib import Path

from margin_sentinel.recheck import recheck, verified_review


def paired_runs(source: Path, out: Path) -> list[dict]:
    """Six distinct pairs plus a critical and equal-potential control for HI/LO."""
    initial, parent = verified_review(source)
    if initial["original"]["summary"]["unresolved_checks"] != 7:
        raise ValueError("paired source should start with all seven checks open")
    assumptions = {"A": 5.0, "B": 3.3, "HI": 12.0, "LO": 1.0}
    cases = [{n: assumptions[n] for n in pair} for pair in combinations(assumptions, 2)]
    cases.extend([{"HI": 9.0, "LO": 1.0}, {"HI": 3.3, "LO": 3.3}])
    results = []
    for rails in cases:
        r = recheck(source, out, rails=rails)
        snapshot, key = verified_review(Path(r["study"]["json"]))
        if (snapshot["recheck"]["parent_sha256"] != parent or snapshot["recheck"]["rails"] != rails
                or snapshot["config"]["rails"] != {**initial["config"]["rails"], **rails}):
            raise ValueError("expected exactly two additions to the original snapshot")
        findings = snapshot["original"]["runs"][0]["findings"]
        cells = [{"ref": f["designator"], "severity": f["severity"],
                  "reason": f["unknown_reason"], "ratio": f["ratio"]} for f in sorted(findings, key=lambda x: x["designator"])]
        counts = r["summary"]["by_severity"]
        if len(cells) != 7 or r["recheck"]["resolved"] != 7 - counts["unknown"]:
            raise ValueError("check inventory changed")
        results.append({"rails": rails, "checks": cells, "counts": counts, "review_sha256": key})
    return results
