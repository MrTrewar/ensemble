# LLM-Ensemble Extraction Engine — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Python-basierte Extraction Engine, die 5 LLMs parallel aufruft und per Majority-Voting Konfidenz-Scores für jedes extrahierte Feld berechnet.

**Architecture:** Modulare Pipeline — `config.py` definiert Modelle, `models.py` typiert I/O, `llm_clients.py` ruft APIs auf, `comparator.py` vergleicht/voted, `ensemble.py` orchestriert alles und bietet CLI + importierbares Interface.

**Tech Stack:** Python 3.11+, Pydantic v2, anthropic SDK, google-genai SDK, rapidfuzz (Levenshtein), asyncio, argparse, pytest

---

## File Map

| File | Responsibility |
|------|---------------|
| `ensemble/config.py` | Modell-Liste, Preise, Retry-Konstanten |
| `ensemble/models.py` | Pydantic-Modelle für Schema, Responses, Output |
| `ensemble/comparator.py` | `compare_values`, `majority_vote` — pure functions |
| `ensemble/prompt.py` | Dynamische Prompt-Generierung aus Schema |
| `ensemble/llm_clients.py` | `BaseLLMClient`, `AnthropicClient`, `GeminiClient` mit Retry |
| `ensemble/ensemble.py` | Orchestrator `extract()` + CLI |
| `ensemble/requirements.txt` | Dependencies |
| `ensemble/tests/test_models.py` | Tests für Pydantic-Validierung |
| `ensemble/tests/test_comparator.py` | Tests für Vergleichslogik + Voting |
| `ensemble/tests/test_prompt.py` | Tests für Prompt-Generierung |
| `ensemble/tests/test_llm_clients.py` | Tests für Retry-Logik (mocked) |
| `ensemble/tests/test_ensemble.py` | Integration-Tests mit gemockten Clients |

---

### Task 1: Project Setup + Config

**Files:**
- Create: `ensemble/config.py`
- Create: `ensemble/requirements.txt`
- Create: `ensemble/__init__.py`
- Create: `ensemble/tests/__init__.py`

- [ ] **Step 1: Create requirements.txt**

```
anthropic>=0.42.0
google-genai>=1.0.0
pydantic>=2.0.0
rapidfuzz>=3.0.0
pytest>=8.0.0
pytest-asyncio>=0.24.0
```

- [ ] **Step 2: Create config.py**

```python
from __future__ import annotations

MODELS = [
    {
        "name": "claude-sonnet-4-6",
        "provider": "anthropic",
        "model_id": "claude-sonnet-4-6",
        "enabled": True,
        "cost_input": 3.00,
        "cost_output": 15.00,
    },
    {
        "name": "gemini-2.5-pro",
        "provider": "google",
        "model_id": "gemini-2.5-pro",
        "enabled": True,
        "cost_input": 1.25,
        "cost_output": 10.00,
    },
    {
        "name": "gemini-2.5-flash",
        "provider": "google",
        "model_id": "gemini-2.5-flash",
        "enabled": True,
        "cost_input": 0.15,
        "cost_output": 0.60,
    },
    {
        "name": "gemini-2.0-flash",
        "provider": "google",
        "model_id": "gemini-2.0-flash",
        "enabled": True,
        "cost_input": 0.10,
        "cost_output": 0.40,
    },
    {
        "name": "gemini-1.5-pro",
        "provider": "google",
        "model_id": "gemini-1.5-pro",
        "enabled": True,
        "cost_input": 1.25,
        "cost_output": 5.00,
    },
]

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 1  # seconds, doubles per attempt


def get_enabled_models(disabled: list[str] | None = None) -> list[dict]:
    disabled = disabled or []
    return [m for m in MODELS if m["enabled"] and m["name"] not in disabled]
```

- [ ] **Step 3: Create empty __init__.py files**

Create `ensemble/__init__.py` and `ensemble/tests/__init__.py` as empty files.

