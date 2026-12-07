"""Optional Langfuse traces (DESIGN §2: full traces live in Langfuse when it runs).

Off unless LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set and the `observability` extra
is installed. The agent never depends on it: every failure here is logged and ignored."""
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

log = logging.getLogger(__name__)
_client: Any = None


def enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
                and os.getenv("LANGFUSE_SECRET_KEY", "").strip())


def _langfuse() -> Any:
    """The Langfuse client (it reads LANGFUSE_* itself), created once, or None."""
    global _client
    if not enabled():
        return None
    if _client is None:
        try:
            from langfuse import get_client
            from pydantic_ai import Agent
            _client = get_client()
            Agent.instrument_all()             # model and tool spans go to the same trace
        except Exception as e:                 # not installed, bad settings, ...
            log.warning("Langfuse is configured but unavailable: %s", type(e).__name__)
            return None
    return _client


@contextmanager
def trace(name: str, metadata: dict[str, Any] | None = None) -> Iterator[str | None]:
    """Run the block inside a Langfuse trace and yield its id (stored on the agent steps),
    or yield None when tracing is off. Errors of the block itself pass through."""
    span = None
    try:
        client = _langfuse()
        if client is not None:
            span = client.start_as_current_observation(name=name, as_type="agent",
                                                       metadata=metadata)
            span.__enter__()
            trace_id = client.get_current_trace_id()
        else:
            trace_id = None
    except Exception as e:
        log.warning("Langfuse trace not started: %s", type(e).__name__)
        span, trace_id = None, None
    try:
        yield trace_id
    finally:
        if span is not None:
            try:
                span.__exit__(None, None, None)
            except Exception as e:
                log.warning("Langfuse trace not closed: %s", type(e).__name__)
