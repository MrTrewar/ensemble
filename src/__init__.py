from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time

from comparator import majority_vote
from config import get_enabled_models
from llm_clients import AnthropicClient, GeminiClient, BaseLLMClient
from models import (
    EnsembleResult,
    ExtractionSchema,
    FieldResult,
    LangExtractItem,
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


async def _run_langextract(text: str, schema: ExtractionSchema) -> list[LangExtractItem] | None:
    try:
        import langextract as lx
        description = (
            "Extract the following fields from the text. "
            "Use the exact field name as extraction_class for each found value:\n"
            + "\n".join(f"- {f.name}: {f.description}" for f in schema.fields)
        )
        # Build LangExtract examples from schema if provided, else use minimal fallback
        if schema.examples:
            lx_examples = [
                lx.data.ExampleData(
                    text=ex.text,
                    extractions=[
                        lx.data.Extraction(
                            extraction_class=e.extraction_class,
                            extraction_text=e.extraction_text,
                        )
                        for e in ex.extractions
                    ],
                )
                for ex in schema.examples
            ]
        else:
            # Build one synthetic example covering all schema fields
            parts, extractions = [], []
            for f in schema.fields:
                placeholder = f"{f.name}_value"
                parts.append(f"The {f.name} is {placeholder}.")
                extractions.append(lx.data.Extraction(
                    extraction_class=f.name,
                    extraction_text=placeholder,
                ))
            lx_examples = [lx.data.ExampleData(
                text=" ".join(parts),
                extractions=extractions,
            )]
        import os
        # Disable schema constraints for large schemas (Gemini 400 limit)
        use_constraints = len(schema.fields) <= 20
        ann = await asyncio.to_thread(
            lx.extract,
            text_or_documents=text,
            model_id="gemini-2.5-flash",
            prompt_description=description,
            examples=lx_examples,
            api_key=os.environ.get("GOOGLE_API_KEY"),
            use_schema_constraints=use_constraints,
        )
        items = []
        for e in ann.extractions:
            if not isinstance(e.extraction_text, (str, int, float)):
                continue
            ci = e.char_interval
            items.append(LangExtractItem(
                extraction_class=e.extraction_class,
                extraction_text=str(e.extraction_text),
                char_start=ci.start_pos if ci else None,
                char_end=ci.end_pos if ci else None,
            ))
        return items
    except Exception as exc:
        logger.warning(f"LangExtract failed (non-fatal): {exc}")
        return None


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
    langextract_task = asyncio.create_task(_run_langextract(text, schema))

    results: list[ModelResponse | BaseException] = await asyncio.gather(
        *tasks, return_exceptions=True
    )
    langextract_items = await langextract_task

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
        source_text=text,
        langextract=langextract_items,
    )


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
        dest="disable_model",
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