- [ ] **Step 4: Install dependencies and verify**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && pip install -r requirements.txt`

- [ ] **Step 5: Commit**

```bash
git init
git add config.py requirements.txt __init__.py tests/__init__.py
git commit -m "feat: project setup with config and dependencies"
```

---

### Task 2: Pydantic Models

**Files:**
- Create: `ensemble/models.py`
- Create: `ensemble/tests/test_models.py`

- [ ] **Step 1: Write failing tests for models**

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'models'`

- [ ] **Step 3: Implement models.py**

```python
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class FieldDefinition(BaseModel):
    name: str
    type: Literal["string", "number", "date", "array"]
    description: str


class ExtractionSchema(BaseModel):
    fields: list[FieldDefinition]


class ModelFieldResult(BaseModel):
    value: Any
    quote: str | None


class ModelResponse(BaseModel):
    model_name: str
    fields: dict[str, ModelFieldResult]
    time_ms: int
    tokens_in: int
    tokens_out: int
    cost_usd: float


class Vote(BaseModel):
    value: Any
    quote: str | None


class FieldResult(BaseModel):
    value: Any
    confidence: Literal["high", "medium", "low"]
    agreement: str
    votes: dict[str, Vote]


class ModelStats(BaseModel):
    time_ms: int
    cost_usd: float
    tokens_in: int
    tokens_out: int


class Meta(BaseModel):
    models_used: list[str]
    total_time_ms: int
    total_cost_usd: float
    per_model_stats: dict[str, ModelStats]


class EnsembleResult(BaseModel):
    result: dict[str, FieldResult]
    meta: Meta
    raw_responses: dict[str, Any]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_models.py -v`
Expected: All 9 tests PASS

- [ ] **Step 5: Commit**

```bash
git add models.py tests/test_models.py
git commit -m "feat: add Pydantic models for schema, responses, and output"
```

---

### Task 3: Comparator — compare_values

**Files:**
- Create: `ensemble/comparator.py`
- Create: `ensemble/tests/test_comparator.py`

- [ ] **Step 1: Write failing tests for compare_values**

```python
import pytest
from comparator import compare_values


class TestCompareStrings:
    def test_exact_match(self):
        assert compare_values("Müller GmbH", "Müller GmbH", "string") is True

    def test_case_insensitive(self):
        assert compare_values("müller gmbh", "Müller GmbH", "string") is True

    def test_minor_typo(self):
        # "Muller GmbH" vs "Müller GmbH" — Levenshtein similarity > 90%
        assert compare_values("Muller GmbH", "Müller GmbH", "string") is True

    def test_different_strings(self):
        assert compare_values("Schmidt AG", "Müller GmbH", "string") is False


class TestCompareNumbers:
    def test_exact_match(self):
        assert compare_values(50000, 50000, "number") is True

    def test_within_tolerance(self):
        # 50500 vs 50000 = 1% difference, within ±2%
        assert compare_values(50500, 50000, "number") is True

    def test_outside_tolerance(self):
        # 55000 vs 50000 = 10% difference
        assert compare_values(55000, 50000, "number") is False

    def test_zero_values(self):
        assert compare_values(0, 0, "number") is True

    def test_zero_vs_nonzero(self):
        assert compare_values(0, 100, "number") is False


class TestCompareDates:
    def test_exact_match(self):
        assert compare_values("2025-01-15", "2025-01-15", "date") is True

    def test_different_format(self):
        assert compare_values("15.01.2025", "2025-01-15", "date") is True

    def test_different_dates(self):
        assert compare_values("2025-01-15", "2025-01-16", "date") is False


class TestCompareArrays:
    def test_exact_match(self):
        assert compare_values(
            ["Müller GmbH", "Schmidt AG"],
            ["Müller GmbH", "Schmidt AG"],
            "array",
        ) is True

    def test_different_order(self):
        assert compare_values(
            ["Schmidt AG", "Müller GmbH"],
            ["Müller GmbH", "Schmidt AG"],
            "array",
        ) is True

    def test_partial_overlap_below_threshold(self):
        # 2/3 = 67% intersection, below 90%
        assert compare_values(
            ["Müller GmbH", "Schmidt AG"],
            ["Müller GmbH", "Schmidt AG", "Weber KG"],
            "array",
        ) is False

    def test_empty_arrays(self):
        assert compare_values([], [], "array") is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_comparator.py::TestCompareStrings -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement compare_values**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_comparator.py -v`
