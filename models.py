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
