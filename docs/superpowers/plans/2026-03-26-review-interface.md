# Review Interface (Phase 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a three-mode review interface (Web, Terminal, Excel) for EnsembleResult JSON files from Phase 1.

**Architecture:** Shared dataclasses in `review_models.py` hold mutable review state; `review.py` handles CLI and file loading; three independent modules (`web_ui.py`, `terminal_ui.py`, `excel_export.py`) consume the shared state; `templates/review.html` is the Jinja2 template for the Flask UI.

**Tech Stack:** Python 3.11+, Flask, Textual, openpyxl, pytest

---

## File Structure

| File | Action | Purpose |
|------|--------|---------|
| `review_models.py` | Create | FieldDecision, DocumentReview, ReviewSession dataclasses |
| `excel_export.py` | Create | Pure export function → xlsx bytes or file |
| `review.py` | Create | CLI (argparse), file loading, dispatch to UI modules |
| `web_ui.py` | Create | Flask app, routes, module-level session reference |
| `templates/review.html` | Create | Jinja2 template for Web UI |
| `terminal_ui.py` | Create | Textual TUI app |
| `tests/conftest.py` | Create | Shared pytest fixtures |
| `tests/test_review_models.py` | Create | Unit tests for ReviewSession |
| `tests/test_excel_export.py` | Create | Unit tests for export logic |
| `tests/test_review_cli.py` | Create | Unit tests for loading/CLI logic |
| `tests/test_web_ui.py` | Create | Flask test client tests |
| `requirements.txt` | Modify | Add flask, textual, openpyxl |

---

## Task 1: review_models.py

**Files:**
- Create: `review_models.py`
- Create: `tests/conftest.py`
- Create: `tests/test_review_models.py`

### Background

`EnsembleResult` (from existing `models.py`) has:
- `result: dict[str, FieldResult]` — field name → FieldResult
- `FieldResult.votes: dict[str, Vote]` — model name → Vote (value + quote)
- `FieldResult.confidence: Literal["high", "medium", "low"]`
- `Vote.quote: str | None`

