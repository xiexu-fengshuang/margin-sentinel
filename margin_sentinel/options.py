"""Compare subsets of a frozen study's rating changes under identical conditions."""
from __future__ import annotations

from itertools import combinations
import json
from pathlib import Path

from .recheck import restore_components, verified_review
from .review import digest
from .study import run_study, validate_plan, validate_targets
from .ui import page_template

MAX_REFS = 8
MAX_EVALUATIONS = 125_000
FIELDS = ("id", "designator", "rule_label", "condition", "ratio_text", "severity",
          "unknown_in", "measured", "limit")


def subset(plan: dict, selected) -> dict:
    """Retain all conditions, changing every declared rating of each selected part together."""
    reduced = {k: v for k, v in plan.items() if k != "candidate"}
    if selected:
        reduced["candidate"] = {ref: plan["candidate"][ref] for ref in selected}
    return reduced


def _projection(variant, refs, ids):
    # An unknown in one condition may be hidden by a more severe envelope entry.
    unresolved = 0
    for run in variant["runs"]:
        rows = run["findings"]
        if not ids or len(rows) != len(ids) or {r["id"] for r in rows} != ids:
            raise ValueError("empty or incomparable check sets")
    summary = variant["summary"]
    result = []
    for row in variant["envelope"]:
        if row["unknown_in"]:
            unresolved += 1
        result.append({k: row[k] for k in FIELDS})
    if len(result) != len(ids) or summary["unresolved_checks"] != unresolved:
        raise ValueError("inconsistent check totals")
    return {"refs": list(refs), "counts": summary["by_severity"], "unresolved": unresolved, "rows": result}


class Experiment:
    """One immutable input. Trial outcomes come from the rule engine, never from a model."""

    def __init__(self, report: Path):
        data, self.sha = verified_review(report)
        self.plan = validate_plan(data["plan"])
        self.refs = sorted(self.plan.get("candidate", {}))
        if not 1 <= len(self.refs) <= MAX_REFS:
            raise ValueError("options needs a study with 1–8 candidate designators")
        snapshot = data["snapshot"]
        self.components = restore_components(snapshot)
        self.cfg = {**data["config"], "_review_defaults": snapshot["defaults"]}
        validate_targets(self.plan, self.components, self.cfg)
        check = run_study(self.plan, self.components, self.cfg)
        for role in ("original", "candidate"):
            if digest(check[role]) != digest(data.get(role)):
                raise ValueError(f"{role} could not be reproduced from the snapshot. Rescan first")
        self.conditions = [r["name"] for r in check["original"]["runs"]]
        self.ids = {r["id"] for r in check["original"]["envelope"]}
        self.project, self.warnings = data["project"], data["warnings"]
        self.baseline = _projection(check["original"], [], self.ids)

    def trial(self, refs):
        if (not isinstance(refs, list) or not all(isinstance(r, str) and r in self.refs for r in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError("expected distinct candidate designators from this study")
        if not refs:
            return self.baseline
        selected = sorted(refs)
        data = run_study(subset(self.plan, selected), self.components, self.cfg)
        return _projection(data["candidate"], selected, self.ids)

    def compare(self):
        n = len(self.refs)
        if (1 << n) * len(self.conditions) * max(len(self.ids), len(self.components)) > MAX_EVALUATIONS:
            raise ValueError("too many combinations for this report. Reduce the candidate list")
        choices = []
        winners = {"clear": [], "pass": []}
        for size in range(n+1):
            for selected in combinations(self.refs, size):
                item = self.trial(list(selected))
                index = len(choices)
                choices.append(item)
                if item["unresolved"] or item["counts"]["violation"]:
                    continue
                for goal, found in winners.items():
                    if goal == "pass" and item["counts"]["critical"]:
                        continue
                    if not found or len(choices[found[0]]["refs"]) == size:
                        found.append(index)
        return {"project": self.project, "review_sha256": self.sha, "plan": self.plan, "refs": self.refs,
                "conditions": self.conditions, "warnings": self.warnings, "choices": choices, "winners": winners}


def options(report: Path, out: Path) -> dict:
    """Write the interactive table, including all outcomes, and only proven minimum plans."""
    try:
        data = Experiment(report).compare()
    except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as exc:
        raise ValueError(f"invalid review snapshot: {exc}") from exc
    name = "options-" + data["review_sha256"][:16]
    out = out.resolve()
    summary = {}
    files = {}
    for goal, indices in data["winners"].items():
        winners = [data["choices"][i]["refs"] for i in indices]
        summary[goal] = {"minimum": len(winners[0]) if winners else None, "solutions": winners}
        if winners:
            path = out / f"{name}-{goal}.json"
            files[path] = json.dumps(subset(data["plan"], winners[0]), ensure_ascii=False, indent=2) + "\n"
            summary[goal]["study"] = str(path)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    page = out / f"{name}.html"
    template = page_template(Path(__file__).with_name("options.html"))
    files[page] = template.replace("/*OPTIONS_DATA*/", payload.replace("<", r"\u003c"))
    if any(path.is_symlink() or (path.exists() and path.samefile(report)) for path in files):
        raise ValueError("refusing to overwrite an input or linked file")
    out.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        path.write_text(text, encoding="utf-8", newline="\n")
    return {"ok": True, "review_sha256": data["review_sha256"], "html": str(page),
            "conditions": len(data["conditions"]), "combinations": len(data["choices"]),
            "original": data["choices"][0]["counts"], "warnings": data["warnings"], **summary}
