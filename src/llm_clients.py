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

    def _parse_response(
        self,
        raw_json: object,
        schema: ExtractionSchema,
        time_ms: int,
        tokens_in: int,
        tokens_out: int,
    ) -> ModelResponse:
        if isinstance(raw_json, list):
            if raw_json and isinstance(raw_json[0], dict):
                raw_json = raw_json[0]
            else:
                raise ValueError(f"Expected JSON object from {self.name}, got empty list")
        if not isinstance(raw_json, dict):
            raise ValueError(f"Expected JSON object from {self.name}, got {type(raw_json).__name__}")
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
    def __init__(self, model_id: str, name: str, cost_input: float = 0, cost_output: float = 0):
        super().__init__(model_id, name, cost_input, cost_output)
        self._client = None  # lazy init

    async def _get_client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        return self._client

    async def _call_api(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        client = await self._get_client()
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
        text_blocks = [block for block in response.content if block.type == "text"]
        if not text_blocks:
            raise ValueError(f"No text block in response from {self.name}")
        raw_text = text_blocks[0].text.strip()
        # Strip markdown code fences if Claude wrapped the JSON
        if raw_text.startswith("```"):
            lines = raw_text.splitlines()
            raw_text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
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
    def __init__(self, model_id: str, name: str, cost_input: float = 0, cost_output: float = 0):
        super().__init__(model_id, name, cost_input, cost_output)
        self._client = None  # lazy init

    async def _get_client(self):
        if self._client is None:
            from google import genai
            self._genai = genai
            self._client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))
        return self._client

    async def _call_api(self, text: str, schema: ExtractionSchema) -> ModelResponse:
        client = await self._get_client()
        prompt_text = build_prompt(schema)
        start = time.monotonic()
        response = await client.aio.models.generate_content(
            model=self.model_id,
            contents=f"{prompt_text}\n\nText:\n{text}",
            config=self._genai.types.GenerateContentConfig(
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
