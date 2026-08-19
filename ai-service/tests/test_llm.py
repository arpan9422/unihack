"""Unit tests for LLM configuration, provider, generation, structured output, and tool calling.

All tests use mocked Ollama responses — no live API calls.
"""
import json
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from app.core.config import LLMConfigurationError, Settings
from app.services.llm.base import LLMService
from app.services.llm.ollama_provider import OllamaProvider


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def test_llm_config_defaults():
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "ollama"
    assert settings.ollama_base_url == "https://ollama.com"
    assert settings.ollama_model == "kimi-k2.6"
    assert settings.llm_timeout == 60


def test_llm_config_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_API_KEY", "test-key-123")
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://custom.ollama.com")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3")
    monkeypatch.setenv("LLM_TIMEOUT", "30")
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "ollama"
    assert settings.ollama_api_key == "test-key-123"
    assert settings.ollama_base_url == "https://custom.ollama.com"
    assert settings.ollama_model == "llama3"
    assert settings.llm_timeout == 30


def test_ollama_config_property():
    settings = Settings(
        _env_file=None,
        ollama_api_key="my-key",
        ollama_base_url="https://my-host.com",
        ollama_model="mistral",
        llm_timeout=45,
    )
    config = settings.ollama_config
    assert config["api_key"] == "my-key"
    assert config["base_url"] == "https://my-host.com"
    assert config["model"] == "mistral"
    assert config["timeout"] == 45


def test_missing_api_key_raises_error():
    settings = Settings(_env_file=None, ollama_api_key="")
    with pytest.raises(LLMConfigurationError, match="OLLAMA_API_KEY"):
        settings.ollama_config


def test_api_key_stripped():
    settings = Settings(_env_file=None, ollama_api_key="  key-123  ")
    config = settings.ollama_config
    assert config["api_key"] == "key-123"


# ---------------------------------------------------------------------------
# Provider initialization
# ---------------------------------------------------------------------------

def test_provider_from_settings():
    settings = Settings(
        _env_file=None,
        ollama_api_key="key-abc",
        ollama_base_url="https://host.com",
        ollama_model="qwen",
        llm_timeout=20,
    )
    provider = OllamaProvider.from_settings(settings)
    assert provider.get_model() == "qwen"


def test_provider_direct_init():
    provider = OllamaProvider(
        api_key="key-123",
        base_url="https://my-host.com",
        model="mistral",
        timeout=30,
    )
    assert provider.get_model() == "mistral"


# ---------------------------------------------------------------------------
# Basic generation
# ---------------------------------------------------------------------------

class FakeMessage:
    def __init__(self, content="Hello from model"):
        self.content = content
        self.tool_calls = None


class FakeResponse:
    def __init__(self, content="Hello from model"):
        self.message = FakeMessage(content)
        self.model = "kimi-k2.6"
        self.done = True
        self.prompt_eval_count = 10
        self.eval_count = 20


@pytest.mark.asyncio
async def test_chat_returns_content():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeResponse("Hi there"))

    result = await provider.chat([{"role": "user", "content": "Hello"}])
    assert result == "Hi there"
    provider._client.chat.assert_called_once()


@pytest.mark.asyncio
async def test_chat_raw_returns_full_dict():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeResponse("Response text"))

    result = await provider.chat_raw([{"role": "user", "content": "Hi"}])
    assert result["content"] == "Response text"
    assert result["model"] == "kimi-k2.6"
    assert result["done"] is True
    assert result["usage"]["prompt_tokens"] == 10
    assert result["usage"]["completion_tokens"] == 20


@pytest.mark.asyncio
async def test_chat_passes_model_override():
    provider = OllamaProvider(api_key="key-123", model="default-model")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeResponse("ok"))

    await provider.chat([{"role": "user", "content": "Hi"}], model="override-model")
    call_kwargs = provider._client.chat.call_args
    assert call_kwargs.kwargs["model"] == "override-model"


@pytest.mark.asyncio
async def test_chat_passes_tools():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeResponse("ok"))

    tools = [{"type": "function", "function": {"name": "get_weather"}}]
    await provider.chat([{"role": "user", "content": "Hi"}], tools=tools)
    call_kwargs = provider._client.chat.call_args
    assert call_kwargs.kwargs["tools"] == tools