Expected: All 13 tests PASS

- [ ] **Step 5: Commit**

```bash
git add comparator.py tests/test_comparator.py
git commit -m "feat: add compare_values with fuzzy matching for all field types"
```

---

### Task 4: Comparator — majority_vote

**Files:**
- Modify: `ensemble/comparator.py`
- Modify: `ensemble/tests/test_comparator.py`

- [ ] **Step 1: Write failing tests for majority_vote**

Append to `tests/test_comparator.py`:

```python
from comparator import majority_vote
from models import ModelFieldResult, Vote


class TestMajorityVote:
    def test_unanimous_string(self):
        votes = {
            "model-a": ModelFieldResult(value="Müller GmbH", quote="q1"),
            "model-b": ModelFieldResult(value="Müller GmbH", quote="q2"),
            "model-c": ModelFieldResult(value="Müller GmbH", quote="q3"),
        }
        result = majority_vote(votes, "string")
        assert result.value == "Müller GmbH"
        assert result.confidence == "high"
        assert result.agreement == "3/3"

    def test_majority_with_one_dissent(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=50000, quote="q5"),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "high"
        assert result.agreement == "4/5"

    def test_medium_confidence(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=60000, quote="q5"),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "medium"
        assert result.agreement == "3/5"

    def test_low_confidence(self):
        votes = {
            "a": ModelFieldResult(value="A Corp", quote="q1"),
            "b": ModelFieldResult(value="B Corp", quote="q2"),
            "c": ModelFieldResult(value="C Corp", quote="q3"),
            "d": ModelFieldResult(value="D Corp", quote="q4"),
            "e": ModelFieldResult(value="E Corp", quote="q5"),
        }
        result = majority_vote(votes, "string")
        assert result.confidence == "low"

    def test_null_abstention(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=None, quote=None),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "high"
        assert result.agreement == "3/4"

    def test_all_null(self):
        votes = {
            "a": ModelFieldResult(value=None, quote=None),
            "b": ModelFieldResult(value=None, quote=None),
        }
        result = majority_vote(votes, "string")
        assert result.value is None
        assert result.confidence == "low"
        assert result.agreement == "0/0"

    def test_votes_preserved_in_output(self):
        votes = {
            "a": ModelFieldResult(value="Test", quote="quote-a"),
            "b": ModelFieldResult(value="Test", quote="quote-b"),
        }
        result = majority_vote(votes, "string")
        assert "a" in result.votes
        assert result.votes["a"].quote == "quote-a"
```

- [ ] **Step 2: Run tests to verify new tests fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_comparator.py::TestMajorityVote -v`
Expected: FAIL — `ImportError: cannot import name 'majority_vote'`

- [ ] **Step 3: Implement majority_vote**

Add to `comparator.py`:

```python
from models import ModelFieldResult, Vote, FieldResult


def majority_vote(
    votes: dict[str, ModelFieldResult], field_type: str
) -> FieldResult:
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

    # Complete-linkage clustering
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

    # Calculate confidence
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
```

- [ ] **Step 4: Run all comparator tests**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_comparator.py -v`
Expected: All 20 tests PASS

- [ ] **Step 5: Commit**

```bash
git add comparator.py tests/test_comparator.py
git commit -m "feat: add majority_vote with complete-linkage clustering"
```

---

### Task 5: Prompt Builder

**Files:**
- Create: `ensemble/prompt.py`
- Create: `ensemble/tests/test_prompt.py`

- [ ] **Step 1: Write failing tests for prompt generation**

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_prompt.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement prompt.py**

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_prompt.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add prompt.py tests/test_prompt.py
git commit -m "feat: add dynamic prompt builder from schema"
```

---

### Task 6: LLM Clients — Base + Retry Logic

**Files:**
- Create: `ensemble/llm_clients.py`
- Create: `ensemble/tests/test_llm_clients.py`

- [ ] **Step 1: Write failing tests for retry logic**

```python
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from models import ExtractionSchema, FieldDefinition, ModelFieldResult, ModelResponse

