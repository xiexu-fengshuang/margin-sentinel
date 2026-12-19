"""A small forward sweep for the public series-capacitor example, independent of the inverse solver."""
from pathlib import Path

from margin_sentinel.recheck import restore_components, verified_review
from margin_sentinel.rules import evaluate
from margin_sentinel.study import BASE, scenario


CASES = [
    ("原方案 · 24 V", BASE, False), ("刚好 20 V", "边界重合", False),
    ("降到 18 V", "降压", False), ("换成两只 16 V · 仍供 24 V", BASE, True),
]


def sweep(source: Path, condition: str, candidate: bool):
    document, _ = verified_review(source)
    snapshot, plan = document["snapshot"], document["plan"]
    cfg = {**document["config"], "_review_defaults": snapshot["defaults"]}
    parts = restore_components(snapshot)
    bus = (cfg["rails"] if condition == BASE else plan["conditions"][condition])["BUS"]
    alternative = plan["candidate"] if candidate else {}
    rows = []
    for tick in range(int(bus * 2) + 1):
        mid = tick / 2
        local, settings = scenario(parts, cfg, {"BUS": bus, "MID": mid}, alternative, None)
        row = {"mid_v": mid}
        for f in evaluate(local, settings):
            if f["rule"] != "voltage":
                raise ValueError("unexpected non-voltage check in the bridge example")
            pins = f["inputs"]["pins"]
            row[f["designator"]] = [max(pins.values()) - min(pins.values()), f["ratio"], f["severity"]]
        rows.append(row)
    return {"bus_v": bus, "rating_v": local["upper"].voltage_limit_v, "points": rows}
