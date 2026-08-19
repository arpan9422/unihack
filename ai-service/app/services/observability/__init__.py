"""Centralized observability layer for the AI backend.

All tracing and instrumentation MUST go through this module. Never
instantiate Langfuse clients directly — future agents should import
``get_langfuse_client``, ``trace_operation``, ``get_callback_handler``
from here.

Currently supported backends:

- ``langfuse`` — Langfuse Cloud (traces, spans, generations)
"""
from app.services.observability.langfuse_client import (  # noqa: F401
    TraceMetadata,
    get_callback_handler,
    get_langfuse_client,
    trace_operation,
)
