"""Environment helpers shared by the LLM users (the extractor and the Renewal Agent)."""
import os


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def ollama_host() -> str:
    return (env("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
