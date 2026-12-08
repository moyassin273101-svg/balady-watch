"""Agent settings from the environment (.env.example, "Renewal Agent")."""
import logging
import os

log = logging.getLogger(__name__)

DEFAULT_MIN_CONFIDENCE = 0.8
DEFAULT_MAX_REQUESTS = 8
SCRIPTED = "scripted"


def agent_model() -> str:
    """AGENT_MODEL: empty (the LLM_PROVIDER model) or "scripted" (agents/renewal/scripted.py,
    the deterministic demo/test model; refused in production by llm.build_model)."""
    return os.getenv("AGENT_MODEL", "").strip().lower()


def min_confidence() -> float:
    """AGENT_MIN_CONFIDENCE (0..1): below it the agent hands the decision to a person. A
    missing or invalid value falls back to the default, never to "no limit"."""
    raw = os.getenv("AGENT_MIN_CONFIDENCE", "").strip()
    if not raw:
        return DEFAULT_MIN_CONFIDENCE
    try:
        value = float(raw)
    except ValueError:
        value = -1.0
    if not 0 <= value <= 1:
        log.warning("AGENT_MIN_CONFIDENCE=%r is not between 0 and 1; using %s", raw,
                    DEFAULT_MIN_CONFIDENCE)
        return DEFAULT_MIN_CONFIDENCE
    return value


def max_requests() -> int:
    """AGENT_MAX_REQUESTS: model requests allowed in one check (bounds the tool loop)."""
    raw = os.getenv("AGENT_MAX_REQUESTS", "").strip()
    return int(raw) if raw.isdigit() and int(raw) > 0 else DEFAULT_MAX_REQUESTS


def _positive(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    try:
        value = float(raw) if raw else default
    except ValueError:
        value = -1.0
    if value <= 0:
        log.warning("%s=%r is not a positive number; using %s", name, raw, default)
        return default
    return value


def llm_outage_hours() -> float:
    """AGENT_LLM_OUTAGE_HOURS: after this long without a working model the task goes to the
    licensing manager ("خدمة الـ LLM غير متاحة")."""
    return _positive("AGENT_LLM_OUTAGE_HOURS", 24.0)


def check_lease_minutes() -> float:
    """AGENT_CHECK_LEASE_MINUTES: how long a running check keeps its claim on the task. A
    claim older than this belongs to a check that died, and another one may start."""
    return _positive("AGENT_CHECK_LEASE_MINUTES", 15.0)