SAMPLE_SCHEMA = ExtractionSchema(
    fields=[FieldDefinition(name="name", type="string", description="Name")]
)


class TestRetryLogic:
    @pytest.mark.asyncio
    async def test_success_on_first_try(self):
        from llm_clients import AnthropicClient

        client = AnthropicClient(model_id="claude-sonnet-4-6", name="test")
        mock_response = ModelResponse(
            model_name="test",
            fields={"name": ModelFieldResult(value="Test", quote="q")},
            time_ms=100,
            tokens_in=10,
            tokens_out=5,
            cost_usd=0.001,
        )
        client._call_api = AsyncMock(return_value=mock_response)
        result = await client.extract("some text", SAMPLE_SCHEMA)
        assert result.fields["name"].value == "Test"
        assert client._call_api.call_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_failure_then_success(self):
        from llm_clients import AnthropicClient

        client = AnthropicClient(model_id="claude-sonnet-4-6", name="test")
        mock_response = ModelResponse(
            model_name="test",
            fields={"name": ModelFieldResult(value="Test", quote="q")},
            time_ms=100,
            tokens_in=10,
            tokens_out=5,
            cost_usd=0.001,
        )
        client._call_api = AsyncMock(
            side_effect=[TimeoutError("timeout"), mock_response]
        )
        result = await client.extract("some text", SAMPLE_SCHEMA)
        assert result.fields["name"].value == "Test"
        assert client._call_api.call_count == 2

    @pytest.mark.asyncio
    async def test_all_retries_exhausted(self):
        from llm_clients import AnthropicClient

        client = AnthropicClient(model_id="claude-sonnet-4-6", name="test")
        client._call_api = AsyncMock(side_effect=TimeoutError("timeout"))
        with pytest.raises(Exception, match="failed after 3 attempts"):
            await client.extract("some text", SAMPLE_SCHEMA)
        assert client._call_api.call_count == 3

    @pytest.mark.asyncio
    async def test_no_retry_on_auth_error(self):
        from llm_clients import AnthropicClient, AuthenticationError

        client = AnthropicClient(model_id="claude-sonnet-4-6", name="test")
        client._call_api = AsyncMock(side_effect=AuthenticationError("bad key"))
        with pytest.raises(AuthenticationError):
            await client.extract("some text", SAMPLE_SCHEMA)
        assert client._call_api.call_count == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_llm_clients.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement llm_clients.py — base class + retry + error types**

