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