# ---------------------------------------------------------------------------
# Structured output
# ---------------------------------------------------------------------------

class SampleOutput(BaseModel):
    name: str
    count: int
    active: bool


@pytest.mark.asyncio
async def test_structured_output_valid_json():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    json_response = json.dumps({"name": "test", "count": 5, "active": True})
    provider._client.chat = AsyncMock(return_value=FakeResponse(json_response))

    result = await provider.structured_output(
        [{"role": "user", "content": "Give me data"}],
        SampleOutput,
    )
    assert isinstance(result, SampleOutput)
    assert result.name == "test"
    assert result.count == 5
    assert result.active is True


@pytest.mark.asyncio
async def test_structured_output_strips_markdown_fences():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    fenced = '```json\n{"name": "x", "count": 1, "active": false}\n```'
    provider._client.chat = AsyncMock(return_value=FakeResponse(fenced))

    result = await provider.structured_output(
        [{"role": "user", "content": "Data"}],
        SampleOutput,
    )
    assert result.name == "x"
    assert result.active is False


@pytest.mark.asyncio
async def test_structured_output_invalid_json():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeResponse("not json at all"))

    with pytest.raises(ValueError, match="invalid JSON"):
        await provider.structured_output(
            [{"role": "user", "content": "Bad data"}],
            SampleOutput,
        )


@pytest.mark.asyncio
async def test_structured_output_schema_mismatch():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    # Missing required fields
    json_response = json.dumps({"name": "only-name"})
    provider._client.chat = AsyncMock(return_value=FakeResponse(json_response))

    with pytest.raises(ValueError, match="does not match schema"):
        await provider.structured_output(
            [{"role": "user", "content": "Partial"}],
            SampleOutput,
        )


# ---------------------------------------------------------------------------
# Tool calling
# ---------------------------------------------------------------------------

class FakeToolCallFunction:
    def __init__(self, name="get_weather", arguments={"city": "NYC"}):
        self.name = name
        self.arguments = arguments


class FakeToolCall:
    def __init__(self, name="get_weather", arguments={"city": "NYC"}):
        self.function = FakeToolCallFunction(name, arguments)


class FakeToolResponse:
    def __init__(self):
        self.message = MagicMock()
        self.message.content = None
        self.message.tool_calls = [FakeToolCall()]
        self.model = "kimi-k2.6"
        self.done = True
        self.prompt_eval_count = 5
        self.eval_count = 10


@pytest.mark.asyncio
async def test_tool_calls_in_response():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(return_value=FakeToolResponse())

    result = await provider.chat_raw([{"role": "user", "content": "Weather?"}])
    assert len(result["tool_calls"]) == 1
    assert result["tool_calls"][0]["function"]["name"] == "get_weather"
    assert result["tool_calls"][0]["function"]["arguments"] == {"city": "NYC"}


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chat_api_error():
    import ollama as ollama_lib

    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(
        side_effect=ollama_lib.ResponseError("model not found", status_code=404)
    )

    with pytest.raises(RuntimeError, match="Ollama API error"):
        await provider.chat([{"role": "user", "content": "Hi"}])


@pytest.mark.asyncio
async def test_chat_connection_error():
    provider = OllamaProvider(api_key="key-123")
    provider._client = MagicMock()
    provider._client.chat = AsyncMock(
        side_effect=ConnectionError("Connection refused")
    )

    with pytest.raises(RuntimeError, match="Ollama request failed"):
        await provider.chat([{"role": "user", "content": "Hi"}])


# ---------------------------------------------------------------------------
# LLMService interface
# ---------------------------------------------------------------------------

def test_provider_implements_interface():
    assert issubclass(OllamaProvider, LLMService)


def test_get_service_singleton():
    import app.services.llm as llm_mod
    from app.services.llm import get_llm_service

    llm_mod._service = None
    try:
        settings = Settings(_env_file=None, ollama_api_key="key-123")
        with patch("app.core.config.get_settings", return_value=settings):
            svc = get_llm_service()
            assert isinstance(svc, OllamaProvider)
            # Same instance returned on second call
            assert get_llm_service() is svc
    finally:
        llm_mod._service = None
