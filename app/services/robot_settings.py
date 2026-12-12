"""RPA Bridge settings from the environment (RPA_*), and the HTTPS check of its URLs."""
import os
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlparse


@dataclass(frozen=True)
class RpaSettings:
    provider_default: str
    mock_scenario: str
    mock_step_seconds: float
    callback_base_url: str
    start_timeout: timedelta
    stale: timedelta
    heartbeat_seconds: int
    heartbeat_timeout: timedelta


def rpa_settings() -> RpaSettings:
    def num(name: str, default: str) -> float:
        return float(os.getenv(name) or default)
    return RpaSettings(
        provider_default=os.getenv("RPA_PROVIDER_DEFAULT") or "mock",
        mock_scenario=os.getenv("RPA_MOCK_SCENARIO") or "ok",
        mock_step_seconds=num("RPA_MOCK_STEP_SECONDS", "0"),
        callback_base_url=(os.getenv("RPA_CALLBACK_BASE_URL") or "http://127.0.0.1:8000"
                           ).rstrip("/"),
        start_timeout=timedelta(minutes=num("RPA_START_TIMEOUT_MINUTES", "10")),
        stale=timedelta(minutes=num("RPA_STALE_MINUTES", "30")),
        heartbeat_seconds=int(num("RPA_HEARTBEAT_SECONDS", "15")),
        heartbeat_timeout=timedelta(seconds=num("RPA_HEARTBEAT_TIMEOUT_SECONDS", "60")),
    )


def insecure_urls(urls: list[str]) -> list[str]:
    """URLs that are not HTTPS (APP_ENV=production refuses them; DESIGN: HTTPS only)."""
    return [u for u in urls if u and urlparse(u).scheme != "https"]
