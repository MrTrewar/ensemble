import pytest
from models import (
    FieldDefinition,
    ExtractionSchema,
    ModelFieldResult,
    ModelResponse,
    Vote,
    FieldResult,
    ModelStats,
    Meta,
    EnsembleResult,
)


def test_field_definition_valid():
    fd = FieldDefinition(name="firmenname", type="string", description="Name")
    assert fd.name == "firmenname"
    assert fd.type == "string"


def test_field_definition_invalid_type():
    with pytest.raises(ValueError):
        FieldDefinition(name="x", type="invalid", description="X")


def test_extraction_schema():
    schema = ExtractionSchema(
        fields=[
            FieldDefinition(name="name", type="string", description="Name"),
            FieldDefinition(name="amount", type="number", description="Amount"),
        ]
    )
    assert len(schema.fields) == 2


def test_model_field_result_with_value():
    mfr = ModelFieldResult(value="Müller GmbH", quote="Die Müller GmbH...")
    assert mfr.value == "Müller GmbH"


def test_model_field_result_null():
    mfr = ModelFieldResult(value=None, quote=None)
    assert mfr.value is None


def test_model_response():
    mr = ModelResponse(
        model_name="claude-sonnet-4-6",
        fields={"name": ModelFieldResult(value="Test", quote="Test quote")},
        time_ms=1200,
        tokens_in=500,
        tokens_out=100,
        cost_usd=0.003,
    )
    assert mr.model_name == "claude-sonnet-4-6"


def test_field_result():
    fr = FieldResult(
        value="Müller GmbH",
        confidence="high",
        agreement="5/5",
        votes={"model-a": Vote(value="Müller GmbH", quote="quote")},
    )
    assert fr.confidence == "high"


def test_field_result_invalid_confidence():
    with pytest.raises(ValueError):
        FieldResult(
            value="x",
            confidence="very_high",
            agreement="5/5",
            votes={},
        )


def test_ensemble_result():
    er = EnsembleResult(
        result={
            "name": FieldResult(
                value="Test",
                confidence="high",
                agreement="5/5",
                votes={"m": Vote(value="Test", quote="q")},
            )
        },
        meta=Meta(
            models_used=["m"],
            total_time_ms=100,
            total_cost_usd=0.001,
            per_model_stats={"m": ModelStats(time_ms=100, cost_usd=0.001, tokens_in=10, tokens_out=5)},
        ),
        raw_responses={"m": {}},
    )
    assert er.result["name"].value == "Test"