The review layer adds `FieldDecision` (the user's confirmed answer per field) and `ReviewSession` (navigation + completion state over a list of documents).

- [ ] **Step 1: Write the failing tests**

`tests/conftest.py`:
```python
import json
import pytest
from models import EnsembleResult, FieldResult, Vote, Meta


def make_ensemble_result(fields: dict[str, str]) -> EnsembleResult:
    """Create a minimal EnsembleResult with given field names and string values."""
    result = {
        name: FieldResult(value=val, confidence="high", agreement="2/2", votes={})
        for name, val in fields.items()
    }
    meta = Meta(
        models_used=[],
        total_time_ms=0,
        total_cost_usd=0.0,
        per_model_stats={},
    )
    return EnsembleResult(result=result, meta=meta, raw_responses={})


def make_ensemble_json(fields: dict[str, str]) -> dict:
    """Return dict suitable for json.dumps and EnsembleResult.model_validate."""
    result = {
        name: {"value": val, "confidence": "high", "agreement": "2/2", "votes": {}}
        for name, val in fields.items()
    }
    return {
        "result": result,
        "meta": {
            "models_used": [],
            "total_time_ms": 0,
            "total_cost_usd": 0.0,
            "per_model_stats": {},
        },
        "raw_responses": {},
    }
```

`tests/test_review_models.py`:
```python
import pytest
from conftest import make_ensemble_result
from review_models import FieldDecision, DocumentReview, ReviewSession


def make_doc(label: str, fields: dict[str, str]) -> DocumentReview:
    return DocumentReview(label=label, result=make_ensemble_result(fields))


class TestDocumentReview:
    def test_field_names_matches_result_keys(self):
        doc = make_doc("a", {"x": "1", "y": "2"})
        assert set(doc.field_names()) == {"x", "y"}


class TestReviewSession:
    def test_current_returns_first_document(self):
        session = ReviewSession([make_doc("a", {"x": "1"}), make_doc("b", {"x": "2"})])
        assert session.current.label == "a"

    def test_go_next_advances_index(self):
        session = ReviewSession([make_doc("a", {"x": "1"}), make_doc("b", {"x": "2"})])
        result = session.go_next()
        assert result is True
        assert session.current.label == "b"

    def test_go_next_at_last_returns_false(self):
        session = ReviewSession([make_doc("a", {"x": "1"})])
        assert session.go_next() is False
        assert session.current_index == 0

    def test_go_prev_at_first_returns_false(self):
        session = ReviewSession([make_doc("a", {"x": "1"})])
        assert session.go_prev() is False

    def test_go_prev_moves_back(self):
        session = ReviewSession([make_doc("a", {"x": "1"}), make_doc("b", {"x": "2"})])
        session.go_next()
        assert session.go_prev() is True
        assert session.current.label == "a"

    def test_is_complete_false_when_no_decisions(self):
        session = ReviewSession([make_doc("a", {"x": "1", "y": "2"})])
        assert session.is_complete is False

    def test_is_complete_true_when_all_fields_decided(self):
        doc = make_doc("a", {"x": "1", "y": "2"})
        doc.decisions["x"] = FieldDecision(value="1", source="model-a")
        doc.decisions["y"] = FieldDecision(value="2", source="custom")
        session = ReviewSession([doc])
        assert session.is_complete is True

    def test_is_complete_false_when_partially_decided(self):
        doc = make_doc("a", {"x": "1", "y": "2"})
        doc.decisions["x"] = FieldDecision(value="1", source="model-a")
        session = ReviewSession([doc])
        assert session.is_complete is False

    def test_is_complete_across_multiple_docs(self):
        doc_a = make_doc("a", {"x": "1"})
        doc_a.decisions["x"] = FieldDecision(value="1", source="model-a")
        doc_b = make_doc("b", {"x": "2"})  # no decision
        session = ReviewSession([doc_a, doc_b])
        assert session.is_complete is False
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/gerorawert/Documents/Github/ensemble
python -m pytest tests/test_review_models.py -v 2>&1 | head -20
```
Expected: ImportError for `review_models`

- [ ] **Step 3: Implement review_models.py**

```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models import EnsembleResult


@dataclass
class FieldDecision:
    value: Any
    source: str  # model name, "custom", or "ensemble"


@dataclass
class DocumentReview:
    label: str
    result: EnsembleResult
    decisions: dict[str, FieldDecision] = field(default_factory=dict)

    def field_names(self) -> list[str]:
        return list(self.result.result.keys())


class ReviewSession:
    def __init__(self, documents: list[DocumentReview]):
        self.documents = documents
        self.current_index = 0

    @property
    def current(self) -> DocumentReview:
        return self.documents[self.current_index]

    @property
    def is_complete(self) -> bool:
        for doc in self.documents:
            if set(doc.decisions.keys()) != set(doc.result.result.keys()):
                return False
        return True

    def go_next(self) -> bool:
        """Returns True if navigation succeeded."""
        if self.current_index < len(self.documents) - 1:
            self.current_index += 1
            return True
        return False

    def go_prev(self) -> bool:
        """Returns True if navigation succeeded."""
        if self.current_index > 0:
            self.current_index -= 1
            return True
        return False
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_review_models.py -v
```
Expected: 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add review_models.py tests/conftest.py tests/test_review_models.py
git commit -m "feat: add review data models (FieldDecision, DocumentReview, ReviewSession)"
```

---

## Task 2: excel_export.py

**Files:**
- Create: `excel_export.py`
- Create: `tests/test_excel_export.py`

### Background

Pure export function: takes a `list[DocumentReview]` and orientation, returns xlsx as bytes (for Flask download) or writes to file (for CLI). Two orientations:
- `rows`: header row with `label, field_value, field_source, field_confidence` per field; one data row per document
- `columns`: first row = document labels; three rows per field (value, source, confidence)

Undecided fields → `None` in the cell.

- [ ] **Step 1: Write the failing tests**

`tests/test_excel_export.py`:
```python
import io
import pytest
from openpyxl import load_workbook
from conftest import make_ensemble_result
from models import Vote, FieldResult
from review_models import FieldDecision, DocumentReview
from excel_export import export_to_bytes


def make_doc(label: str, fields: dict[str, str]) -> DocumentReview:
    return DocumentReview(label=label, result=make_ensemble_result(fields))


class TestExportRows:
    def test_header_row_contains_label_and_field_columns(self):
        doc = make_doc("doc1", {"name": "Müller", "amount": "5000"})
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "rows"))).active
        assert ws.cell(1, 1).value == "label"
        assert ws.cell(1, 2).value == "name_value"
        assert ws.cell(1, 3).value == "name_source"
        assert ws.cell(1, 4).value == "name_confidence"
        assert ws.cell(1, 5).value == "amount_value"

    def test_document_label_in_first_column(self):
        doc = make_doc("my-doc", {"x": "1"})
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "rows"))).active
        assert ws.cell(2, 1).value == "my-doc"

    def test_decided_field_value_and_source(self):
        doc = make_doc("doc1", {"name": "Müller"})
        doc.decisions["name"] = FieldDecision(value="Müller GmbH", source="claude-sonnet-4-6")
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "rows"))).active
        assert ws.cell(2, 2).value == "Müller GmbH"
        assert ws.cell(2, 3).value == "claude-sonnet-4-6"
        assert ws.cell(2, 4).value == "high"

    def test_undecided_field_is_none(self):
        doc = make_doc("doc1", {"name": "Müller"})
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "rows"))).active
        assert ws.cell(2, 2).value is None
        assert ws.cell(2, 3).value is None

    def test_multiple_documents_produce_multiple_rows(self):
        docs = [make_doc("a", {"x": "1"}), make_doc("b", {"x": "2"})]
        ws = load_workbook(io.BytesIO(export_to_bytes(docs, "rows"))).active
        assert ws.cell(2, 1).value == "a"
        assert ws.cell(3, 1).value == "b"

    def test_empty_list_produces_only_header(self):
        # No crash, empty workbook
        data = export_to_bytes([], "rows")
        ws = load_workbook(io.BytesIO(data)).active
        assert ws.max_row <= 1


