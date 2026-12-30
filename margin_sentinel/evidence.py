"""Ground extracted ratings in the same text that was visible to the model."""
from __future__ import annotations

import math
from pathlib import Path
import re

from .normalize import Component, RatingInputError, parse_positive_rating

_TRANSIENT = re.compile(
    r"overload|short[- ]?time|puls(?:e|ed)|withstand|surge|transient|\bESD\b|过载|过负荷|脉冲|浪涌|瞬态|静电", re.I)
_TIME_LIMIT = re.compile(
    r"\b(?:duration|peak|spike|impulse|non[- ]?repetitive|duty\s+cycle|rms|ac)\b|"
    r"\d(?:\.\d+)?\s*(?:[pnµμum]?s(?:ec(?:onds?)?)?|minutes?|hours?)\b|"
    r"\d\s*(?:纳秒|微秒|毫秒|秒|分钟|小时)|峰值|峰峰|尖峰|占空比|交流|短时", re.I)
_NOTE = re.compile(r"(?:[(（\[]\s*(?:(?:note|注)\s*)?(\d{1,3})\s*[)）\]]|(?:\bnote|注)\s*(\d{1,3})(?!\d))", re.I)
_CONTINUATION = re.compile(r"^(?:[(（\[]|for\b|t\s*[<≤=]|[<≤]|最长|持续时间|限时)", re.I)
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


def _time_annotations(rows: list[str]) -> set[int]:
    """Link explicit time restrictions to the cited row, preserving source line numbers."""
    limited, notes = set(), set()
    for n, raw in enumerate(rows, 1):
        line = raw.strip()
        if not (_TRANSIENT.search(line) or _TIME_LIMIT.search(line)):
            continue
        if _UNIT.search(line) or _RATINGS.search(line):
            limited.add(n)
        note = _NOTE.match(line)
        if note:
            notes.add(note[1] or note[2])
        elif n > 1 and _CONTINUATION.match(line) and not _UNIT.search(line):
            # A wrapped "(max. 10 ms)" can qualify the preceding rating.
            # A new voltage row or an unrelated numbered note cannot.
            limited.add(n - 1)
    if notes:
        for n, raw in enumerate(rows, 1):
            if any((m[1] or m[2]) in notes for m in _NOTE.finditer(raw)):
                limited.add(n)
    return limited


def _section(line: str, previous: tuple[int, str] | None, n: int) -> tuple[int, str] | None:
    # Restrict context to short heading-like lines. A whole row of min/typ/max
    # column labels is not a new section.
    if len(line) > 100 or _UNIT.search(line) or not line:
        return previous
    if _RATINGS.search(line):
        return n, _reason(line)
    if re.fullmatch(r"(?i)(?:[\d .#()\-]+)?(?:typ(?:ical)?\.?|典型值)", line):
        return previous
    if re.search(r"(?:最小值?|min\.?).*(?:典型|typ).*(?:最大值?|max\.?)", line, re.I):
        return previous
    if reason := _reason(line):
        return n, reason
    return previous


def _row_issue(line: str, match: re.Match, heading: tuple[int, str] | None,
               n: int, timed: set[int]) -> str:
    if n in timed or (heading and heading[0] in timed):
        return "transient_not_continuous"
    return _reason(line) or (heading[1] if heading else "") or _token_issue(line, match)


def match_rating(text: str, value: float, field: str, stated_section: str) -> dict:
    """Return the most specific line and a reason for refusing the value, if any.

    A recognised heading is corroboration, never a proof of part/pin fit.
    Legacy excerpts without a heading can still produce a quantity-only match.
    """
    heading = None
    fallback = None
    rows = text.splitlines()
    timed = _time_annotations(rows)
    for n, row in enumerate(rows, 1):
        line = row.strip()
        heading = _section(line, heading, n)
        for match in _QUANTITY[field].finditer(line):
            try:
                parsed = parse_positive_rating(match.group(), field)
            except RatingInputError:
                continue
            if parsed is None or not math.isclose(parsed, value, rel_tol=1e-12):
                continue
            reason = _reason(stated_section) or _row_issue(line, match, heading, n, timed)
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
