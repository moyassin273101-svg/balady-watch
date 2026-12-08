"""Extractor tests: every provider mocked (no network, no real keys)."""
import base64
import json
from types import SimpleNamespace

import httpx
import pytest

from app import extractor
from app.extractor import ExtractorError, build_prompt, extract, parse_json

RESULT = {"type": "balady", "number": "4401", "issue_date": "2025-01-01",
          "expiry_date": "2027-01-01", "confidence": 0.9, "uncertain_fields": []}

PROVIDER_ENV = ("LLM_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY",
                "CLAUDE_MODEL", "OLLAMA_HOST", "OLLAMA_MODEL")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in PROVIDER_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def png(tmp_path):
    p = tmp_path / "cert.png"
    p.write_bytes(b"\x89PNG fake image bytes")
    return p


@pytest.fixture
def pdf(tmp_path):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument.new()
    doc.new_page(300, 200)
    p = tmp_path / "cert.pdf"
    doc.save(str(p))
    return p


# --- gemini (default) ---

class FakeGenaiClient:
    calls: list[dict] = []
    reply = json.dumps(RESULT)

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, *, model, contents, config):
        FakeGenaiClient.calls.append({"api_key": self.api_key, "model": model,
                                      "contents": contents, "config": config})
        return SimpleNamespace(text=FakeGenaiClient.reply)


@pytest.fixture
def fake_gemini(monkeypatch):
    from google import genai
    FakeGenaiClient.calls = []
    FakeGenaiClient.reply = json.dumps(RESULT)
    monkeypatch.setattr(genai, "Client", FakeGenaiClient)
    return FakeGenaiClient


def test_gemini_is_default_provider(monkeypatch, fake_gemini, png):
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    assert extract(str(png)) == RESULT
    call = fake_gemini.calls[0]
    assert call["api_key"] == "g-test"
    assert call["model"] == "gemini-3.8-flash"
    part, prompt = call["contents"]
    assert part.inline_data.mime_type == "image/png"
    assert part.inline_data.data == png.read_bytes()
    assert prompt == build_prompt()
    assert call["config"].response_mime_type == "application/json"


def test_gemini_sends_pdf_natively_and_model_override(monkeypatch, fake_gemini, pdf):
    monkeypatch.setenv("LLM_PROVIDER", "Gemini ")
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-custom")
    extract(str(pdf))
    call = fake_gemini.calls[0]
    assert call["model"] == "gemini-custom"
    assert call["contents"][0].inline_data.mime_type == "application/pdf"


def test_gemini_missing_key(fake_gemini, png):
    with pytest.raises(ExtractorError, match="GEMINI_API_KEY"):
        extract(str(png))
    assert fake_gemini.calls == []


def test_gemini_sdk_error_is_wrapped(monkeypatch, png):
    from google import genai

    class Boom:
        def __init__(self, api_key):
            self.models = SimpleNamespace(generate_content=self._fail)

        def _fail(self, **_):
            raise RuntimeError("503 overloaded")

    monkeypatch.setattr(genai, "Client", Boom)
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    with pytest.raises(ExtractorError, match="تعذّر قراءة الشهادة عن طريق gemini") as exc:
        extract(str(png))
    assert isinstance(exc.value.__cause__, RuntimeError)


def test_gemini_non_json_reply(monkeypatch, fake_gemini, png):
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    fake_gemini.reply = "sorry, I can't read this"
    with pytest.raises(ExtractorError, match="JSON"):
        extract(str(png))


# --- anthropic ---

def test_anthropic_provider(monkeypatch, pdf):
    import anthropic
    seen = {}

    class FakeAnthropic:
        def __init__(self):
            self.messages = SimpleNamespace(create=self._create)

        def _create(self, *, model, max_tokens, messages):
            seen.update(model=model, messages=messages)
            text = "```json\n" + json.dumps(RESULT) + "\n```"
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])

    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-test")
    assert extract(str(pdf)) == RESULT
    block, text = seen["messages"][0]["content"]
    assert block["type"] == "document"
    assert block["source"]["media_type"] == "application/pdf"
    assert text["text"] == build_prompt()
    assert seen["model"] == "claude-sonnet-5-5"


