"""Abstract base for LLM provider implementations.

Every provider must implement ``generate`` and ``chat``.  The interface
is designed so that LangGraph nodes depend on ``LLMService`` rather
than any concrete provider — enabling a future switch to Gemini, Groq,
OpenRouter, etc. without changing agent code.
"""
from __future__ import annotations

import abc
from typing import Any, Dict, List, Optional, Type

from pydantic import BaseModel


class LLMService(abc.ABC):
    """Application-level LLM abstraction.

    All methods are async to integrate naturally with LangGraph nodes
    and the FastAPI async runtime.
    """

    @abc.abstractmethod
    async def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        timeout: Optional[int] = None,
    ) -> str:
        """Send a chat completion request and return the assistant content.

        Args:
            messages: OpenAI-style message list (``[{"role": ..., "content": ...}]``).
            model: Override the default model for this call.
            tools: Optional tool/function definitions for the model.
            timeout: Override the default timeout (seconds).

        Returns:
            The assistant message content as a string.
        """

    @abc.abstractmethod
    async def chat_raw(
        self,
        messages: List[Dict[str, str]],
        *,
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        timeout: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Send a chat completion request and return the full response dict.

        Unlike ``chat``, this exposes the raw response including tool
        calls, usage metadata, etc.
        """

    @abc.abstractmethod
    async def structured_output(
        self,
        messages: List[Dict[str, str]],
        schema: Type[BaseModel],
        *,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> BaseModel:
        """Generate a response validated against a Pydantic schema.

        The provider sends the JSON schema of ``schema`` to the model
        and validates the response.  Raises ``ValueError`` if the
        model output cannot be parsed into the schema.
        """

    @abc.abstractmethod
    def get_model(self) -> str:
        """Return the configured default model identifier."""
