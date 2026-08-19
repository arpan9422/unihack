"""Centralized LLM service layer for the AI backend.

All LLM access MUST go through this module. Never instantiate
provider clients directly — future agents should import
``get_llm_service`` from here.

Currently supported providers:

- ``ollama`` — Ollama Cloud (Kimi K2.6 default)
"""
from app.services.llm.base import LLMService  # noqa: F401 — public API
from app.services.llm.ollama_provider import OllamaProvider  # noqa: F401

_service: LLMService | None = None


def get_llm_service() -> LLMService:
    """Return the lazily created LLM service singleton.

    The provider is determined by the ``LLM_PROVIDER`` environment
    variable (default ``ollama``).
    """
    global _service
    if _service is None:
        from app.core.config import get_settings

        settings = get_settings()
        if settings.llm_provider == "ollama":
            _service = OllamaProvider.from_settings(settings)
        else:
            raise ValueError(f"Unknown LLM provider: {settings.llm_provider!r}")
    return _service
