"""Ollama Cloud LLM provider.

Uses the official ``ollama`` Python client to communicate with
Ollama Cloud.  The provider is configured entirely through
environment variables (``OLLAMA_API_KEY``, ``OLLAMA_BASE_URL``,
``OLLAMA_MODEL``) — no secrets are hard-coded.

This provider supports:

- basic chat/text generation
- structured output (Pydantic schema → validated object)
- tool/function calling definitions

Event loop lifecycle:

The ``ollama.AsyncClient`` (which wraps ``httpx.AsyncClient``) binds
to the event loop active when its transport is first used.  In pytest
with ``asyncio_mode = strict`` and ``asyncio_default_fixture_loop_scope
= function``, each test function gets its own event loop.  The provider
handles this by lazily creating the client on first use and recreating
it when the enclosing event loop changes (detected via
``RuntimeError: Event loop is closed``).

In production FastAPI there is a single long-lived event loop, so the
client is created once and reused — no recreation overhead.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Type

import ollama
from pydantic import BaseModel

from app.core.config import LLMConfigurationError, Settings
from app.services.llm.base import LLMService

logger = logging.getLogger(__name__)

# Maximum number of generation attempts for structured output before giving up.
# Bounded so a persistently failing model cannot cause unbounded retries.
MAX_STRUCTURED_ATTEMPTS = 3


def _append_repair_message(
    messages: List[Dict[str, str]],
    repair_hint: str,
) -> List[Dict[str, str]]:
    """Append a repair instruction message for a bounded retry.

    Args:
        messages: The messages sent to the model so far.
        repair_hint: Human-readable instruction telling the model how to fix
            its previous (invalid/timed-out) response.

    Returns:
        A new message list with the repair instruction appended.
    """
    return messages + [
        {
            "role": "user",
            "content": (
                f"{repair_hint}\n"
                f"Your previous message was discarded. Respond again."
            ),
        }
    ]


class OllamaProvider(LLMService):
    """Ollama Cloud LLM provider."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://ollama.com",
        model: str = "kimi-k2.6",
        timeout: int = 60,
    ) -> None:
        self._model = model
        self._timeout = timeout
        self._api_key = api_key
        self._base_url = base_url
        # Lazy client — created on first use, recreated on loop change
        self._client: Optional[ollama.AsyncClient] = None

    @classmethod
    def from_settings(cls, settings: Settings) -> "OllamaProvider":
        """Create a provider from application settings.

        Raises ``LLMConfigurationError`` if the API key is missing.
        """
        config = settings.ollama_config
        return cls(
            api_key=config["api_key"],
            base_url=config["base_url"],
            model=config["model"],
            timeout=config["timeout"],
        )

    def _get_client(self) -> ollama.AsyncClient:
        """Return the AsyncClient, creating it lazily if needed."""
        if self._client is None:
            self._client = ollama.AsyncClient(
                host=self._base_url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=self._timeout,
            )
        return self._client

    def _reset_client(self) -> None:
        """Reset the client so it will be recreated on next use."""
        self._client = None

    def get_model(self) -> str:
        return self._model

    async def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        timeout: Optional[int] = None,
    ) -> str:
        """Send a chat completion and return only the assistant content."""
        response = await self.chat_raw(
            messages, model=model, tools=tools, timeout=timeout
        )
        return response.get("content", "")

    async def chat_raw(
        self,
        messages: List[Dict[str, str]],
        *,
        model: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        timeout: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Send a chat completion and return the full response as a dict."""
        target_model = model or self._model
        kwargs: Dict[str, Any] = {
            "model": target_model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
        if timeout:
            kwargs["options"] = {"timeout": timeout}

        # Langfuse generation trace start (failure-tolerant)
        lf_obs = None
        try:
            from app.services.observability.langfuse_client import get_langfuse_client
            client = get_langfuse_client()
            if client is not None:
                obs_kwargs = {
                    "name": "llm-generation",
                    "as_type": "generation",
                    "model": target_model,
                    "input": messages,
                }
                try:
                    from app.graph.tracing import get_trace_context
                    t_ctx = get_trace_context()
                    if t_ctx and t_ctx.trace_id:
                        obs_kwargs["trace_id"] = t_ctx.trace_id
                except Exception:
                    pass
                lf_obs = client.start_observation(**obs_kwargs)
        except Exception:
            lf_obs = None

        try:
            client = self._get_client()
            response = await client.chat(**kwargs)
        except ollama.ResponseError as exc:
            if lf_obs:
                try:
                    lf_obs.update(level="ERROR", status_message=str(exc))
                    lf_obs.end()
                except Exception:
                    pass
            raise RuntimeError(f"Ollama API error: {exc}") from exc
        except RuntimeError as exc:
            # Handle stale event loop: recreate client and retry once
            if "Event loop is closed" in str(exc):
                logger.debug(
                    "Event loop closed, recreating AsyncClient for new loop"
                )
                self._reset_client()
                client = self._get_client()
                try:
                    response = await client.chat(**kwargs)
                except Exception as retry_exc:
                    if lf_obs:
                        try:
                            lf_obs.update(level="ERROR", status_message=str(retry_exc))
                            lf_obs.end()
                        except Exception:
                            pass
                    raise RuntimeError(f"Ollama request failed: {retry_exc}") from retry_exc
            else:
                if lf_obs:
                    try:
                        lf_obs.update(level="ERROR", status_message=str(exc))
                        lf_obs.end()
                    except Exception:
                        pass
                raise RuntimeError(f"Ollama request failed: {exc}") from exc
        except Exception as exc:
            if lf_obs:
                try:
                    lf_obs.update(level="ERROR", status_message=str(exc))
                    lf_obs.end()
                except Exception:
                    pass
            raise RuntimeError(f"Ollama request failed: {exc}") from exc

        # Convert ChatResponse to a plain dict
        content = response.message.content or ""
        tool_calls = []
        if response.message.tool_calls:
            for tc in response.message.tool_calls:
                tool_calls.append(
                    {
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        }
                    }
                )

        usage = {
            "prompt_tokens": response.prompt_eval_count or 0,
            "completion_tokens": response.eval_count or 0,
        }

        # End Langfuse generation trace
        if lf_obs:
            try:
                lf_obs.update(
                    output=content,
                    usage_details={
                        "input": usage["prompt_tokens"],
                        "output": usage["completion_tokens"],
                        "total": usage["prompt_tokens"] + usage["completion_tokens"],
                    },
                )
                lf_obs.end()
            except Exception:
                pass

        return {
            "content": content,
            "tool_calls": tool_calls,
            "model": response.model,
            "done": response.done,
            "usage": usage,
        }

    async def structured_output(
        self,
        messages: List[Dict[str, str]],
        schema: Type[BaseModel],
        *,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> BaseModel:
        """Generate a response validated against a Pydantic schema.

        Sends the JSON schema of ``schema`` to the model via a system
        message instructing it to respond with valid JSON matching the
        schema, then validates and parses the response.

        The generation call is bounded by a wall-clock timeout and, on
        malformed/validation failures, is retried a bounded number of
        times with a repair instruction so transient low-quality outputs
        do not fail the whole enrichment run.
        """
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        system_msg = {
            "role": "system",
            "content": (
                f"Respond ONLY with valid JSON matching this schema. "
                f"No markdown, no explanation, just the JSON object.\n\n"
                f"Schema:\n{schema_json}"
            ),
        }
        full_messages = [system_msg] + messages

        last_error: Optional[Exception] = None
        attempt_messages = full_messages
        effective_timeout = timeout or self._timeout

        for attempt in range(MAX_STRUCTURED_ATTEMPTS):
            try:
                response_text = await asyncio.wait_for(
                    self.chat(
                        attempt_messages,
                        model=model,
                        timeout=effective_timeout,
                    ),
                    timeout=effective_timeout,
                )
            except asyncio.TimeoutError:
                last_error = ValueError(
                    f"Model call timed out after {effective_timeout}s"
                )
                if attempt < MAX_STRUCTURED_ATTEMPTS - 1:
                    attempt_messages = _append_repair_message(
                        attempt_messages,
                        "Your previous response timed out. Respond immediately "
                        "with ONLY the valid JSON object.",
                    )
                continue

            # Strip markdown code fences if present
            text = response_text.strip()
            if text.startswith("```"):
                lines = text.split("\n")
                # Remove first and last lines (fences)
                lines = [l for l in lines[1:] if not l.strip().startswith("```")]
                text = "\n".join(lines).strip()

            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                last_error = ValueError(
                    f"Model returned invalid JSON: {exc}\nRaw output: {response_text[:500]}"
                )
                if attempt < MAX_STRUCTURED_ATTEMPTS - 1:
                    attempt_messages = _append_repair_message(
                        attempt_messages,
                        "Your previous response was not valid JSON. Respond "
                        "with ONLY a well-formed JSON object matching the schema.",
                    )
                continue

            try:
                return schema.model_validate(data)
            except Exception as exc:
                last_error = ValueError(
                    f"Model output does not match schema {schema.__name__}: {exc}"
                )
                if attempt < MAX_STRUCTURED_ATTEMPTS - 1:
                    attempt_messages = _append_repair_message(
                        attempt_messages,
                        f"Your previous response failed schema validation: {exc}. "
                        f"Respond with ONLY a valid JSON object matching the schema.",
                    )
                continue

        assert last_error is not None
        raise last_error