```python
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from abc import ABC, abstractmethod

from config import RETRY_ATTEMPTS, RETRY_BACKOFF_BASE
from models import ExtractionSchema, ModelFieldResult, ModelResponse
from prompt import build_prompt

logger = logging.getLogger(__name__)


class AuthenticationError(Exception):
    pass


class ModelError(Exception):
    pass


class BaseLLMClient(ABC):
    def __init__(self, model_id: str, name: str, cost_input: float = 0, cost_output: float = 0):
        self.model_id = model_id
        self.name = name
        self.cost_input = cost_input
        self.cost_output = cost_output

    async def extract(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        last_error = None
        for attempt in range(1, RETRY_ATTEMPTS + 1):
            try:
                return await self._call_api(text, schema)
            except AuthenticationError:
                raise
            except Exception as e:
                last_error = e
                if attempt < RETRY_ATTEMPTS:
                    wait = RETRY_BACKOFF_BASE * (2 ** (attempt - 1))
                    logger.warning(
                        f"{self.name}: attempt {attempt} failed ({e}), retrying in {wait}s"
                    )
                    await asyncio.sleep(wait)
        raise ModelError(f"{self.name} failed after {RETRY_ATTEMPTS} attempts: {last_error}")

    @abstractmethod
    async def _call_api(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        ...

    def _calculate_cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in / 1_000_000 * self.cost_input) + (
            tokens_out / 1_000_000 * self.cost_output
        )

    def _parse_response(self, raw_json: dict, schema: ExtractionSchema, time_ms: int, tokens_in: int, tokens_out: int) -> ModelResponse:
        fields = {}
        for field_def in schema.fields:
            raw_field = raw_json.get(field_def.name)
            if raw_field is None or not isinstance(raw_field, dict):
                fields[field_def.name] = ModelFieldResult(value=None, quote=None)
            else:
                fields[field_def.name] = ModelFieldResult(
                    value=raw_field.get("value"),
                    quote=raw_field.get("quote"),
                )
        return ModelResponse(
            model_name=self.name,
            fields=fields,
            time_ms=time_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=self._calculate_cost(tokens_in, tokens_out),
        )


class AnthropicClient(BaseLLMClient):
    async def _call_api(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        prompt_text = build_prompt(schema)
        start = time.monotonic()
        response = await client.messages.create(
            model=self.model_id,
            max_tokens=4096,
            messages=[
                {"role": "user", "content": f"{prompt_text}\n\nText:\n{text}"}
            ],
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        raw_text = response.content[0].text
        try:
            raw_json = json.loads(raw_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON from {self.name}: {e}")
        return self._parse_response(
            raw_json,
            schema,
            elapsed_ms,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )


class GeminiClient(BaseLLMClient):
    async def _call_api(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        from google import genai

        client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
        prompt_text = build_prompt(schema)
        start = time.monotonic()
        response = await client.aio.models.generate_content(
            model=self.model_id,
            contents=f"{prompt_text}\n\nText:\n{text}",
            config=genai.types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        raw_text = response.text
        try:
            raw_json = json.loads(raw_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON from {self.name}: {e}")
        tokens_in = response.usage_metadata.prompt_token_count or 0
        tokens_out = response.usage_metadata.candidates_token_count or 0
        return self._parse_response(
            raw_json, schema, elapsed_ms, tokens_in, tokens_out
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_llm_clients.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add llm_clients.py prompt.py tests/test_llm_clients.py
git commit -m "feat: add LLM clients with retry logic for Anthropic and Gemini"
```

---

### Task 7: Orchestrator — ensemble.py core

**Files:**
- Create: `ensemble/ensemble.py`
- Create: `ensemble/tests/test_ensemble.py`

- [ ] **Step 1: Write failing tests for orchestrator**

```python
import pytest
from unittest.mock import AsyncMock, patch
from models import (
    ExtractionSchema,
    FieldDefinition,
    ModelFieldResult,
    ModelResponse,
)


SAMPLE_SCHEMA = ExtractionSchema(
    fields=[
        FieldDefinition(name="firmenname", type="string", description="Name"),
        FieldDefinition(name="betrag", type="number", description="Betrag"),
    ]
)


def make_response(model_name: str, firmenname: str, betrag: float | None) -> ModelResponse:
    return ModelResponse(
        model_name=model_name,
        fields={
            "firmenname": ModelFieldResult(value=firmenname, quote=f"quote-{model_name}"),
            "betrag": ModelFieldResult(value=betrag, quote=f"betrag-{model_name}" if betrag else None),
        },
        time_ms=100,
        tokens_in=500,
        tokens_out=50,
        cost_usd=0.001,
    )


class TestEnsembleExtract:
    @pytest.mark.asyncio
    async def test_unanimous_result(self):
        from ensemble import extract

        mock_clients = []
        for name in ["model-a", "model-b", "model-c"]:
            client = AsyncMock()
            client.name = name
            client.extract.return_value = make_response(name, "Müller GmbH", 50000)
            mock_clients.append(client)

        with patch("ensemble._build_clients", return_value=mock_clients):
            result = await extract("text", SAMPLE_SCHEMA)

        assert result.result["firmenname"].value == "Müller GmbH"
        assert result.result["firmenname"].confidence == "high"
        assert result.result["betrag"].value == 50000
        assert len(result.meta.models_used) == 3

    @pytest.mark.asyncio
    async def test_model_failure_raises_ensemble_error(self):
        from ensemble import extract
        from llm_clients import ModelError

        client_ok = AsyncMock()
        client_ok.name = "model-a"
        client_ok.extract.return_value = make_response("model-a", "Test", 100)

        client_fail = AsyncMock()
        client_fail.name = "model-b"
        client_fail.extract.side_effect = ModelError("model-b failed after 3 attempts")

        with patch("ensemble._build_clients", return_value=[client_ok, client_fail]):
            with pytest.raises(Exception, match="model-b"):
                await extract("text", SAMPLE_SCHEMA)

    @pytest.mark.asyncio
    async def test_meta_cost_aggregation(self):
        from ensemble import extract

        mock_clients = []
        for i, name in enumerate(["m1", "m2"]):
            client = AsyncMock()
            client.name = name
            resp = make_response(name, "Test", 100)
            resp.cost_usd = 0.001 * (i + 1)
            client.extract.return_value = resp
            mock_clients.append(client)

        with patch("ensemble._build_clients", return_value=mock_clients):
            result = await extract("text", SAMPLE_SCHEMA)

        assert result.meta.total_cost_usd == pytest.approx(0.003)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_ensemble.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement ensemble.py core (extract function)**

```python
from __future__ import annotations

