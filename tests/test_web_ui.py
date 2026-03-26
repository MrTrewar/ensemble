import io
import pytest
from openpyxl import load_workbook
from models import Vote, FieldResult, Meta, EnsembleResult
from review_models import FieldDecision, DocumentReview, ReviewSession
import web_ui


def make_doc_with_votes(label: str) -> DocumentReview:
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
    meta = Meta(
        models_used=["model-a", "model-b"],
        total_time_ms=0,
        total_cost_usd=0.0,
        per_model_stats={},
    )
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
        assert resp.status_code == 302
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
        assert "spreadsheetml" in resp.content_type
        assert "attachment" in resp.headers.get("Content-Disposition", "")
        wb = load_workbook(io.BytesIO(resp.data))
        assert wb.active is not None

    def test_index_shows_warning_when_session_incomplete(self, client):
        resp = client.get("/")
        assert b"nicht alle felder entschieden" in resp.data.lower() or b"Nicht alle" in resp.data

    def test_index_no_warning_when_session_complete(self, client):
        # Decide all fields for all documents
        for doc in web_ui._session.documents:
            for field_name in doc.field_names():
                doc.decisions[field_name] = __import__('review_models').FieldDecision(value="x", source="model-a")
        resp = client.get("/")
        assert b"Nicht alle Felder" not in resp.data
