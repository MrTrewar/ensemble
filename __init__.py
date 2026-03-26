from __future__ import annotations

import asyncio
import logging
import time

from comparator import majority_vote
from config import get_enabled_models
from llm_clients import AnthropicClient, GeminiClient, BaseLLMClient
from models import (
    EnsembleResult,
    ExtractionSchema,
    FieldResult,
    Meta,
    ModelFieldResult,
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
        _null = ModelFieldResult(value=None, quote=None)
        votes = {r.model_name: r.fields.get(field_def.name, _null) for r in responses}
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