def test_anthropic_missing_key(monkeypatch, png):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    with pytest.raises(ExtractorError, match="ANTHROPIC_API_KEY"):
        extract(str(png))


# --- ollama ---

@pytest.fixture
def fake_ollama(monkeypatch):
    calls: list[dict] = []
    state = {"status": 200, "content": json.dumps(RESULT), "error": None}

    def fake_post(url, json, timeout):  # noqa: A002 - mirrors httpx.post
        calls.append({"url": url, "json": json, "timeout": timeout})
        if state["error"]:
            raise state["error"]
        return httpx.Response(state["status"], request=httpx.Request("POST", url),
                              json={"message": {"role": "assistant", "content": state["content"]}})

    monkeypatch.setattr(extractor.httpx, "post", fake_post)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    return SimpleNamespace(calls=calls, state=state)


def test_ollama_image(fake_ollama, png):
    assert extract(str(png)) == RESULT
    call = fake_ollama.calls[0]
    assert call["url"] == "http://localhost:11434/api/chat"
    body = call["json"]
    assert body["model"] == "qwen2.5vl"
    assert body["format"] == "json" and body["stream"] is False
    msg = body["messages"][0]
    assert msg["content"] == build_prompt()
    assert base64.b64decode(msg["images"][0]) == png.read_bytes()


def test_ollama_pdf_is_rendered_to_png(fake_ollama, pdf):
    extract(str(pdf))
    img = base64.b64decode(fake_ollama.calls[0]["json"]["messages"][0]["images"][0])
    assert img.startswith(b"\x89PNG")


def test_ollama_host_and_model_override(monkeypatch, fake_ollama, png):
    monkeypatch.setenv("OLLAMA_HOST", "http://gpu-box:11434/")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5vl:7b")
    extract(str(png))
    assert fake_ollama.calls[0]["url"] == "http://gpu-box:11434/api/chat"
    assert fake_ollama.calls[0]["json"]["model"] == "qwen2.5vl:7b"


def test_ollama_not_running(fake_ollama, png):
    fake_ollama.state["error"] = httpx.ConnectError("refused")
    with pytest.raises(ExtractorError, match="ollama serve"):
        extract(str(png))


def test_ollama_model_missing(fake_ollama, png):
    fake_ollama.state["status"] = 404
    with pytest.raises(ExtractorError, match="ollama pull qwen2.5vl"):
        extract(str(png))


def test_ollama_server_error_is_unavailable(fake_ollama, png):
    fake_ollama.state["status"] = 500
    with pytest.raises(ExtractorError, match="غير متاحة حاليًا") as exc:
        extract(str(png))
    assert exc.value.kind == "unavailable"
    assert "HTTP 500" in exc.value.detail


def test_ollama_corrupt_pdf(fake_ollama, tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(ExtractorError, match="PDF"):
        extract(str(bad))
    assert fake_ollama.calls == []


# --- shared behaviour ---

def test_unknown_provider(monkeypatch, png):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ExtractorError, match="gemini | anthropic | ollama"):
        extract(str(png))


def test_unsupported_file_type(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    f = tmp_path / "cert.docx"
    f.write_bytes(b"x")
    with pytest.raises(ExtractorError, match="نوع الملف"):
        extract(str(f))


@pytest.mark.parametrize("text", [
    json.dumps(RESULT),
    "```json\n" + json.dumps(RESULT) + "\n```",
    "```\n" + json.dumps(RESULT) + "\n```",
    "Here is the data:\n" + json.dumps(RESULT) + "\nDone.",
])
def test_parse_json_variants(text):
    assert parse_json(text) == RESULT


@pytest.mark.parametrize("text", ["", "no json here", "[1, 2]", "{broken"])
def test_parse_json_rejects_garbage(text):
    with pytest.raises(ExtractorError):
        parse_json(text)