class TestExportColumns:
    def test_first_row_has_document_labels(self):
        docs = [make_doc("doc1", {"x": "1"}), make_doc("doc2", {"x": "2"})]
        ws = load_workbook(io.BytesIO(export_to_bytes(docs, "columns"))).active
        assert ws.cell(1, 2).value == "doc1"
        assert ws.cell(1, 3).value == "doc2"

    def test_field_row_labels(self):
        doc = make_doc("doc1", {"name": "Müller"})
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "columns"))).active
        assert ws.cell(2, 1).value == "name_value"
        assert ws.cell(3, 1).value == "name_source"
        assert ws.cell(4, 1).value == "name_confidence"

    def test_decided_value_appears_in_correct_cell(self):
        doc = make_doc("doc1", {"name": "Müller"})
        doc.decisions["name"] = FieldDecision(value="Müller GmbH", source="custom")
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "columns"))).active
        # Row 2 = name_value, Col 2 = doc1
        assert ws.cell(2, 2).value == "Müller GmbH"
        assert ws.cell(3, 2).value == "custom"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_excel_export.py -v 2>&1 | head -20
```
Expected: ImportError for `excel_export`

- [ ] **Step 3: Implement excel_export.py**

```python
from __future__ import annotations

import io
from typing import Literal

from openpyxl import Workbook

from review_models import DocumentReview

Orientation = Literal["rows", "columns"]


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
                decision.value if decision else None,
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
            value_row.append(decision.value if decision else None)
            source_row.append(decision.source if decision else None)
            conf_row.append(confidence)
        ws.append(value_row)
        ws.append(source_row)
        ws.append(conf_row)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_excel_export.py -v
```
Expected: 9 tests PASS

- [ ] **Step 5: Commit**

```bash
git add excel_export.py tests/test_excel_export.py
git commit -m "feat: add Excel export with rows/columns orientation"
```

---

## Task 3: review.py (CLI + file loading)

**Files:**
- Create: `review.py`
- Create: `tests/test_review_cli.py`

### Background

`review.py` is the CLI entry point. It:
1. Parses args (`--mode`, `--output`, `--orientation`, `files`)
2. Loads JSON files into `list[DocumentReview]`
3. For `--mode excel`: fills decisions with ensemble defaults, calls `excel_export.export_to_file()`
4. For `--mode web/terminal`: creates `ReviewSession`, delegates to `web_ui.run()` or `terminal_ui.run()`

The loading functions are tested independently; `web_ui.run()` and `terminal_ui.run()` are mocked in tests.

- [ ] **Step 1: Write the failing tests**

`tests/test_review_cli.py`:
```python
import json
import sys
import pytest
from pathlib import Path
from conftest import make_ensemble_json
from review import load_files, apply_ensemble_defaults


