"""External ngspice operating-point cross-check of local, ideal resistor dividers.

Only numeric values enter the fixed deck. No net names, file paths, directives or
models from the original design are ever passed to the simulator.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

_INPUTS = {"high_v", "low_v", "upper_ohm", "lower_ohm", "load_ohm"}
ABS_TOL = {"mid_v": 1e-10, "upper_a": 1e-13, "lower_a": 1e-13, "upper_w": 1e-13, "lower_w": 1e-13}
REL_TOL = 1e-8
_BEGIN, _END = "MS_BEGIN", "MS_END"
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _number(value) -> float:
    if type(value) in (int, float):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError("expected a finite SPICE quantity")


def _vectors(index):
    # Orientation matters. The upper resistor points towards the midpoint;
    # the lower one points away from it, independent of the shunt load.
    return (f"v(mid{index})", f"@ru{index}[i]", f"@rd{index}[i]", f"@ru{index}[p]", f"@rd{index}[p]")


def deck(cases: list[dict]) -> str:
    """Return one LF-terminated ASCII deck containing isolated subcircuits."""
    if not isinstance(cases, list) or not 1 <= len(cases) <= 512:
        raise ValueError("expected 1-512 divider cases")
    lines = ["MarginSentinel ideal DC divider comparison"]
    for i, case in enumerate(cases):
        if not isinstance(case, dict) or case.keys() != _INPUTS:
            raise ValueError(f"invalid divider fields at index {i}")
        hi, lo = _number(case["high_v"]), _number(case["low_v"])
        upper, lower = _number(case["upper_ohm"]), _number(case["lower_ohm"])
        load = case["load_ohm"]
        if hi <= lo or upper <= 0 or lower <= 0 or (load is not None and _number(load) <= 0):
            raise ValueError(f"expected ordered rails and positive resistances at index {i}")
        lines.extend([
            f"Vh{i} hi{i} 0 DC {hi:.17e}",
            f"Vl{i} lo{i} 0 DC {lo:.17e}",
            f"Ru{i} hi{i} mid{i} {upper:.17e}",
            f"Rd{i} mid{i} lo{i} {lower:.17e}",
        ])
        if load is not None:
            lines.append(f"Rload{i} mid{i} lo{i} {float(load):.17e}")
    lines.extend([".op", ".control", "set noaskquit", "set numdgt=17", "op", f"echo {_BEGIN}"])
    lines.extend("print " + " ".join(_vectors(i)) for i in range(len(cases)))
    lines.extend([f"echo {_END}", "quit", ".endc", ".end"])
    return "\n".join(lines) + "\n"


def _parse(output: str, count: int) -> list[dict]:
    # Do not accept a successful exit alone: some ngspice batch errors still
    # return zero, e.g. when a requested device quantity is unavailable.
    lines = [s.strip() for s in output.splitlines() if s.strip()]
    if lines.count(_BEGIN) != 1 or lines.count(_END) != 1:
        raise ValueError("missing or repeated ngspice result block")
    rows = lines[lines.index(_BEGIN) + 1:lines.index(_END)]
    if len(rows) != count * len(ABS_TOL):
        raise ValueError("incomplete or unexpected ngspice result count")
    readings = iter(rows)
    results = []
    for i in range(count):
        result = {}
        for key, vector in zip(ABS_TOL, _vectors(i)):
            label, _, raw = next(readings).partition("=")
            if label.strip().lower() != vector or not _NUMBER.fullmatch(raw.strip()):
                raise ValueError(f"invalid ngspice reading for {vector}")
            result[key] = _number(float(raw))
        results.append(result)
    return results


def simulate(cases: list[dict], binary: Path) -> dict:
    """Run an explicitly selected console executable in an empty directory."""
    source = deck(cases).encode("ascii")
    exe = binary.resolve()
    if not exe.is_file():
        raise ValueError("provide a path to the ngspice console executable")
    with TemporaryDirectory(prefix="margin-op-") as tmp:
        (Path(tmp) / "divider.cir").write_bytes(source)
        try:
            proc = subprocess.run([str(exe), "-n", "-b", "divider.cir"], cwd=tmp, timeout=60,
                                  stdin=subprocess.DEVNULL, capture_output=True)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("could not run ngspice batch analysis") from exc
    output = proc.stdout.decode("ascii", errors="replace")
    version = re.search(r"(?im)^(ngspice-\d+(?:\.\d+)*\+?)\s+done\s*$", output)
    if proc.returncode or not version or proc.stderr.strip() or re.search(r"(?im)^\s*(?:error|warning|fatal)\b", output):
        raise ValueError("ngspice batch run failed or produced diagnostics")
    return {"version": version[1], "deck_sha256": hashlib.sha256(source).hexdigest(),
            "results": _parse(output, len(cases))}


def compare(cases: list[dict], expected: list[dict], measured: list[dict]) -> dict:
    """Verify each independently measured quantity, returning max absolute errors in SI."""
    deck(cases)  # Apply the same input validation during offline replay.
    if not all(isinstance(rows, list) and len(rows) == len(cases) for rows in (expected, measured)):
        raise ValueError("expected exactly one reference and one ngspice result per case")
    worst = dict.fromkeys(ABS_TOL, 0.0)
    for i, (reference, result) in enumerate(zip(expected, measured)):
        if (not isinstance(reference, dict) or not isinstance(result, dict)
                or not ABS_TOL.keys() <= reference.keys() or result.keys() != ABS_TOL.keys()):
            raise ValueError(f"incomplete or invalid comparison at index {i}")
        for field, tol in ABS_TOL.items():
            a, b = _number(reference[field]), _number(result[field])
            if not math.isclose(a, b, abs_tol=tol, rel_tol=REL_TOL):
                raise ValueError(f"ngspice mismatch at index {i}, field {field}: {a} vs {b}")
            worst[field] = max(worst[field], abs(a - b))
    return worst
