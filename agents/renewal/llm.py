"""The agent's model, from the LLM gateway settings the extractor already uses
(LLM_PROVIDER = gemini | anthropic | ollama | fake, and each provider's key and model variables)."""
from pydantic_ai.models import Model

from agents.renewal.settings import SCRIPTED, agent_model
from app.extractor import PROVIDER_INFO, current_model, current_provider
from app.extractor_fake import FAKE, refused_reason
from app.llm_env import env, ollama_host
from app.runtime import is_local, is_production


class LLMConfigError(RuntimeError):
    """The provider is unknown or its key is missing. The message is technical (no secrets)."""


def build_model() -> Model:
    """A Pydantic AI model for the configured provider. Provider SDKs are imported here so
    that importing the agent never needs a key or a network. AGENT_MODEL=scripted gives the
    deterministic demo model (agents/renewal/scripted.py), refused in production."""
    if agent_model() == SCRIPTED:
        if is_production():
            raise LLMConfigError("AGENT_MODEL=scripted is refused when APP_ENV=production")
        from agents.renewal.scripted import scripted_model
        return scripted_model()
    provider = current_provider()
    if provider == FAKE:        # the offline extractor: the agent gets the scripted model too
        if not is_local():
            raise LLMConfigError(refused_reason())
        from agents.renewal.scripted import scripted_model
        return scripted_model()
    info = PROVIDER_INFO.get(provider)
    if info is None:
        raise LLMConfigError(f"unknown LLM_PROVIDER: {provider}")
    key = env(info.key_var) if info.key_var else ""
    if info.key_var and not key:
        raise LLMConfigError(f"environment variable {info.key_var} is empty or missing")
    name = current_model(provider)
    if provider == "gemini":
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider
        return GoogleModel(name, provider=GoogleProvider(api_key=key))
    if provider == "anthropic":
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider
        return AnthropicModel(name, provider=AnthropicProvider(api_key=key))
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.ollama import OllamaProvider
    return OpenAIChatModel(name, provider=OllamaProvider(base_url=f"{ollama_host()}/v1"))