class TestLoadFiles:
    def test_single_file(self, tmp_path):
        f = tmp_path / "result.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller"})))
        reviews = load_files([str(f)])
        assert len(reviews) == 1
        assert reviews[0].label == "result"

    def test_label_is_stem_without_extension(self, tmp_path):
        f = tmp_path / "my-contract.json"
        f.write_text(json.dumps(make_ensemble_json({"x": "1"})))
        reviews = load_files([str(f)])
        assert reviews[0].label == "my-contract"

    def test_directory_loads_all_json_files(self, tmp_path):
        (tmp_path / "a.json").write_text(json.dumps(make_ensemble_json({"x": "1"})))
        (tmp_path / "b.json").write_text(json.dumps(make_ensemble_json({"x": "2"})))
        (tmp_path / "notes.txt").write_text("ignored")
        reviews = load_files([str(tmp_path)])
        assert len(reviews) == 2

    def test_invalid_json_exits_with_error(self, tmp_path):
        f = tmp_path / "bad.json"
        f.write_text("not valid json {{")
        with pytest.raises(SystemExit) as exc:
            load_files([str(f)])
        assert exc.value.code == 1

    def test_invalid_schema_exits_with_error(self, tmp_path):
        f = tmp_path / "wrong.json"
        f.write_text(json.dumps({"unexpected": "structure"}))
        with pytest.raises(SystemExit) as exc:
            load_files([str(f)])
        assert exc.value.code == 1

    def test_empty_directory_exits(self, tmp_path):
        with pytest.raises(SystemExit) as exc:
            load_files([str(tmp_path)])
        assert exc.value.code == 1

    def test_multiple_files(self, tmp_path):
        f1 = tmp_path / "a.json"
        f2 = tmp_path / "b.json"
        f1.write_text(json.dumps(make_ensemble_json({"x": "1"})))
        f2.write_text(json.dumps(make_ensemble_json({"x": "2"})))
        reviews = load_files([str(f1), str(f2)])
        assert len(reviews) == 2


class TestApplyEnsembleDefaults:
    def test_all_fields_get_ensemble_source(self, tmp_path):
        f = tmp_path / "r.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller", "amount": "5000"})))
        reviews = load_files([str(f)])
        apply_ensemble_defaults(reviews)
        assert reviews[0].decisions["name"].source == "ensemble"
        assert reviews[0].decisions["amount"].source == "ensemble"

    def test_value_matches_field_result_value(self, tmp_path):
        f = tmp_path / "r.json"
        f.write_text(json.dumps(make_ensemble_json({"name": "Müller GmbH"})))
        reviews = load_files([str(f)])
        apply_ensemble_defaults(reviews)
        assert reviews[0].decisions["name"].value == "Müller GmbH"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_review_cli.py -v 2>&1 | head -20
```
Expected: ImportError for `review`

- [ ] **Step 3: Implement review.py**

```python
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from models import EnsembleResult
from review_models import DocumentReview, FieldDecision, ReviewSession


def load_files(paths: list[str]) -> list[DocumentReview]:
    """Resolve paths (files or directories), load EnsembleResult JSON files."""
    resolved: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            resolved.extend(sorted(path.glob("*.json")))
        else:
            resolved.append(path)

    if not resolved:
        print("Error: No JSON files found.", file=sys.stderr)
        sys.exit(1)

    reviews: list[DocumentReview] = []
    for path in resolved:
        try:
            data = json.loads(path.read_text())
            result = EnsembleResult.model_validate(data)
        except Exception as e:
            print(f"Error loading {path}: {e}", file=sys.stderr)
            sys.exit(1)
        reviews.append(DocumentReview(label=path.stem, result=result))

    return reviews


def apply_ensemble_defaults(reviews: list[DocumentReview]) -> None:
    """Pre-fill all decisions with ensemble consensus values (for --mode excel)."""
    for doc in reviews:
        for field_name, field_result in doc.result.result.items():
            doc.decisions[field_name] = FieldDecision(
                value=field_result.value,
                source="ensemble",
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Review LLM Ensemble results")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["web", "terminal", "excel"],
        help="UI mode",
    )
    parser.add_argument("files", nargs="+", help="JSON result files or directory")
    parser.add_argument("--output", help="Output path for Excel file")
    parser.add_argument(
        "--orientation",
        choices=["rows", "columns"],
        default="rows",
        help="Excel orientation: rows (default) or columns",
    )

    args = parser.parse_args()

    if args.mode == "excel" and not args.output:
        parser.error("--output is required for --mode excel")

    reviews = load_files(args.files)
    session = ReviewSession(reviews)

    if args.mode == "excel":
        apply_ensemble_defaults(reviews)
        from excel_export import export_to_file
        export_to_file(reviews, args.output, orientation=args.orientation)
        print(f"Exported to {args.output}")

    elif args.mode == "web":
        output = args.output or "export.xlsx"
        from web_ui import run as run_web
        run_web(session, output_path=output, orientation=args.orientation)

    elif args.mode == "terminal":
        output = args.output or "export.xlsx"
        from terminal_ui import run as run_terminal
        run_terminal(session, output_path=output)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python -m pytest tests/test_review_cli.py -v
