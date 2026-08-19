"""Langfuse client singleton and tracing helpers (v4 API).

Provides:

- ``get_langfuse_client()`` — lazily created Langfuse v4 singleton
- ``trace_operation()`` — create a trace with application metadata
- ``get_callback_handler()`` — optional LangChain callback handler
- ``TraceMetadata`` — typed metadata for traces

All methods are failure-tolerant: if Langfuse is unreachable or
misconfigured, the application continues without tracing.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from langfuse import Langfuse, get_client

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client: Optional[Langfuse] = None


def get_langfuse_client() -> Optional[Langfuse]:
    """Return the lazily created Langfuse v4 client singleton.

    Uses ``Langfuse()`` constructor directly (v4 pattern). The
    ``get_client()`` helper returns existing singletons but does not
    accept ``secret_key``, so we build the instance ourselves and
    let ``get_client()`` find it on subsequent calls.

    Returns ``None`` when Langfuse is disabled or misconfigured.
    Never raises — observability must not break the application.
    """
    global _client
    if _client is not None:
        return _client

    try:
        settings = get_settings()
        config = settings.langfuse_config
    except Exception as exc:
        logger.debug("Langfuse configuration unavailable: %s", exc)
        return None

    if not config.get("enabled"):
        return None

    try:
        _client = Langfuse(
            public_key=config["public_key"],
            secret_key=config["secret_key"],
            base_url=config["base_url"],
            environment=config["environment"],
            tracing_enabled=True,
            debug=False,
        )
        return _client
    except Exception as exc:
        logger.warning("Failed to initialize Langfuse client: %s", exc)
        return None


def shutdown_langfuse() -> None:
    """Flush and shut down the Langfuse client. Idempotent."""
    global _client
    if _client is not None:
        try:
            _client.flush()
            _client.shutdown()
        except Exception as exc:
            logger.debug("Langfuse shutdown failed: %s", exc)
        _client = None


@dataclass
class TraceMetadata:
    """Typed metadata for Langfuse traces.

    Attributes:
        job_id: Application job identifier.
        project_id: Project identifier.
        product_id: Product identifier.
        thread_id: LangGraph thread identifier.
        stage: Current execution stage.
        environment: Deployment environment (development, staging, production).
        tags: Searchable tags for filtering in Langfuse UI.
    """

    job_id: Optional[str] = None
    project_id: Optional[str] = None
    product_id: Optional[str] = None
    thread_id: Optional[str] = None
    stage: Optional[str] = None
    environment: Optional[str] = None
    tags: List[str] = field(default_factory=list)

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to a dict suitable for Langfuse metadata parameter."""
        meta: Dict[str, Any] = {}
        if self.job_id:
            meta["job_id"] = self.job_id
        if self.project_id:
            meta["project_id"] = self.project_id
        if self.product_id:
            meta["product_id"] = self.product_id
        if self.thread_id:
            meta["thread_id"] = self.thread_id
        if self.stage:
            meta["stage"] = self.stage
        if self.environment:
            meta["environment"] = self.environment
        return meta


def trace_operation(
    name: str,
    *,
    metadata: Optional[TraceMetadata] = None,
    input_data: Any = None,
    output_data: Any = None,
    tags: Optional[List[str]] = None,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Optional[str]:
    """Create a Langfuse trace with application metadata.

    Uses the v4 ``start_observation`` API to create a root span
    (which implicitly creates a trace). Returns the trace ID
    string on success, or ``None`` if Langfuse is unavailable.
    Never raises.
    """
    client = get_langfuse_client()
    if client is None:
        return None

    try:
        meta = metadata.to_metadata() if metadata else {}
        all_tags = list(metadata.tags) if metadata else []
        if tags:
            all_tags.extend(tags)

        trace_id = client.create_trace_id()

        span = client.start_observation(
            name=name,
            as_type="chain",
            input=input_data,
            output=output_data,
            metadata=meta or None,
            version=None,
        )

        trace_url = client.get_trace_url(trace_id=trace_id)
        logger.debug("Langfuse trace created: %s (%s)", trace_id, trace_url)

        return trace_id
    except Exception as exc:
        logger.debug("Failed to create Langfuse trace: %s", exc)
        return None


def get_callback_handler() -> Optional[Any]:
    """Return a LangChain-compatible callback handler for Langfuse.

    Returns ``None`` if Langfuse is disabled or ``langchain`` is not
    installed. The callback handler requires the ``langchain`` package
    (not just ``langchain-core``) because Langfuse's LangChain
    integration imports ``langchain.callbacks.base``.

    This is an optional integration — the ``@observe()`` decorator
    and direct SDK approach are preferred for LangGraph nodes.
    """
    client = get_langfuse_client()
    if client is None:
        return None

    try:
        from langfuse.langchain import CallbackHandler

        return CallbackHandler(
            public_key=client._public_key,
            secret_key=client._secret_key,
            host=client._base_url,
        )
    except ImportError:
        logger.debug("langchain not installed — callback handler unavailable")
        return None
    except Exception as exc:
        logger.debug("Failed to create Langfuse callback handler: %s", exc)
        return None
