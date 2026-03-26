from __future__ import annotations

import re
from datetime import datetime

from rapidfuzz import fuzz

from models import ModelFieldResult, Vote, FieldResult


def _parse_number(v: object) -> float:
    """Parse a number value that may be int/float or a string like '50.000 Euro' or '50,5'."""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    # Remove currency symbols and words (€, $, Euro, USD, etc.)
    s = re.sub(r"[€$£¥]", "", s)
    s = re.sub(r"\b[A-Za-z]+\b", "", s).strip()
    # German format: dot as thousands separator, comma as decimal → normalize
    # If both dot and comma present: "1.234,56" → "1234.56"
    if "." in s and "," in s:
        s = s.replace(".", "").replace(",", ".")
    # Only comma as decimal: "50,5" → "50.5"
    elif "," in s and "." not in s:
        s = s.replace(",", ".")
    # Only dot: could be thousands separator "50.000" (no decimals) or real decimal "3.14"
    # Heuristic: if exactly 3 digits after the dot, it's a thousands separator
    elif "." in s:
        parts = s.split(".")
        if len(parts) == 2 and len(parts[1]) == 3 and parts[1].isdigit():
            s = s.replace(".", "")
    s = s.strip()
    return float(s)


def compare_values(a: object, b: object, field_type: str) -> bool:
    if field_type == "string":
        return _compare_strings(str(a), str(b))
    elif field_type == "number":
        try:
            return _compare_numbers(_parse_number(a), _parse_number(b))
        except (ValueError, TypeError):
            return str(a) == str(b)
    elif field_type == "date":
        return _compare_dates(str(a), str(b))
    elif field_type == "array":
        return _compare_arrays(list(a), list(b))
    return a == b


def _compare_strings(a: str, b: str) -> bool:
    return fuzz.ratio(a.lower(), b.lower()) >= 90


def _compare_numbers(a: float, b: float) -> bool:
    if a == 0 and b == 0:
        return True
    if a == 0 or b == 0:
        return False
    max_val = max(abs(a), abs(b))
    return abs(a - b) / max_val <= 0.02


_DE_MONTHS = {
    "januar": "01", "februar": "02", "märz": "03", "maerz": "03",
    "april": "04", "mai": "05", "juni": "06", "juli": "07",
    "august": "08", "september": "09", "oktober": "10",
    "november": "11", "dezember": "12",
}


def _normalize_date_string(s: str) -> str:
    """Convert German month names to numeric, e.g. '15. März 2025' → '15.03.2025'."""
    lower = s.lower()
    for name, num in _DE_MONTHS.items():
        if name in lower:
            lower = lower.replace(name, num)
            # Remove extra dots/spaces: "15.  03.  2025" or "15. 03 2025"
            lower = re.sub(r"\.\s*", ".", lower).strip(". ")
            # Ensure dd.mm.yyyy format
            parts = re.split(r"[\s.]+", lower)
            if len(parts) == 3:
                return f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{parts[2]}"
    return s


def _parse_date(s: str) -> datetime:
    s = _normalize_date_string(s)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    raise ValueError(f"Cannot parse date: {s}")


def _compare_dates(a: str, b: str) -> bool:
    return _parse_date(a).date() == _parse_date(b).date()


def _compare_arrays(a: list, b: list) -> bool:
    if len(a) == 0 and len(b) == 0:
        return True
    max_len = max(len(a), len(b))
    if max_len == 0:
        return True
    matched = 0
    b_remaining = list(b)
    for item_a in a:
        for i, item_b in enumerate(b_remaining):
            if _compare_strings(str(item_a), str(item_b)):
                matched += 1
                b_remaining.pop(i)
                break
    return matched / max_len >= 0.9


def majority_vote(
    votes: dict[str, ModelFieldResult], field_type: str
) -> FieldResult:
    """
    Determine the majority value from multiple model outputs using complete-linkage clustering.

    A value joins a group only if it matches ALL existing members in the group.
    The largest group determines the winning value and confidence level.

    Null values are filtered out as abstentions.

    Args:
        votes: Dict mapping model names to their ModelFieldResult values
        field_type: The type of field ("string", "number", "date", "array")

    Returns:
        FieldResult with the winning value, confidence, agreement ratio, and all votes
    """
    # Filter out null abstentions
    active_votes = {k: v for k, v in votes.items() if v.value is not None}
    total_active = len(active_votes)

    if total_active == 0:
        return FieldResult(
            value=None,
            confidence="low",
            agreement="0/0",
            votes={k: Vote(value=v.value, quote=v.quote) for k, v in votes.items()},
        )

    # Complete-linkage clustering: a value joins a group only if it matches ALL members
    groups: list[list[str]] = []
    for model_name, mfr in active_votes.items():
        placed = False
        for group in groups:
            fits_all = all(
                compare_values(mfr.value, active_votes[member].value, field_type)
                for member in group
            )
            if fits_all:
                group.append(model_name)
                placed = True
                break
        if not placed:
            groups.append([model_name])

    # Find largest group
    largest_group = max(groups, key=len)
    majority_count = len(largest_group)

    # Use value from first member of largest group
    winning_value = active_votes[largest_group[0]].value

    # Calculate confidence based on ratio of votes in majority to active votes
    ratio = majority_count / total_active
    if ratio >= 0.8:
        confidence = "high"
    elif ratio >= 0.6:
        confidence = "medium"
    else:
        confidence = "low"

    return FieldResult(
        value=winning_value,
        confidence=confidence,
        agreement=f"{majority_count}/{total_active}",
        votes={k: Vote(value=v.value, quote=v.quote) for k, v in votes.items()},
    )