```
Expected: 9 tests PASS

- [ ] **Step 5: Commit**

```bash
git add review.py tests/test_review_cli.py
git commit -m "feat: add review CLI with file loading and ensemble-default export"
```

---

## Task 4: web_ui.py + templates/review.html

**Files:**
- Create: `web_ui.py`
- Create: `templates/review.html`
- Create: `tests/test_web_ui.py`

### Background

Flask app with module-level `_session` reference set by `run()`. Routes:
- `GET /` → render current document
- `POST /decide` → save FieldDecision for one field, redirect to `/`
- `GET /next`, `GET /prev` → navigate, redirect to `/`
- `GET /export?orientation=rows` → HTTP download of xlsx

The Flask test client runs without starting a real server, so `run()` is not called in tests — `_session` is set directly.

- [ ] **Step 1: Write the failing tests**

`tests/test_web_ui.py`:
```python
import io
import pytest
from openpyxl import load_workbook
from conftest import make_ensemble_result
from models import Vote, FieldResult
from review_models import FieldDecision, DocumentReview, ReviewSession
import web_ui


def make_doc_with_votes(label: str) -> DocumentReview:
    """DocumentReview with real votes so the template has something to render."""
    result = {
        "name": FieldResult(
            value="Müller GmbH",
            confidence="high",
            agreement="2/2",
            votes={
                "model-a": Vote(value="Müller GmbH", quote="Die Müller GmbH"),
                "model-b": Vote(value="Müller GmbH", quote=None),
            },
        )
    }
    from models import Meta, EnsembleResult
    meta = Meta(models_used=["model-a", "model-b"], total_time_ms=0, total_cost_usd=0.0, per_model_stats={})
    ensemble = EnsembleResult(result=result, meta=meta, raw_responses={})
    return DocumentReview(label=label, result=ensemble)


@pytest.fixture
def client():
    web_ui.app.config["TESTING"] = True
    web_ui._session = ReviewSession([make_doc_with_votes("doc1"), make_doc_with_votes("doc2")])
    web_ui._orientation = "rows"
    return web_ui.app.test_client()


class TestWebUI:
    def test_index_returns_200(self, client):
        resp = client.get("/")
        assert resp.status_code == 200

    def test_index_shows_document_label(self, client):
        resp = client.get("/")
        assert b"doc1" in resp.data

    def test_index_shows_field_name(self, client):
        resp = client.get("/")
        assert b"name" in resp.data

    def test_decide_saves_model_decision(self, client):
        resp = client.post("/decide", data={"field_name": "name", "source": "model-a"})
        assert resp.status_code == 302  # redirect
        assert web_ui._session.current.decisions["name"].source == "model-a"
        assert web_ui._session.current.decisions["name"].value == "Müller GmbH"

    def test_decide_saves_custom_decision(self, client):
        resp = client.post(
            "/decide",
            data={"field_name": "name", "source": "custom", "custom_value": "Custom Name GmbH"},
        )
        assert resp.status_code == 302
        assert web_ui._session.current.decisions["name"].value == "Custom Name GmbH"
        assert web_ui._session.current.decisions["name"].source == "custom"

    def test_next_advances_document(self, client):
        client.get("/next")
        assert web_ui._session.current_index == 1

    def test_prev_at_first_stays(self, client):
        client.get("/prev")
        assert web_ui._session.current_index == 0

    def test_export_returns_xlsx(self, client):
        resp = client.get("/export?orientation=rows")
        assert resp.status_code == 200
        assert resp.content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        # Verify it's a valid xlsx
        wb = load_workbook(io.BytesIO(resp.data))
        assert wb.active is not None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python -m pytest tests/test_web_ui.py -v 2>&1 | head -20
```
Expected: ImportError for `web_ui`

- [ ] **Step 3: Implement web_ui.py**

```python
from __future__ import annotations

import io
import threading
import webbrowser

from flask import Flask, redirect, render_template, request, send_file, url_for

from review_models import FieldDecision, ReviewSession

app = Flask(__name__, template_folder="templates")
_session: ReviewSession | None = None
_output_path: str = "export.xlsx"
_orientation: str = "rows"


