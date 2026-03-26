from __future__ import annotations

from models import ExtractionSchema


def build_prompt(schema: ExtractionSchema) -> str:
    field_lines = []
    json_fields = []
    for f in schema.fields:
        field_lines.append(f"- {f.name} ({f.type}): {f.description}")
        json_fields.append(f'  "{f.name}": {{"value": "...", "quote": "..."}}')

    fields_block = "\n".join(field_lines)
    json_block = "{\n" + ",\n".join(json_fields) + "\n}"

    return f"""Extrahiere die folgenden Felder aus dem Text.
Gib für jedes Feld den Wert und das exakte Zitat aus dem Quelltext zurück.
Wenn ein Feld nicht gefunden wird, setze value und quote auf null.

Felder:
{fields_block}

Antworte ausschließlich im folgenden JSON-Format:
{json_block}"""