import asyncio
import logging
import time

from comparator import majority_vote
from config import get_enabled_models
from llm_clients import AnthropicClient, GeminiClient, BaseLLMClient, ModelError
from models import (
    EnsembleResult,
    ExtractionSchema,
    FieldResult,
    Meta,
    ModelResponse,
    ModelStats,
)

logger = logging.getLogger(__name__)


class EnsembleError(Exception):
    pass


def _build_clients(disabled: list[str] | None = None) -> list[BaseLLMClient]:
    clients = []
    for model_cfg in get_enabled_models(disabled):
        if model_cfg["provider"] == "anthropic":
            cls = AnthropicClient
        else:
            cls = GeminiClient
        clients.append(
            cls(
                model_id=model_cfg["model_id"],
                name=model_cfg["name"],
                cost_input=model_cfg["cost_input"],
                cost_output=model_cfg["cost_output"],
            )
        )
    return clients


async def extract(
    text: str,
    schema: ExtractionSchema,
    disabled_models: list[str] | None = None,
) -> EnsembleResult:
    clients = _build_clients(disabled_models)
    if not clients:
        raise EnsembleError("No models enabled")

    logger.info(f"Running ensemble with {len(clients)} models: {[c.name for c in clients]}")
    start = time.monotonic()

    tasks = [client.extract(text, schema) for client in clients]
    results: list[ModelResponse | BaseException] = await asyncio.gather(
        *tasks, return_exceptions=True
    )

    # Check for failures
    errors = []
    responses: list[ModelResponse] = []
    for r in results:
        if isinstance(r, BaseException):
            errors.append(r)
        else:
            responses.append(r)

    if errors:
        failed = [str(e) for e in errors]
        raise EnsembleError(f"Model(s) failed: {'; '.join(failed)}")

    total_ms = int((time.monotonic() - start) * 1000)

    # Build per-field votes and run majority_vote
    field_results: dict[str, FieldResult] = {}
    for field_def in schema.fields:
        votes = {r.model_name: r.fields[field_def.name] for r in responses}
        field_results[field_def.name] = majority_vote(votes, field_def.type)

    # Build meta
    per_model = {
        r.model_name: ModelStats(
            time_ms=r.time_ms,
            cost_usd=r.cost_usd,
            tokens_in=r.tokens_in,
            tokens_out=r.tokens_out,
        )
        for r in responses
    }
    total_cost = sum(r.cost_usd for r in responses)

    # Build raw_responses
    raw = {
        r.model_name: {
            fname: {"value": fres.value, "quote": fres.quote}
            for fname, fres in r.fields.items()
        }
        for r in responses
    }

    return EnsembleResult(
        result=field_results,
        meta=Meta(
            models_used=[r.model_name for r in responses],
            total_time_ms=total_ms,
            total_cost_usd=total_cost,
            per_model_stats=per_model,
        ),
        raw_responses=raw,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_ensemble.py -v`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add ensemble.py tests/test_ensemble.py
git commit -m "feat: add ensemble orchestrator with parallel execution and voting"
```

---

### Task 8: CLI Interface

**Files:**
- Modify: `ensemble/ensemble.py`

- [ ] **Step 1: Write failing test for CLI**

Append to `tests/test_ensemble.py`:

```python
import json
import tempfile
import subprocess


class TestCLI:
    def test_cli_missing_args(self):
        result = subprocess.run(
            ["python", "ensemble.py"],
            capture_output=True,
            text=True,
            cwd="/Users/gerorawert/Documents/Github/ensemble",
        )
        assert result.returncode != 0

    def test_cli_help(self):
        result = subprocess.run(
            ["python", "ensemble.py", "--help"],
            capture_output=True,
            text=True,
            cwd="/Users/gerorawert/Documents/Github/ensemble",
        )
        assert result.returncode == 0
        assert "--input" in result.stdout
        assert "--schema" in result.stdout
        assert "--output" in result.stdout
        assert "--disable-model" in result.stdout
        assert "--verbose" in result.stdout
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_ensemble.py::TestCLI -v`
Expected: FAIL — ensemble.py has no CLI yet

- [ ] **Step 3: Add CLI to ensemble.py**

Append to `ensemble.py`:

```python
import argparse
import json
import sys


def main():
    parser = argparse.ArgumentParser(
        description="LLM Ensemble for Information Extraction"
    )
    parser.add_argument("--input", required=True, help="Path to input text file")
    parser.add_argument("--schema", required=True, help="Path to schema JSON file")
    parser.add_argument("--output", help="Path to output JSON file (default: stdout)")
    parser.add_argument(
        "--disable-model",
        action="append",
        default=[],
        help="Model name to disable (can be repeated)",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    with open(args.input) as f:
        text = f.read()

    with open(args.schema) as f:
        schema_data = json.load(f)

    schema = ExtractionSchema(**schema_data)

    result = asyncio.run(extract(text, schema, disabled_models=args.disable_model))

    output_json = result.model_dump_json(indent=2)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output_json)
        logger.info(f"Result written to {args.output}")
    else:
        print(output_json)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run CLI tests to verify they pass**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest tests/test_ensemble.py::TestCLI -v`
Expected: All 2 tests PASS

- [ ] **Step 5: Run full test suite**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python -m pytest -v`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add ensemble.py tests/test_ensemble.py
git commit -m "feat: add CLI interface with argparse"
```

---

### Task 9: End-to-End Smoke Test mit Beispieldaten

**Files:**
- Create: `ensemble/examples/sample_text.txt`
- Create: `ensemble/examples/sample_schema.json`

- [ ] **Step 1: Create sample text file**

```text
Servicevertrag

Zwischen der Müller GmbH, Industriestraße 42, 80331 München (nachfolgend "Auftraggeber")
und der TechService AG, Berliner Allee 15, 10115 Berlin (nachfolgend "Auftragnehmer")
wird folgender Vertrag geschlossen.

Vertragsdatum: 15. März 2025
Vertragswert: Der Gesamtbetrag beläuft sich auf 50.000 Euro netto.
Laufzeit: 24 Monate ab Vertragsunterzeichnung.

Die Vertragsparteien sind: Müller GmbH, TechService AG.
```

- [ ] **Step 2: Create sample schema**

```json
{
  "fields": [
    {"name": "firmenname", "type": "string", "description": "Name des Auftraggebers"},
    {"name": "datum", "type": "date", "description": "Vertragsdatum"},
    {"name": "betrag", "type": "number", "description": "Vertragswert in Euro"},
    {"name": "laufzeit", "type": "string", "description": "Vertragslaufzeit"},
    {"name": "vertragsparteien", "type": "array", "description": "Liste aller Vertragsparteien"}
  ]
}
```

- [ ] **Step 3: Run end-to-end (requires API keys)**

Run: `cd /Users/gerorawert/Documents/Github/ensemble && python ensemble.py --input examples/sample_text.txt --schema examples/sample_schema.json --verbose`

Verify output contains:
- `"firmenname"` with value and confidence
- `"betrag"` with value ~50000
- `"vertragsparteien"` as array
- `"meta"` with all 5 models listed
- Each vote has a `"quote"` field

- [ ] **Step 4: Commit examples**

```bash
git add examples/
git commit -m "feat: add sample data for end-to-end testing"
```
