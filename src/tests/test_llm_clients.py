import pytest
from unittest.mock import AsyncMock, patch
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
        with patch("llm_clients.asyncio.sleep", new_callable=AsyncMock):
            result = await client.extract("some text", SAMPLE_SCHEMA)
        assert result.fields["name"].value == "Test"
        assert client._call_api.call_count == 2

    @pytest.mark.asyncio
    async def test_all_retries_exhausted(self):
        from llm_clients import AnthropicClient, AuthenticationError, ModelError

        client = AnthropicClient(model_id="claude-sonnet-4-6", name="test")
        client._call_api = AsyncMock(side_effect=TimeoutError("timeout"))
        with patch("llm_clients.asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(ModelError, match="failed after 3 attempts"):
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

    @pytest.mark.asyncio
    async def test_retry_on_value_error(self):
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
            side_effect=[ValueError("bad json"), mock_response]
        )
        with patch("llm_clients.asyncio.sleep", new_callable=AsyncMock):
            result = await client.extract("some text", SAMPLE_SCHEMA)
        assert result.fields["name"].value == "Test"
        assert client._call_api.call_count == 2
