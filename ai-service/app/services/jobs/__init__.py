"""Job execution service for the Product Intelligence LangGraph.

Executes the graph pipeline through the established graph infrastructure:
create_product_graph_state -> build_graph -> invoke_with_tracing -> result.

This module does NOT:

- call any LLM directly
- call the web acquisition service directly
- call Supabase directly
- implement API routes
- implement background workers
- duplicate any intelligence logic
"""
from app.services.jobs.execution import (  # noqa: F401
    ExecutionStatus,
    JobExecutionResult,
    execute_ai_job,
)
from app.services.jobs.queue import (  # noqa: F401
    add_job_event,
    ack_job,
    create_job_state,
    enqueue_job,
    enqueue_job_durable,
    get_job_events,
    get_job_state,
    is_job_enqueued,
    recover_stuck_jobs,
    start_worker,
    stop_worker,
)
