"""Integration test against Ollama Cloud (Kimi K2.6).

Skipped unless ``OLLAMA_RUN_INTEGRATION=1`` is set.

Run with:

    OLLAMA_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_ollama_live.py -v

``OLLAMA_API_KEY`` must be configured (via .env or the environment).
The test sends a small deterministic prompt and verifies a non-empty
response.
"""
import os

import pytest

from app.core.config import get_settings
from app.services.llm.ollama_provider import OllamaProvider

RUN_INTEGRATION = os.getenv("OLLAMA_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set OLLAMA_RUN_INTEGRATION=1 to run Ollama integration tests",
)


@pytest.fixture(scope="module")
def provider():
    settings = get_settings()
    return OllamaProvider.from_settings(settings)


@pytest.mark.asyncio(loop_scope="module")
async def test_basic_chat_returns_response(provider):
    response = await provider.chat(
        [{"role": "user", "content": "Reply with exactly: OK"}],
    )
    assert isinstance(response, str)
    assert len(response) > 0


@pytest.mark.asyncio(loop_scope="module")
async def test_chat_raw_has_metadata(provider):
    response = await provider.chat_raw(
        [{"role": "user", "content": "Say hello in one word."}],
    )
    assert "content" in response
    assert len(response["content"]) > 0
    assert "model" in response
    assert response["done"] is True


@pytest.mark.asyncio(loop_scope="module")
async def test_model_matches_config(provider):
    assert provider.get_model() == get_settings().ollama_model
