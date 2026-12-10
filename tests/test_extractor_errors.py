"""Error classification, technical details, logging and the test-llm check."""
import logging
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from google.genai import errors as genai_errors
from typer.testing import CliRunner

import cli
from app import extractor
from app.extractor import ExtractorError, classify_error, extract
from app.llm_probe import PROBE_PROMPT, check_provider

PROVIDER_ENV = ("LLM_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY",
                "CLAUDE_MODEL", "OLLAMA_HOST", "OLLAMA_MODEL")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in PROVIDER_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def png(tmp_path):
    p = tmp_path / "cert.png"
    p.write_bytes(b"\x89PNG fake")
    return p


def _gemini_error(code: int, status: str, message: str) -> genai_errors.APIError:
    cls = genai_errors.ClientError if code < 500 else genai_errors.ServerError
    return cls(code, {"error": {"code": code, "message": message, "status": status}})


def _anthropic_error(cls: type, code: int, message: str) -> Exception:
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx.Response(code, request=req), body=None)


def _http_error(code: int) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "http://localhost:11434/api/chat")
    resp = httpx.Response(code, request=req, text="boom")
    return httpx.HTTPStatusError(f"{code}", request=req, response=resp)


@pytest.mark.parametrize(("provider", "exc", "kind", "needle"), [
    # wrong key
    ("gemini", _gemini_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."),
     "auth", "GEMINI_API_KEY"),
    ("gemini", _gemini_error(403, "PERMISSION_DENIED", "Permission denied"), "auth", "GEMINI_API_KEY"),
    ("anthropic", _anthropic_error(anthropic.AuthenticationError, 401, "invalid x-api-key"),
     "auth", "ANTHROPIC_API_KEY"),
    # model not found
    ("gemini", _gemini_error(404, "NOT_FOUND", "models/gemini-x is not found for API version v1beta"),
     "model_not_found", "GEMINI_MODEL"),
    ("anthropic", _anthropic_error(anthropic.NotFoundError, 404, "model: nope"),
     "model_not_found", "CLAUDE_MODEL"),
    ("ollama", _http_error(404), "model_not_found", "ollama pull"),
    # free tier / rate limit
    ("gemini", _gemini_error(429, "RESOURCE_EXHAUSTED", "You exceeded your current quota"),
     "rate_limit", "429"),
    ("anthropic", _anthropic_error(anthropic.RateLimitError, 429, "rate limited"), "rate_limit", "429"),
    ("ollama", _http_error(429), "rate_limit", "429"),
    # file too large
    ("gemini", _gemini_error(400, "INVALID_ARGUMENT", "Request payload size exceeds the limit"),
     "too_large", "كبير"),
    ("anthropic", _anthropic_error(anthropic.RequestTooLargeError, 413, "request too large"),
     "too_large", "كبير"),
    ("ollama", _http_error(413), "too_large", "كبير"),
    # service down / network
    ("gemini", _gemini_error(503, "UNAVAILABLE", "The model is overloaded"), "unavailable", "503"),
    ("ollama", httpx.ConnectError("refused"), "unavailable", "ollama serve"),
    ("gemini", httpx.ReadTimeout("timed out"), "unavailable", "timeout"),
    # anything else
    ("gemini", RuntimeError("weird"), "unknown", "حاول مرة أخرى"),
])
def test_classify_error(provider, exc, kind, needle):
    err = classify_error(provider, exc)
    assert err.kind == kind
    assert needle in str(err)
    assert type(exc).__name__ in err.detail


def test_detail_redacts_api_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSECRET123456")
    err = classify_error("gemini", RuntimeError("bad key AIzaSECRET123456 used"))
    assert "AIzaSECRET123456" not in err.detail
    assert "***" in err.detail


