"""Fail fast at API startup on an LLM configuration that could only fail per request.

APP_ENV=production with no usable provider (unknown LLM_PROVIDER, or its key missing) would
answer every certificate upload with an error; the API refuses to start instead. The offline
LLM_PROVIDER=fake is refused anywhere but development, local and test. Real provider outages
(down, 5xx, timeout) still answer the request (502/503, app.extractor.classify_error).
"""
from app.extractor import PROVIDER_INFO, current_provider
from app.extractor_fake import FAKE, refused_reason
from app.llm_env import env
from app.runtime import is_local, is_production


class LLMStartupError(RuntimeError):
    """The LLM configuration cannot serve requests here (technical message, no secrets)."""


def check_llm_config() -> None:
    provider = current_provider()
    if provider == FAKE:
        if not is_local():
            raise LLMStartupError(refused_reason())
        return
    if not is_production():
        return
    info = PROVIDER_INFO.get(provider)
    if info is None:
        raise LLMStartupError(f"APP_ENV=production: unknown LLM_PROVIDER {provider!r} "
                              "(gemini | anthropic | ollama)")
    if info.key_var and not env(info.key_var):
        raise LLMStartupError(f"APP_ENV=production: LLM_PROVIDER={provider} needs {info.key_var}; "
                              "without it every certificate upload would fail")
