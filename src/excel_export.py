from __future__ import annotations

import io
from typing import Literal

from openpyxl import Workbook

from review_models import DocumentReview

Orientation = Literal["rows", "columns"]


def _cell(value: object) -> object:
    """Convert value to an Excel-compatible type."""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return value


def export_to_bytes(reviews: list[DocumentReview], orientation: Orientation = "rows") -> bytes:
    """Generate xlsx and return as bytes."""
    wb = Workbook()
    ws = wb.active
    if orientation == "rows":
        _write_rows(ws, reviews)
    else:
        _write_columns(ws, reviews)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_to_file(
    reviews: list[DocumentReview],
    output_path: str,
    orientation: Orientation = "rows",
) -> None:
    data = export_to_bytes(reviews, orientation)
    with open(output_path, "wb") as f:
        f.write(data)


def _write_rows(ws, reviews: list[DocumentReview]) -> None:
    if not reviews:
        return
    field_names = reviews[0].field_names()
    header = ["label"]
    for name in field_names:
        header += [f"{name}_value", f"{name}_source", f"{name}_confidence"]
    ws.append(header)
    for doc in reviews:
        row = [doc.label]
        for name in field_names:
            decision = doc.decisions.get(name)
            confidence = doc.result.result[name].confidence
            row += [
                _cell(decision.value) if decision else None,
                decision.source if decision else None,
                confidence,
            ]
        ws.append(row)


def _write_columns(ws, reviews: list[DocumentReview]) -> None:
    if not reviews:
        return
    field_names = reviews[0].field_names()
    ws.append([""] + [doc.label for doc in reviews])
    for name in field_names:
        value_row = [f"{name}_value"]
        source_row = [f"{name}_source"]
        conf_row = [f"{name}_confidence"]
        for doc in reviews:
            decision = doc.decisions.get(name)
            confidence = doc.result.result[name].confidence
            value_row.append(_cell(decision.value) if decision else None)
            source_row.append(decision.source if decision else None)
            conf_row.append(confidence)
        ws.append(value_row)
        ws.append(source_row)
        ws.append(conf_row)
