"""Corroborate ambiguous supply names with explicit terminal labels, never apply them."""
from __future__ import annotations

from collections import defaultdict
import re

from .normalize import Component


# Neither grammar alone authorizes a rail. In particular, the final digit in
# VDD2 or VDD10_1 may identify a pin group, not a voltage.
_VCC = re.compile(r"\+?VCC([1-9][0-9]?)(?:_([0-9]{1,3}))?")
_SUBVOLT = re.compile(r"\+?VCCPRIM_P([0-9]{1,3})V")
_PREFIX = r"(?:VCC(?:HSIO|DUSB|PRIM(?:_CORE)?|IO|A)?|VDD(?:IO)?|AVDD|DVDD|VIN|VBUS)"
_VOLTS = re.compile(rf"([+-]?) *(?:{_PREFIX}_?)?([0-9]{{1,3}}(?:\.[0-9]{{1,4}})?) *V(?:_[0-9]+)?")
_DECIMAL = re.compile(rf"([+-]?){_PREFIX}_?([0-9]{{1,3}})P([0-9]{{1,4}})(?:_[0-9]+)?")
_GROUND = re.compile(r"(?:[ADP]?GND|VSS)(?:_?[0-9]+)?")
# +12V1 may be pin one on a 12 V connector. Never count it as a vote
# for 12.1 V. Only use ambiguous forms as possible counterevidence.
_INDEXED = re.compile(rf"([+-]?)(?:{_PREFIX}_?)?([0-9]{{1,3}}(?:\.[0-9]{{1,4}})?)V([0-9]+)")


def _rail(name: str) -> float | None:
    if not name.isascii() or len(name) > 64:
        return None
    name = name.upper()
    if match := _VCC.fullmatch(name):
        return float(match[1] + "." + (match[2] or "0"))
    if match := _SUBVOLT.fullmatch(name):
        return float("0." + match[1]) or None
    return None


def _pin_vote(label: str, expected: float) -> bool | None:
    """True supports, False contradicts, None provides no reliable evidence."""
    text = label.strip().upper().replace("−", "-")
    if _GROUND.fullmatch(text):
        return False
    if match := _VOLTS.fullmatch(text):
        return float(match[1] + match[2]) == expected
    if match := _DECIMAL.fullmatch(text):
        return float(match[1] + match[2] + "." + match[3]) == expected
    if match := _INDEXED.fullmatch(text):
        # An isolated 3V3 can also mean 3.3 V. It is not a second vote.
        if float(match[1] + match[2]) != expected:
            if "." in match[2] or float(match[1] + match[2] + "." + match[3]) != expected:
                return False
    return None


def pin_review(components: dict[str, Component], drafts=None) -> tuple[dict, dict]:
    """Keep rejected evidence separate from absent evidence, even for a fallback draft."""
    votes = defaultdict(dict)
    blocked = {}
    for comp in components.values():
        if comp.kind not in {"ic", "connector", "module"}:
            continue
        ref = comp.designator.strip()
        for number, net in comp.pins.items():
            if not net or (volts := _rail(net)) is None:
                continue
            label = comp.pin_names.get(number) or ""
            vote = _pin_vote(label, volts)
            if vote is False:
                blocked.setdefault(net, f"供电引脚冲突，核对 {ref}.{number} 的标注 {label}")
            elif vote and ref and number.strip():
                key = (ref.upper(), number.strip().upper())
                votes[net][key] = {"ref": ref, "number": number, "pin": label}
    proofs = {
        net: {"voltage_v": _rail(net), "pins": [pins[k] for k in sorted(pins)]}
        for net, pins in sorted(votes.items())
        if net not in blocked and len({number for _, number in pins}) >= 2
    }
    for net, proof in proofs.items():
        if drafts and net in drafts and drafts[net]["voltage_v"] != proof["voltage_v"]:
            blocked[net] = f"供电引脚支持 {proof['voltage_v']:g} V，与建议冲突"
    return proofs, blocked


def corroborate(components: dict[str, Component]) -> dict[str, dict]:
    """Return only supported suggestions to callers without alternative voltage sources."""
    return pin_review(components)[0]
