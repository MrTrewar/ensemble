from prompt import build_prompt
from models import ExtractionSchema, FieldDefinition


def test_build_prompt_contains_fields():
    schema = ExtractionSchema(
        fields=[
            FieldDefinition(name="firmenname", type="string", description="Name des Unternehmens"),
            FieldDefinition(name="betrag", type="number", description="Vertragswert in Euro"),
        ]
    )
    prompt = build_prompt(schema)
    assert "firmenname" in prompt
    assert "betrag" in prompt
    assert "Name des Unternehmens" in prompt
    assert '{"value":' in prompt or '"value"' in prompt


def test_build_prompt_includes_instructions():
    schema = ExtractionSchema(
        fields=[FieldDefinition(name="x", type="string", description="test")]
    )
    prompt = build_prompt(schema)
    assert "Extrahiere" in prompt or "Extract" in prompt
    assert "quote" in prompt
    assert "null" in prompt


def test_build_prompt_json_format():
    schema = ExtractionSchema(
        fields=[
            FieldDefinition(name="name", type="string", description="Name"),
            FieldDefinition(name="age", type="number", description="Alter"),
        ]
    )
    prompt = build_prompt(schema)
    assert '"name"' in prompt
    assert '"age"' in prompt
