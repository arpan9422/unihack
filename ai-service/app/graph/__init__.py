"""LangGraph graph infrastructure for the AI backend.

This package provides the foundation for LangGraph-based orchestration
with Redis-backed checkpoint persistence. No real project agents are
implemented here — only the graph state, checkpointer configuration,
and a minimal test graph for verifying checkpoint round-trips.
"""
from app.graph.graph import build_graph  # noqa: F401 — public API
from app.graph.input import create_product_graph_state  # noqa: F401 — public API
from app.graph.state import GraphState  # noqa: F401 — public API
