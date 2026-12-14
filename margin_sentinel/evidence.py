"""Ground extracted ratings in the same text that was visible to the model."""
from __future__ import annotations

import math
from pathlib import Path
import re

from .normalize import Component, RatingInputError, parse_positive_rating

_TRANSIENT = re.compile(
    r"overload|short[- ]?time|puls(?:e|ed)|withstand|surge|transient|\bESD\b|过载|过负荷|脉冲|浪涌|瞬态|静电", re.I)
_OPERATING = re.compile(
    r"\b(?:recommended\s+)?operating\s+(?:conditions?|range|parameters?|voltage)\b|"
    r"\b(?:typical|electrical)\s+characteristics\b|\btyp(?:ical)?\b|"
    r"\b(?:recommended|nominal|test)\s+(?:input|supply|conditions?|voltage|power|circuit|parameters?)\b|"
    r"推荐工作|建议工作|工作条件|电气特性|电学特性|典型值|(?:gate[- ](?:to[- ])?source|gate)\s+threshold|VGS\s*\(\s*th\s*\)|栅(?:极|源)?阈值|"
    r"(?:推荐|建议|测试|试验|标称)(?:输入|供电|电源|电压|功率|条件|电路)", re.I)
_RATINGS = re.compile(
    r"absolute\s+max|maximum\s+ratings?|rated\s+(?:values?|voltage|power)|极限参数|绝对最大|额定(?:值|电压|功率)", re.I)
_QUANTITY = {
    field: re.compile(r"(?<![.a-zA-Z0-9_+\-−])([0-9]+(?:\.[0-9]+)?)\s*([uµmkM]?" + unit + r")(?![a-zA-Z])")
    for field, unit in (("voltage_max_v", "V"), ("power_w", "W"))
}
_UNIT = re.compile(r"\d\s*[uµmkM]?[VWA](?![a-zA-Z])")
_DERIVED_UNIT = re.compile(
    r"^\s*(?:[/／⁄∕·⋅×*^²³⁻√]|(?:per\b|每)|"
    r"(?:[mµμkunp]?(?:s|sec|Hz|V|A|K|Ω|m)|°C|℃)\s*(?:\^?\s*[-−]?\s*[12]\b|[⁻¹²]))",
    re.I,
)
_RANGE_FOLLOWS = re.compile(r"^\s*(?:~|～|至|到|[-–—]|\bto\b)\s*[+]?\s*\d", re.I)


def _token_issue(line: str, match: re.Match) -> str:
    """A substring such as '4 W' in '1/4 W' is not evidence of a 4 W rating."""
    before, after = line[:match.start()], line[match.end():]
    if _DERIVED_UNIT.match(after):
        return "derived_unit"
    if _RANGE_FOLLOWS.match(after):
        return "range_lower_bound"
    if re.search(r"\d\s*[,，/／⁄∕]\s*$|[+＋±∓]\s*$|[\d][  ]\s*$", before):
        return "ambiguous_number"
    if re.search(r"[-−]\s*$", before) and not re.search(
            r"\d\s*(?:[uµmkM]?[VW])?\s*-\s*$", before):
        return "ambiguous_number"
    return ""


def find_datasheet(directory: Path, comp: Component) -> Path | None:
    """Use a flat, explicitly selected directory. Never follow a file out of it."""
    for name in (comp.supplier_part, comp.part):
        if (not name or name in {".", ".."} or re.search(r'[\\/:*?"<>|\x00-\x1f]', name)
                or len(name) > 240):
            continue
        for suffix in (".txt", ".md", ".pdf"):
            path = directory / (name + suffix)
            if path.is_file() and not path.is_symlink() and path.resolve().parent == directory:
                return path
    return None


def _reason(text: str) -> str:
    if _TRANSIENT.search(text):
        return "transient_not_continuous"
    if _OPERATING.search(text):
        return "not_absolute_or_rated"
    return ""


def _section(line: str, previous: tuple[int, str] | None, n: int) -> tuple[int, str] | None:
    # Restrict context to short heading-like lines. A whole row of min/typ/max
    # column labels is not a new section.
    if len(line) > 100 or _UNIT.search(line) or not line:
        return previous
    if _RATINGS.search(line):
        return n, ""
    if re.fullmatch(r"(?i)(?:[\d .#()\-]+)?(?:typ(?:ical)?\.?|典型值)", line):
        return previous
    if re.search(r"(?:最小值?|min\.?).*(?:典型|typ).*(?:最大值?|max\.?)", line, re.I):
        return previous
    if reason := _reason(line):
        return n, reason
    return previous


def match_rating(text: str, value: float, field: str, stated_section: str) -> dict:
    """Return the most specific line and a reason for refusing the value, if any.

    A recognised heading is corroboration, never a proof of part/pin fit.
    Legacy excerpts without a heading can still produce a quantity-only match.
    """
    heading = None
    fallback = None
    for n, row in enumerate(text.splitlines(), 1):
        line = row.strip()
        heading = _section(line, heading, n)
        for match in _QUANTITY[field].finditer(line):
            try:
                parsed = parse_positive_rating(match.group(), field)
            except RatingInputError:
                continue
            if parsed is None or not math.isclose(parsed, value, rel_tol=1e-12):
                continue
            reason = (_reason(stated_section) or _reason(line)
                      or (heading[1] if heading else "") or _token_issue(line, match))
            entry = {"line": n, "section_line": heading[0] if heading else None, "reason": reason,
                     "match": "rating_context" if heading or _RATINGS.search(line) else "quantity_only"}
            if reason:
                entry["match"] = "rejected"
            elif entry["match"] == "rating_context":
                return entry
            if fallback is None or (fallback["reason"] and not reason):
                fallback = entry
    return fallback or {"line": None, "section_line": None, "match": "no_match",
                        "reason": "quantity_not_in_datasheet"}
