"""Engine settings from the environment (documented in .env.example)."""
import os

TASK_QUEUE = "balady-cases"            # the workflows and step_case
CHECK_QUEUE = "balady-agent-checks"     # agent_check only (LLM calls, up to 15 minutes)


def _num(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


def address() -> str:
    return os.getenv("TEMPORAL_ADDRESS") or "127.0.0.1:7233"


def namespace() -> str:
    return os.getenv("TEMPORAL_NAMESPACE") or "balady"


def relay_seconds() -> int:
    """How often the relay reads new case_events (and signals their workflows)."""
    return _num("ENGINE_RELAY_SECONDS", 2)


def poll_seconds() -> int:
    """A waiting case re-checks itself this often even without a signal (a missed signal,
    a worker restart). Signals are the normal path."""
    return _num("ENGINE_POLL_SECONDS", 3600)
