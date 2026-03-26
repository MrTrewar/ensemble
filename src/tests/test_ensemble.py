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
        from ensemble import extract, EnsembleError
        from llm_clients import ModelError

        client_ok = AsyncMock()
        client_ok.name = "model-a"
        client_ok.extract.return_value = make_response("model-a", "Test", 100)

        client_fail = AsyncMock()
        client_fail.name = "model-b"
        client_fail.extract.side_effect = ModelError("model-b failed after 3 attempts")

        with patch("ensemble._build_clients", return_value=[client_ok, client_fail]):
            with pytest.raises(EnsembleError, match="model-b"):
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


import json
import subprocess


class TestCLI:
    def test_cli_missing_args(self):
        result = subprocess.run(
            ["python", "__init__.py"],
            capture_output=True,
            text=True,
            cwd="/Users/gerorawert/Documents/Github/ensemble",
        )
        assert result.returncode != 0

    def test_cli_help(self):
        result = subprocess.run(
            ["python", "__init__.py", "--help"],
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
