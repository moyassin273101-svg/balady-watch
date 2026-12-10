"""The LLM connectivity check (`python cli.py test-llm`): a tiny image and prompt sent to
the configured provider through the extractor's pipeline."""
import io
import time
from dataclasses import dataclass

from app.extractor import (
    ExtractorError,
    _log_failure,
    _run,
    current_model,
    current_provider,
    parse_json,
)

PROBE_PROMPT = 'This is a connectivity test. Reply with exactly this JSON and nothing else: {"ok": true}'


@dataclass(frozen=True)
class ProviderCheck:
    ok: bool
    provider: str
    model: str
    seconds: float
    message: str
    kind: str = ""
    detail: str = ""


def _probe_png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, format="PNG")
    return buf.getvalue()


def check_provider() -> ProviderCheck:
    """Send a tiny image + prompt to the configured provider and report the result."""
    provider = current_provider()
    model = current_model(provider)
    start = time.perf_counter()
    try:
        parse_json(_run(provider, _probe_png(), "image/png", PROBE_PROMPT))
    except ExtractorError as e:
        _log_failure("test-llm", provider, e)
        return ProviderCheck(False, provider, model, time.perf_counter() - start,
                             str(e), e.kind, e.detail)
    return ProviderCheck(True, provider, model, time.perf_counter() - start,
                         f"{provider} يعمل بالنموذج {model}")
