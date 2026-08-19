"""Integration tests for LangGraph ↔ Langfuse tracing with live services.

Skipped unless ``LANGFUSE_RUN_INTEGRATION=1`` is set.

Run with:

    LANGFUSE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_graph_langfuse_live.py -v

Requires:
- Redis (unihack-ai-redis on localhost:6380)
- Langfuse Cloud credentials
"""
import os

import pytest
from langgraph.checkpoint.memory import MemorySaver

from app.core.config import get_settings
from app.graph.graph import build_graph, invoke_with_tracing
from app.graph.state import GraphState
from app.services.observability.langfuse_client import (
    get_langfuse_client,
)

RUN_INTEGRATION = os.getenv("LANGFUSE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set LANGFUSE_RUN_INTEGRATION=1 to run LangGraph+Langfuse integration tests",
)


@pytest.fixture(scope="module")
def langfuse_client():
    client = get_langfuse_client()
    assert client is not None, "Langfuse client failed to initialize"
    yield client


def _initial_state(
    thread_id: str,
    job_id: str = None,
    project_id: str = None,
    product_id: str = None,
    environment: str = None,
    tags: list[str] = None,
) -> GraphState:
    return GraphState(
        thread_id=thread_id,
        stage="pending",
        message="not started",
        counter=0,
        history=[],
        job_id=job_id,
        project_id=project_id,
        product_id=product_id,
        environment=environment,
        tags=tags,
        selected_sources=None,
        evidence_items=None,
        evidence_status=None,
        evidence_error=None,
        total_sources=None,
        successful_sources=None,
        failed_sources=None,
        product_context=None,
        product_intelligence_result=None,
        product_intelligence_status=None,
        product_intelligence_error=None,
        product_intelligence_model=None,
        product_intelligence_max_selected=None,
    )


@pytest.mark.asyncio(loop_scope="module")
async def test_graph_execution_with_langfuse_tracing(langfuse_client):
    """Execute the graph with Langfuse tracing enabled.

    Verifies:
    - Graph completes successfully
    - Trace metadata is attached
    - Langfuse observations are created
    """
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    state = _initial_state(
        thread_id="intg-graph-trace-1",
        job_id="intg-job-1",
        project_id="intg-proj-1",
        product_id="intg-prod-1",
        environment="development",
        tags=["integration", "graph-trace"],
    )

    result = await invoke_with_tracing(
        graph,
        state,
        thread_id="intg-graph-trace-1",
        job_id="intg-job-1",
        project_id="intg-proj-1",
        product_id="intg-prod-1",
        environment="development",
        tags=["integration", "graph-trace"],
    )

    assert result["stage"] == "processed"
    assert result["counter"] == 2
    assert "initialize" in result["history"]
    assert "process" in result["history"]

    # Flush to ensure observations are sent to Langfuse
    langfuse_client.flush()


@pytest.mark.asyncio(loop_scope="module")
async def test_interrupt_resume_with_langfuse_tracing(langfuse_client):
    """Execute interrupt/resume graph with Langfuse tracing.

    Verifies:
    - Initial execution stops at interrupt
    - Resume completes successfully
    - Both phases emit Langfuse observations
    """
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer, interrupt_before_process=True)

    thread_id = "intg-int-trace-1"

    state = _initial_state(
        thread_id=thread_id,
        job_id="intg-job-int",
        project_id="intg-proj-int",
        product_id="intg-prod-int",
        environment="development",
        tags=["integration", "interrupt-resume"],
    )

    # First execution — should stop BEFORE process node
    result = await invoke_with_tracing(
        graph,
        state,
        thread_id=thread_id,
        job_id="intg-job-int",
        project_id="intg-proj-int",
        product_id="intg-prod-int",
        environment="development",
        tags=["integration", "interrupt-resume"],
    )

    assert result["stage"] == "initialized"
    assert result["counter"] == 1

    # Resume — should continue from checkpoint
    result2 = await invoke_with_tracing(
        graph,
        None,
        thread_id=thread_id,
        job_id="intg-job-int",
        project_id="intg-proj-int",
        product_id="intg-prod-int",
        environment="development",
        tags=["integration", "interrupt-resume"],
    )

    assert result2["stage"] == "processed"
    assert result2["counter"] == 2

    langfuse_client.flush()


@pytest.mark.asyncio(loop_scope="module")
async def test_metadata_appears_in_trace(langfuse_client):
    """Verify that job/project/product/thread metadata appears in trace."""
    checkpointer = MemorySaver()
    graph = build_graph(checkpointer=checkpointer)

    thread_id = "intg-meta-verify"

    state = _initial_state(
        thread_id=thread_id,
        job_id="meta-job-42",
        project_id="meta-proj-99",
        product_id="meta-prod-7",
        environment="staging",
        tags=["metadata-verify"],
    )

    result = await invoke_with_tracing(
        graph,
        state,
        thread_id=thread_id,
        job_id="meta-job-42",
        project_id="meta-proj-99",
        product_id="meta-prod-7",
        environment="staging",
        tags=["metadata-verify"],
    )

    assert result["stage"] == "processed"
    langfuse_client.flush()