def run(
    session: ReviewSession,
    output_path: str = "export.xlsx",
    orientation: str = "rows",
) -> None:
    global _session, _output_path, _orientation
    _session = session
    _output_path = output_path
    _orientation = orientation
    threading.Timer(0.5, lambda: webbrowser.open("http://localhost:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=False)


@app.route("/")
def index():
    doc = _session.current
    return render_template(
        "review.html",
        doc=doc,
        doc_index=_session.current_index + 1,
        total_docs=len(_session.documents),
        decided=len(doc.decisions),
        total_fields=len(doc.field_names()),
        is_first=_session.current_index == 0,
        is_last=_session.current_index == len(_session.documents) - 1,
        session_complete=_session.is_complete,
        orientation=_orientation,
    )


@app.route("/decide", methods=["POST"])
def decide():
    field_name = request.form["field_name"]
    source = request.form["source"]
    if source == "custom":
        value = request.form.get("custom_value", "")
    else:
        vote = _session.current.result.result[field_name].votes.get(source)
        value = vote.value if vote else None
    _session.current.decisions[field_name] = FieldDecision(value=value, source=source)
    return redirect(url_for("index"))


@app.route("/next")
def next_doc():
    _session.go_next()
    return redirect(url_for("index"))


@app.route("/prev")
def prev_doc():
    _session.go_prev()
    return redirect(url_for("index"))


@app.route("/export")
def export():
    orientation = request.args.get("orientation", _orientation)
    from excel_export import export_to_bytes
    data = export_to_bytes(_session.documents, orientation=orientation)
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name="export.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
```

- [ ] **Step 4: Create templates/review.html**

Create the directory first: `mkdir -p templates`

```html
<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8">
  <title>Review — {{ doc.label }}</title>
  <style>
    body { font-family: sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; }
    .progress { color: #666; margin-bottom: 1rem; }
    .field { border: 1px solid #ddd; border-radius: 6px; padding: 1rem; margin-bottom: 1rem; }
    .field.low-conf { border-color: #f0ad4e; background: #fffbe6; }
    .field.decided { border-color: #5cb85c; }
    .field h3 { margin: 0 0 0.5rem 0; display: flex; align-items: center; gap: 0.5rem; }
    .badge { font-size: 0.75em; padding: 2px 6px; border-radius: 3px; color: white; }
    .badge-high { background: #5cb85c; }
    .badge-medium { background: #f0ad4e; }
    .badge-low { background: #d9534f; }
    .decided-indicator { color: #5cb85c; font-size: 0.9em; }
    .vote-option { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.4rem; margin: 0.3rem 0; }
    .quote { font-size: 0.82em; color: #666; font-style: italic; }
    .custom-row { display: flex; align-items: center; gap: 0.5rem; margin-top: 0.3rem; }
    input[type="text"] { padding: 0.2rem 0.4rem; width: 220px; border: 1px solid #ccc; border-radius: 3px; }
    button[type="submit"] { margin-top: 0.6rem; padding: 0.3rem 0.8rem; cursor: pointer; }
    .nav { display: flex; gap: 1rem; margin-top: 2rem; }
    .nav a button { padding: 0.5rem 1.2rem; cursor: pointer; }
    .export-area { margin-top: 2rem; padding: 1rem; background: #f8f8f8; border-radius: 6px; display: flex; align-items: center; gap: 1rem; flex-wrap: wrap; }
    .warning { color: #d9534f; font-size: 0.9em; }
  </style>
</head>
<body>
  <p class="progress">
    Dokument {{ doc_index }}/{{ total_docs }} &mdash; {{ decided }}/{{ total_fields }} Felder entschieden
  </p>
  <h1>{{ doc.label }}</h1>

  {% for field_name, field_result in doc.result.result.items() %}
  {% set decision = doc.decisions.get(field_name) %}
  <div class="field {% if field_result.confidence == 'low' %}low-conf{% endif %} {% if decision %}decided{% endif %}">
    <h3>
      {{ field_name }}
      <span class="badge badge-{{ field_result.confidence }}">{{ field_result.confidence }}</span>
      <span class="badge" style="background:#aaa">{{ field_result.agreement }}</span>
      {% if decision %}
      <span class="decided-indicator">&#10003; {{ decision.value }} <em>({{ decision.source }})</em></span>
      {% endif %}
    </h3>
    <form method="post" action="/decide">
      <input type="hidden" name="field_name" value="{{ field_name }}">
      {% for model_name, vote in field_result.votes.items() %}
      <div class="vote-option">
        <label>
          <input type="radio" name="source" value="{{ model_name }}"
            {% if decision and decision.source == model_name %}checked{% endif %}>
          <strong>{{ model_name }}:</strong> {{ vote.value }}
        </label>
        {% if vote.quote %}
        <span class="quote">&bdquo;{{ vote.quote[:100] }}{% if vote.quote | length > 100 %}&hellip;{% endif %}&ldquo;</span>
        {% endif %}
      </div>
      {% endfor %}
      <div class="custom-row">
        <label>
          <input type="radio" name="source" value="custom"
            id="custom_{{ field_name }}"
            {% if decision and decision.source == 'custom' %}checked{% endif %}>
          Eigener Wert:
        </label>
        <input type="text" name="custom_value"
          value="{{ decision.value if decision and decision.source == 'custom' else '' }}"
          onfocus="document.getElementById('custom_{{ field_name }}').checked=true">
      </div>
      <button type="submit">Bestätigen</button>
    </form>
  </div>
  {% endfor %}

  <div class="nav">
    {% if not is_first %}<a href="/prev"><button>&#8592; Zurück</button></a>{% endif %}
    {% if not is_last %}<a href="/next"><button>Weiter &#8594;</button></a>{% endif %}
  </div>

  <div class="export-area">
    <form method="get" action="/export" style="display:flex;align-items:center;gap:0.5rem;">
      <select name="orientation">
        <option value="rows" {% if orientation == 'rows' %}selected{% endif %}>Felder als Spalten (Standard)</option>
        <option value="columns" {% if orientation == 'columns' %}selected{% endif %}>Felder als Zeilen (gedreht)</option>
      </select>
      <button type="submit">Exportieren (.xlsx)</button>
    </form>
    {% if not session_complete %}
    <span class="warning">&#9888; Nicht alle Felder entschieden — unentschiedene Felder werden als null exportiert</span>
    {% endif %}
  </div>
</body>
</html>
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
python -m pytest tests/test_web_ui.py -v
```
Expected: 9 tests PASS

- [ ] **Step 6: Commit**

```bash
git add web_ui.py templates/review.html tests/test_web_ui.py
git commit -m "feat: add Flask web UI for ensemble result review"
```

---

## Task 5: terminal_ui.py

**Files:**
- Create: `terminal_ui.py`

### Background

Textual TUI app. No automated unit tests — Textual's async test harness requires the full widget tree and is complex for radio buttons. Test manually by running the app.

Key Textual concepts:
- `App.compose()` returns widgets via `yield`
- `RadioSet` + `RadioButton` for option selection
- `Input` widget for custom text entry
- `on(RadioSet.Changed)` decorator for handling selection
- Key bindings via `BINDINGS` class attribute

The app stores the `ReviewSession` as an instance variable. Navigation and export are triggered via key bindings.

- [ ] **Step 1: Implement terminal_ui.py**

```python
from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import ScrollableContainer, Vertical, Horizontal
from textual.widgets import Footer, Header, Label, RadioButton, RadioSet, Input, Button, Static
from textual import on

from review_models import FieldDecision, ReviewSession


class FieldWidget(Vertical):
    """Widget for reviewing a single field."""

    def __init__(self, field_name: str, session: ReviewSession) -> None:
        super().__init__()
        self.field_name = field_name
        self.session = session

    def compose(self) -> ComposeResult:
        doc = self.session.current
        field_result = doc.result.result[self.field_name]
        decision = doc.decisions.get(self.field_name)
        conf = field_result.confidence.upper()
        decided_text = f" ✓ {decision.value} ({decision.source})" if decision else ""
        yield Label(f"[bold]{self.field_name}[/bold] [{conf}]{decided_text}")

        options = []
        for model_name, vote in field_result.votes.items():
            label = f"{model_name}: {vote.value}"
            if vote.quote:
                label += f"  [{vote.quote[:60]}...]" if len(vote.quote) > 60 else f"  [{vote.quote}]"
            options.append(RadioButton(label, id=f"vote_{self.field_name}_{model_name}"))

        options.append(RadioButton("Eigener Wert:", id=f"vote_{self.field_name}_custom"))
        yield RadioSet(*options, id=f"radioset_{self.field_name}")
        yield Input(
            placeholder="Eigenen Wert eingeben (e zum Aktivieren)",
            id=f"input_{self.field_name}",
            disabled=True,
        )


class ReviewApp(App):
    CSS = """
    FieldWidget { border: solid $primary; margin: 1; padding: 1; }
    FieldWidget.low { border: solid yellow; }
    Label { margin-bottom: 1; }
    Input { margin-top: 1; }
    """

    BINDINGS = [
        Binding("right", "next_doc", "Nächstes Dokument"),
        Binding("left", "prev_doc", "Vorheriges Dokument"),
        Binding("o", "toggle_orientation", "Orientierung wechseln"),
        Binding("x", "export", "Exportieren"),
        Binding("q", "quit", "Beenden"),
    ]

    def __init__(self, session: ReviewSession, output_path: str = "export.xlsx") -> None:
        super().__init__()
        self.session = session
        self.output_path = output_path
        self.orientation = "rows"  # toggled via 'o' key

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static(self._progress_text(), id="progress")
        yield ScrollableContainer(*self._build_fields(), id="fields-container")
        yield Footer()

    def _progress_text(self) -> str:
        doc = self.session.current
        idx = self.session.current_index + 1
        total = len(self.session.documents)
        decided = len(doc.decisions)
        total_fields = len(doc.field_names())
        return (
            f"Dokument {idx}/{total} — {decided}/{total_fields} Felder entschieden  |  "
            f"Orientierung: {self.orientation}  |  ← → Navigation  |  o Orientierung  |  x Export  |  q Beenden"
        )

    def _build_fields(self) -> list[FieldWidget]:
        doc = self.session.current
        widgets = []
        for field_name in doc.field_names():
            w = FieldWidget(field_name, self.session)
            if doc.result.result[field_name].confidence == "low":
                w.add_class("low")
            widgets.append(w)
        return widgets

    def _refresh_view(self) -> None:
        """Rebuild the field container and progress after navigation."""
        container = self.query_one("#fields-container", ScrollableContainer)
        container.remove_children()
        for w in self._build_fields():
            container.mount(w)
        self.query_one("#progress", Static).update(self._progress_text())

    @on(RadioSet.Changed)
    def on_radio_changed(self, event: RadioSet.Changed) -> None:
        # e.g. radioset_name → field_name = "name"
        set_id = event.radio_set.id or ""
        if not set_id.startswith("radioset_"):
            return
        field_name = set_id[len("radioset_"):]
        btn_id = event.pressed.id or ""
        # btn_id format: vote_{field_name}_{source}
        prefix = f"vote_{field_name}_"
        source = btn_id[len(prefix):]

        input_widget = self.query_one(f"#input_{field_name}", Input)
        if source == "custom":
            input_widget.disabled = False
            input_widget.focus()
        else:
            input_widget.disabled = True
            doc = self.session.current
            vote = doc.result.result[field_name].votes.get(source)
            value = vote.value if vote else None
            doc.decisions[field_name] = FieldDecision(value=value, source=source)

    @on(Input.Submitted)
    def on_input_submitted(self, event: Input.Submitted) -> None:
        input_id = event.input.id or ""
        if not input_id.startswith("input_"):
            return
        field_name = input_id[len("input_"):]
        self.session.current.decisions[field_name] = FieldDecision(
            value=event.value, source="custom"
        )

    def action_next_doc(self) -> None:
        self.session.go_next()
        self._refresh_view()

    def action_prev_doc(self) -> None:
        self.session.go_prev()
        self._refresh_view()

    def action_toggle_orientation(self) -> None:
        self.orientation = "columns" if self.orientation == "rows" else "rows"
        self.query_one("#progress", Static).update(self._progress_text())
        self.notify(f"Orientierung: {self.orientation}")

    def action_export(self) -> None:
        from excel_export import export_to_file
        export_to_file(self.session.documents, self.output_path, orientation=self.orientation)
        if not self.session.is_complete:
            self.notify(f"⚠ Export mit unentschiedenen Feldern → {self.output_path}", severity="warning")
        else:
            self.notify(f"✓ Exportiert nach {self.output_path} (Orientierung: {self.orientation})")


def run(session: ReviewSession, output_path: str = "export.xlsx") -> None:
    app = ReviewApp(session, output_path)
    app.run()
```

- [ ] **Step 2: Manual smoke test**

Create a minimal test JSON:
```bash
echo '{"result":{"name":{"value":"Test GmbH","confidence":"high","agreement":"2/2","votes":{"model-a":{"value":"Test GmbH","quote":"Die Test GmbH"}}}},"meta":{"models_used":["model-a"],"total_time_ms":100,"total_cost_usd":0.001,"per_model_stats":{}},"raw_responses":{}}' > /tmp/test_review.json
python review.py --mode terminal /tmp/test_review.json
```
Expected: Textual TUI opens, shows field "name" with one radio button for "model-a" and one for "Eigener Wert". Progress bar shows current orientation. Press `o` to toggle orientation (rows/columns), `x` to export, `q` to quit.

- [ ] **Step 3: Commit**

```bash
git add terminal_ui.py
git commit -m "feat: add Textual terminal UI for ensemble result review"
```

---

## Task 6: requirements.txt

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add new dependencies**

```
anthropic>=0.42.0
google-genai>=1.0.0
pydantic>=2.0.0
rapidfuzz>=3.0.0
pytest>=8.0.0
pytest-asyncio>=0.24.0
flask>=3.0.0
textual>=0.70.0
openpyxl>=3.1.0
```

- [ ] **Step 2: Install and verify**

```bash
pip install flask>=3.0.0 textual>=0.70.0 openpyxl>=3.1.0
python -m pytest tests/test_review_models.py tests/test_excel_export.py tests/test_review_cli.py tests/test_web_ui.py -v
```
Expected: All tests PASS

- [ ] **Step 3: Full test suite**

```bash
python -m pytest -v
```
Expected: All existing + new tests PASS (no regressions)

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "feat: add flask, textual, openpyxl dependencies for Phase 2 review interface"
```
