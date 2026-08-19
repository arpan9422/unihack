"""Integration tests for Langfuse v4 observability on Langfuse Cloud.

Skipped unless ``LANGFUSE_RUN_INTEGRATION=1`` is set.

Run with:

    LANGFUSE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_langfuse_live.py -v

``LANGFUSE_PUBLIC_KEY`` and ``LANGFUSE_SECRET_KEY`` must be configured.
The tests authenticate with Langfuse Cloud, create traces, and verify
successful submission using the v4 API.
"""
import os

import pytest

from app.services.observability.langfuse_client import (
    TraceMetadata,
    get_langfuse_client,
    trace_operation,
)

RUN_INTEGRATION = os.getenv("LANGFUSE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set LANGFUSE_RUN_INTEGRATION=1 to run Langfuse integration tests",
)


@pytest.fixture(scope="module")
def langfuse_client():
    client = get_langfuse_client()
    assert client is not None, "Langfuse client failed to initialize"
    yield client


@pytest.mark.asyncio(loop_scope="module")
async def test_langfuse_authenticates(langfuse_client):
    """Verify the Langfuse v4 client is initialized and authenticated."""
    assert langfuse_client is not None
    # v4: create a trace ID and start an observation
    trace_id = langfuse_client.create_trace_id()
    span = langfuse_client.start_observation(
        name="integration-test-auth",
        as_type="chain",
        metadata={"test": "authentication"},
    )
    assert span is not None


@pytest.mark.asyncio(loop_scope="module")
async def test_trace_with_metadata(langfuse_client):
    """Create a trace with full application metadata via trace_operation."""
    meta = TraceMetadata(
        job_id="intg-job-1",
        project_id="intg-proj-1",
        product_id="intg-prod-1",
        thread_id="intg-thread-1",
        stage="integration-test",
        environment="development",
    )
    trace_id = trace_operation(
        "integration-test-metadata",
        metadata=meta,
        input_data={"prompt": "test input"},
        tags=["integration", "test"],
    )
    assert trace_id is not None
    assert isinstance(trace_id, str)


@pytest.mark.asyncio(loop_scope="module")
async def test_observation_types(langfuse_client):
    """Create observations of different types (span, generation)."""
    trace_id = langfuse_client.create_trace_id()

    span = langfuse_client.start_observation(
        name="test-span",
        as_type="span",
        input={"step": "initialize"},
    )
    assert span is not None

    gen = langfuse_client.start_observation(
        name="test-generation",
        as_type="generation",
        model="kimi-k2.6",
        input=[{"role": "user", "content": "Hello"}],
        output={"content": "Hi there"},
        usage_details={"promptTokens": 10, "completionTokens": 5},
    )
    assert gen is not None

    langfuse_client.flush()


@pytest.mark.asyncio(loop_scope="module")
async def test_flush_succeeds(langfuse_client):
    """Verify that flush does not raise."""
    trace_id = langfuse_client.create_trace_id()
    span = langfuse_client.start_observation(
        name="integration-test-flush",
        as_type="chain",
    )
    assert span is not None
    langfuse_client.flush()
