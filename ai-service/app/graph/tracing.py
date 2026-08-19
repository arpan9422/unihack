"""Langfuse tracing integration for LangGraph nodes.

Provides:

- ``current_trace_ctx`` — runtime-only context variable for trace context
- ``set_trace_context()`` / ``get_trace_context()`` — manage trace context
- ``create_graph_trace()`` — create a trace for a graph execution
- ``trace_node_observation()`` — context manager for node observations
- ``GraphTraceContext`` — context object carrying trace metadata

This module is the bridge between LangGraph execution and Langfuse
observability. It never modifies graph state or behavior.

Runtime trace context is stored in a ``contextvars.ContextVar`` so it
is NEVER checkpointed into Redis. The context variable is task-local
and works correctly with async/await.
"""
from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generator, Optional

from app.services.observability.langfuse_client import (
    TraceMetadata,
    get_langfuse_client,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Runtime-only trace context (NOT checkpointed)
# ---------------------------------------------------------------------------

_current_trace_ctx: contextvars.ContextVar[Optional["GraphTraceContext"]] = (
    contextvars.ContextVar("current_trace_ctx", default=None)
)


def set_trace_context(ctx: Optional["GraphTraceContext"]) -> None:
    """Set the current trace context for this task/coroutine.

    This is runtime-only and never persisted to Redis.
    """
    _current_trace_ctx.set(ctx)


def get_trace_context() -> Optional["GraphTraceContext"]:
    """Get the current trace context for this task/coroutine.

    Returns ``None`` if no trace context is active.
    """
    return _current_trace_ctx.get()


# ---------------------------------------------------------------------------
# Trace context dataclass
# ---------------------------------------------------------------------------

@dataclass
class GraphTraceContext:
    """Carries trace metadata through a graph execution.

    This object is runtime-only and must NEVER be stored in GraphState
    or any checkpointed state. Use ``set_trace_context()`` / 
    ``get_trace_context()`` to propagate it.

    Attributes:
        trace_id: Langfuse trace ID (None if tracing disabled).
        metadata: Application metadata for the trace.
    """

    trace_id: Optional[str] = None
    metadata: Optional[TraceMetadata] = None


# ---------------------------------------------------------------------------
# Metadata extraction
# ---------------------------------------------------------------------------

def build_trace_metadata(state: dict) -> TraceMetadata:
    """Extract TraceMetadata from graph state.

    Reads job_id, project_id, product_id, thread_id, environment,
    and tags from the state dict. Missing fields default to None/empty.
    """
    return TraceMetadata(
        job_id=state.get("job_id"),
        project_id=state.get("project_id"),
        product_id=state.get("product_id"),
        thread_id=state.get("thread_id"),
        environment=state.get("environment"),
        tags=state.get("tags") or [],
    )


# ---------------------------------------------------------------------------
# Trace creation
# ---------------------------------------------------------------------------

def create_graph_trace(
    name: str,
    metadata: TraceMetadata,
    *,
    input_data: Any = None,
) -> GraphTraceContext:
    """Create a Langfuse trace for a graph execution.

    Returns a ``GraphTraceContext`` with the trace ID. If Langfuse
    is unavailable, the context has ``trace_id=None`` and the
    graph execution continues normally.
    """
    client = get_langfuse_client()
    if client is None:
        return GraphTraceContext(trace_id=None, metadata=metadata)

    try:
        trace_id = client.create_trace_id()
        meta_dict = metadata.to_metadata() or {}

        client.start_observation(
            name=name,
            as_type="chain",
            input=input_data,
            metadata=meta_dict or None,
            version=None,
        )

        return GraphTraceContext(trace_id=trace_id, metadata=metadata)
    except Exception as exc:
        logger.debug("Failed to create graph trace: %s", exc)
        return GraphTraceContext(trace_id=None, metadata=metadata)


# ---------------------------------------------------------------------------
# Node observation context manager
# ---------------------------------------------------------------------------

@contextmanager
def trace_node_observation(
    node_name: str,
    trace_ctx: Optional["GraphTraceContext"],
    *,
    input_data: Any = None,
) -> Generator[Optional[Any], None, None]:
    """Context manager that creates a Langfuse span for a graph node.

    If Langfuse is unavailable, tracing is disabled, or ``trace_ctx``
    is None, the context manager yields None and the node execution
    continues normally.

    Usage::

        with trace_node_observation("initialize", trace_ctx, input_data=state) as span:
            result = do_work()
            if span:
                span.update(output=result)
    """
    client = get_langfuse_client()
    if client is None or trace_ctx is None or trace_ctx.trace_id is None:
        yield None
        return

    # Create the span up front so a failing observation setup degrades to
    # "no tracing" instead of interrupting the node.
    span = None
    try:
        span = client.start_observation(
            name=node_name,
            as_type="span",
            input=input_data,
            metadata={"node": node_name} if node_name else None,
        )
    except Exception as exc:
        logger.debug("Failed to create node observation '%s': %s", node_name, exc)
        span = None

    # Yield once. If the body raises, record the error on the span (best
    # effort) and re-raise the ORIGINAL exception. Never yield again after a
    # throw — doing so would raise "generator didn't stop after throw()" and
    # mask the real application error.
    try:
        yield span
    except BaseException as exc:
        if span is not None:
            record_node_error(span, node_name, exc)
        raise
    finally:
        if span is not None:
            try:
                span.end()
            except Exception as exc:
                logger.debug("Failed to end node observation '%s': %s", node_name, exc)


# ---------------------------------------------------------------------------
# Error recording
# ---------------------------------------------------------------------------

def record_node_error(
    span: Any,
    node_name: str,
    error: Exception,
) -> None:
    """Record an error on a Langfuse span observation.

    Never raises — observability must not mask application errors.
    """
    if span is None:
        return
    try:
        span.update(
            level="ERROR",
            status_message=f"{type(error).__name__}: {error}",
            output={"error": str(error), "error_type": type(error).__name__},
        )
    except Exception as exc:
        logger.debug("Failed to record node error: %s", exc)


# ---------------------------------------------------------------------------
# Flush
# ---------------------------------------------------------------------------

def flush_graph_trace(trace_ctx: Optional["GraphTraceContext"]) -> None:
    """Flush Langfuse observations for a completed graph trace.

    Call after graph execution completes (success or failure).
    Never raises.
    """
    client = get_langfuse_client()
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:
        logger.debug("Failed to flush graph trace: %s", exc)