def test_file_too_large_is_caught_before_calling(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    monkeypatch.setitem(extractor.PROVIDER_INFO, "gemini",
                        extractor.ProviderInfo("GEMINI_API_KEY", "GEMINI_MODEL", "m", 10, 10))
    called = []
    monkeypatch.setitem(extractor._PROVIDER_FUNCS, "gemini", lambda *a: called.append(a))
    big = tmp_path / "big.png"
    big.write_bytes(b"x" * 11)
    with pytest.raises(ExtractorError) as exc:
        extract(str(big))
    assert exc.value.kind == "too_large"
    assert "الحد لدى gemini" in str(exc.value)
    assert called == []


def test_anthropic_image_limit_is_5mb(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-test")
    big = tmp_path / "big.jpg"
    big.write_bytes(b"x" * (5 * extractor.MB + 1))
    with pytest.raises(ExtractorError) as exc:
        extract(str(big))
    assert exc.value.kind == "too_large"


def test_sdk_error_end_to_end_is_logged_with_detail(monkeypatch, png, caplog):
    from google import genai

    class Client:
        def __init__(self, api_key):
            self.models = SimpleNamespace(generate_content=self._fail)

        def _fail(self, **_):
            raise _gemini_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded for free tier")

    monkeypatch.setattr(genai, "Client", Client)
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    with caplog.at_level(logging.ERROR, logger="balady_watch.extractor"):
        with pytest.raises(ExtractorError) as exc:
            extract(str(png))
    assert exc.value.kind == "rate_limit"
    assert "Quota exceeded for free tier" in exc.value.detail
    record = caplog.records[-1]
    assert "kind=rate_limit" in record.getMessage()
    assert "Quota exceeded for free tier" in record.getMessage()
    assert record.exc_info is not None


def test_config_errors_have_kind_and_detail(monkeypatch, png):
    with pytest.raises(ExtractorError) as exc:
        extract(str(png))
    assert exc.value.kind == "config" and "GEMINI_API_KEY" in exc.value.detail
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ExtractorError) as exc:
        extract(str(png))
    assert exc.value.kind == "config"


# --- test-llm ---

def test_check_provider_ok(monkeypatch):
    seen = {}

    def fake(data, mime, prompt):
        seen.update(mime=mime, prompt=prompt, data=data)
        return '{"ok": true}'

    monkeypatch.setitem(extractor._PROVIDER_FUNCS, "gemini", fake)
    r = check_provider()
    assert r.ok and r.provider == "gemini" and r.model == "gemini-3.8-flash"
    assert seen["mime"] == "image/png" and seen["data"].startswith(b"\x89PNG")
    assert seen["prompt"] == PROBE_PROMPT


def test_check_provider_failure(monkeypatch):
    def fake(*_):
        raise _gemini_error(404, "NOT_FOUND", "models/x is not found")

    monkeypatch.setitem(extractor._PROVIDER_FUNCS, "gemini", fake)
    r = check_provider()
    assert not r.ok
    assert r.kind == "model_not_found"
    assert "HTTP 404" in r.detail


def test_cli_test_llm_ok(monkeypatch):
    monkeypatch.setitem(extractor._PROVIDER_FUNCS, "gemini", lambda *_: '{"ok": true}')
    result = CliRunner().invoke(cli.cli, ["test-llm"])
    assert result.exit_code == 0, result.output
    assert "يعمل بالنموذج" in result.output


def test_cli_test_llm_failure_shows_reason_and_detail(monkeypatch):
    def fake(*_):
        raise _gemini_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.")

    monkeypatch.setitem(extractor._PROVIDER_FUNCS, "gemini", fake)
    result = CliRunner().invoke(cli.cli, ["test-llm"])
    assert result.exit_code == 1
    assert "لا يعمل" in result.output
    assert "GEMINI_API_KEY" in result.output
    assert "API key not valid" in result.output  # technical detail


def test_cli_test_llm_missing_key():
    result = CliRunner().invoke(cli.cli, ["test-llm"])
    assert result.exit_code == 1
    assert "GEMINI_API_KEY غير مضبوط" in result.output
