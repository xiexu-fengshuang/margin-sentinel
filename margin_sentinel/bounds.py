"""Necessary DC bounds for unresolved nets. No rail values are imputed.

An edge u -> v means V(v) - V(u) <= b (or < b for a strict edge).
Eliminate fixed potentials into a local zero node. Split at fixed nodes so
one impossible chain cannot contaminate every network attached to ground.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext
import math

from .rules import rail_voltage

ZERO = Decimal(0)
MAX_RELAXATIONS = 4_000_000


def _decimal(value):
    d = Decimal(str(value))
    if not d.is_finite():
        raise ValueError("non-finite DC constraint")
    return d


def _value(key, number):
    """Retain decimal evidence when binary64 would hide a difference."""
    rounded = float(number)
    if not math.isfinite(rounded):
        raise ValueError("DC bound outside the supported numeric range")
    result = {key: rounded}
    if _decimal(rounded) != number:
        result[key + "_decimal"] = str(number.normalize())
    return result


def _limit(check):
    result = _decimal(check["limit"]) * _decimal(check["violation_at"])
    if check["rule"] == "voltage":
        return result
    result *= _decimal(check["resistance_ohm"])
    if check["rule"] == "current":
        return result
    # Round a non-square outwards. Shrinking a bound could invent a conflict.
    with localcontext() as ctx:
        ctx.prec = 42
        root = result.sqrt()
        higher = root.next_plus()
    return higher if root * root < result else root


def _constraints(components, cfg, findings, pairs):
    for pair in pairs:
        if None not in pair["voltages_v"]:
            continue
        a, b = pair["nets"]
        for check in pair["constraints"]:
            limit = _limit(check)
            strict = check["violation_operator"] == ">="
            yield a, b, limit, strict, check
            yield b, a, limit, strict, check
    for f in findings:
        if f["rule"] != "pin_voltage" or f["unknown_reason"] != "rail_unmapped":
            continue
        part = components[f["id"].partition(":")[2]]
        spec = f["inputs"]
        pos, neg = (part.pins[k] for k in spec["pin_pair"])
        if not pos or not neg or "<unconnected>" in (pos, neg):
            continue
        mode = spec["stress_mode"]
        limit = _decimal(spec["max_v"])
        check = dict(f, ref=part.designator, formula=f["parameter"] + " · " + mode)
        if mode == "operating":
            yield neg, pos, limit, False, check
            yield pos, neg, -_decimal(spec["min_v"]), False, check
        else:
            limit *= _decimal(cfg["severity"]["violation_at"])
            yield neg, pos, limit, True, check
            if mode == "magnitude":
                yield pos, neg, limit, True, check
            # forward and upper supply no limit in the opposite direction.


@dataclass(frozen=True)
class _Edge:
    start: str | None
    end: str | None
    weight: Decimal
    strict: bool
    limit: Decimal
    info: dict

    def key(self):
        return self.weight, not self.strict, self.info["id"], self.info["start"], self.info["end"]


def _graph(components, cfg, findings, pairs):
    fixed = {}
    checks = set()
    best = {}
    for a, b, limit, strict, check in _constraints(components, cfg, findings, pairs):
        for net in (a, b):
            if net not in fixed:
                fixed[net] = rail_voltage(net, cfg)
        va, sa = fixed[a]
        vb, sb = fixed[b]
        if va is not None and vb is not None:
            continue
        checks.add(check["id"])
        info = {k: check[k] for k in ("id", "ref", "rule", "rule_label", "limit_source", "formula")}
        info.update(start=a, end=b, start_v=va, end_v=vb, start_source=sa, end_source=sb,
                    strict=strict, **_value("limit_v", limit))
        edge = _Edge(a if va is None else None, b if vb is None else None,
                     limit + _decimal(va or 0) - _decimal(vb or 0), strict, limit, info)
        key = edge.start, edge.end
        if key not in best or edge.key() < best[key].key():
            best[key] = edge
    # Stable indices keep the paths compact, including for long daisy chains.
    edges = sorted(best.values(), key=lambda e: (e.start or "", e.end or "", e.key()))
    return edges, len(checks)


def _groups(edges):
    incident = defaultdict(list)
    for i, e in enumerate(edges):
        for node in (e.start, e.end):
            if node is not None:
                incident[node].append(i)
    seen = set()
    for seed in sorted(incident):
        if seed in seen:
            continue
        pending, indices, nets = [seed], set(), []
        while pending:
            node = pending.pop()
            if node in seen:
                continue
            seen.add(node)
            nets.append(node)
            for i in incident[node]:
                indices.add(i)
                e = edges[i]
                other = e.start if node == e.end else e.end
                if other is not None and other not in seen:
                    pending.append(other)
        yield sorted(nets), sorted(indices)


class _BudgetExceeded(Exception):
    pass


def _paths(edges, indices, count, budget, *, detect=False, reverse=False):
    """Bellman-Ford with lexicographic weights (volts, -strict edge count).

    A zero-sum cycle containing even one '<' is impossible. A boolean flag
    would saturate after one trip around that cycle and miss the conflict.
    """
    dist, pred = {None: (ZERO, 0)}, {}
    if detect:
        for i in indices:
            dist[edges[i].start] = dist[edges[i].end] = (ZERO, 0)
    for _ in range(count):
        budget[0] -= len(indices)
        if budget[0] < 0:
            raise _BudgetExceeded
        changed = False
        for i in indices:
            edge = edges[i]
            u, v = (edge.end, edge.start) if reverse else (edge.start, edge.end)
            if u not in dist:
                continue
            value, tie = dist[u]
            candidate = value + edge.weight, tie - int(edge.strict)
            if v not in dist or candidate < dist[v]:
                dist[v], pred[v], last = candidate, i, v
                changed = True
        if not changed:
            return dist, pred, []
    # The last relaxation can be downstream of a cycle. Walk into it first.
    if not detect:
        raise ValueError("inconsistent DC path reconstruction")
    for _ in range(count):
        last = edges[pred[last]].start
    cycle, node = [], last
    while True:
        i = pred[node]
        cycle.append(i)
        node = edges[i].start
        if node == last:
            break
    cycle.reverse()
    pivot = next((k for k, i in enumerate(cycle) if edges[i].start is None), 0)
    return dist, pred, cycle[pivot:] + cycle[:pivot]


def _proof(edges, path, nets):
    start, end = edges[path[0]].info, edges[path[-1]].info
    required = _decimal(end["end_v"] or 0) - _decimal(start["start_v"] or 0)
    allowed = sum((edges[i].limit for i in path), ZERO)
    strict = any(edges[i].strict for i in path)
    if required < allowed or (required == allowed and not strict):
        raise ValueError("invalid DC conflict witness")
    # Split an anchored contradiction at its first unknown, exposing two
    # mutually exclusive bounds even when more unknowns follow it.
    split = {}
    if len(path) > 1 and start["start_v"] is not None:
        first = edges[path[0]]
        high = _decimal(start["start_v"]) + first.limit
        low = _decimal(end["end_v"]) - (allowed - first.limit)
        split = {"midpoint": {"net": first.end,
                 "lower": {**_value("v", low), "strict": any(edges[i].strict for i in path[1:])},
                 "upper": {**_value("v", high), "strict": first.strict}}}
    return {"nets": nets, "path": path, "start": start["start"], "end": end["end"], **split,
            "strict": strict, **_value("required_v", required), **_value("allowed_v", allowed),
            **_value("excess_v", required - allowed)}


def _endpoint(net, paths, sign):
    dist, pred, _ = paths
    if net not in dist:
        return None
    value, tie = dist[net]
    return {**_value("v", sign * value), "strict": tie < 0, "edge": pred[net]}


def network_bounds(components, cfg, findings, pairs):
    """Find one checkable witness per inconsistent group and necessary bounds elsewhere."""
    with localcontext() as ctx:
        ctx.prec = 2048  # exact sums/products of finite binary64 inputs rendered as decimals
        edges, checks = _graph(components, cfg, findings, pairs)
        intervals, conflicts, skipped = [], [], []
        budget = [MAX_RELAXATIONS]
        groups = 0
        for nets, indices in _groups(edges):
            groups += 1
            anchored = any(None in (edges[i].start, edges[i].end) for i in indices)
            count = len(nets) + int(anchored)
            try:
                _, _, cycle = _paths(edges, indices, count, budget, detect=True)
                if cycle:
                    conflicts.append(_proof(edges, cycle, nets))
                    continue
                upper = _paths(edges, indices, count, budget) if anchored else ({}, {}, [])
                lower = _paths(edges, indices, count, budget, reverse=True) if anchored else ({}, {}, [])
            except _BudgetExceeded:
                skipped.append({"nets": nets, "reason": "relaxation_budget"})
                continue
            for net in nets:
                intervals.append({"net": net, "lower": _endpoint(net, lower, -1),
                                  "upper": _endpoint(net, upper, 1)})
    bounded = sum(r["lower"] is not None and r["upper"] is not None for r in intervals)
    single = sum((r["lower"] is None) != (r["upper"] is None) for r in intervals)
    intervals.sort(key=lambda r: (int(r["lower"] is None) + int(r["upper"] is None), r["net"]))
    affected = sum(len(c["nets"]) for c in conflicts)
    omitted = sum(len(c["nets"]) for c in skipped)
    summary = {"status": "conflict" if conflicts else "incomplete" if skipped else
               "no_conflict_found" if checks else "no_constraints",
               "checks": checks, "groups": groups, "nets": len(intervals) + affected + omitted,
               "bounded": bounded, "one_sided": single, "unbounded": len(intervals) - bounded - single,
               "conflicts": len(conflicts), "conflicted_nets": affected, "skipped_nets": omitted}
    return {"summary": summary, "conflicts": conflicts, "intervals": intervals,
            "skipped": skipped, "edges": [e.info for e in edges]}
