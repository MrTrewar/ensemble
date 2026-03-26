from __future__ import annotations

from datetime import datetime

from rapidfuzz import fuzz


def compare_values(a: object, b: object, field_type: str) -> bool:
    if field_type == "string":
        return _compare_strings(str(a), str(b))
    elif field_type == "number":
        return _compare_numbers(float(a), float(b))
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


def _parse_date(s: str) -> datetime:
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
