"""Centralized LLM service layer for the AI backend.

All LLM access MUST go through this module. Never instantiate
provider clients directly — future agents should import
``get_llm_service`` from here.

Currently supported providers:

- ``ollama`` — Ollama Cloud (Kimi K2.6 default)
"""
from typing import Dict
from app.services.llm.base import LLMService  # noqa: F401 — public API
from app.services.llm.ollama_provider import OllamaProvider  # noqa: F401

_services: Dict[int, LLMService] = {}

def get_llm_service(ollama_key: int = 1) -> LLMService:
    """Return the lazily created LLM service singleton for a specific key index.

    The provider is determined by the ``LLM_PROVIDER`` environment
    variable (default ``ollama``).
    """
    global _services
    if ollama_key not in _services:
        from app.core.config import get_settings

        settings = get_settings()
        if settings.llm_provider == "ollama":
            # Extract the correct API key dynamically from settings
            api_key = getattr(settings, f"ollama_api_key_{ollama_key}", None)
            if not api_key:
                api_key = settings.ollama_api_key  # Fallback to default
                
            _services[ollama_key] = OllamaProvider(
                api_key=api_key,
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
                timeout=settings.llm_timeout,
            )
        else:
            raise ValueError(f"Unknown LLM provider: {settings.llm_provider!r}")
    return _services[ollama_key]
