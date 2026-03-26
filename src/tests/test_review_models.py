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

    def test_empty_documents_raises_value_error(self):
        with pytest.raises(ValueError, match="at least one document"):
            ReviewSession([])
