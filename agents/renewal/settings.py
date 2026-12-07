"""Agent settings from the environment (.env.example, "Renewal Agent")."""
import logging
import os

log = logging.getLogger(__name__)

DEFAULT_MIN_CONFIDENCE = 0.8
DEFAULT_MAX_REQUESTS = 8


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
