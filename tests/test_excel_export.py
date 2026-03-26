import io
import pytest
from openpyxl import load_workbook
from conftest import make_ensemble_result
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

    def test_undecided_field_has_ensemble_confidence(self):
        # confidence is always from ensemble result, even for undecided fields
        doc = make_doc("doc1", {"name": "Müller"})
        ws = load_workbook(io.BytesIO(export_to_bytes([doc], "rows"))).active
        assert ws.cell(2, 2).value is None   # value = None (undecided)
        assert ws.cell(2, 3).value is None   # source = None (undecided)
        assert ws.cell(2, 4).value == "high" # confidence always from ensemble

    def test_multiple_documents_produce_multiple_rows(self):
        docs = [make_doc("a", {"x": "1"}), make_doc("b", {"x": "2"})]
        ws = load_workbook(io.BytesIO(export_to_bytes(docs, "rows"))).active
        assert ws.cell(2, 1).value == "a"
        assert ws.cell(3, 1).value == "b"

    def test_empty_list_does_not_crash(self):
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
        assert ws.cell(2, 2).value == "Müller GmbH"
        assert ws.cell(3, 2).value == "custom"
