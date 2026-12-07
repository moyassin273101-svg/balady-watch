"""Extract license data from a certificate image/PDF with a vision LLM.

Provider is chosen by LLM_PROVIDER (default: gemini):
  gemini     google-genai SDK, GEMINI_API_KEY, model GEMINI_MODEL
  anthropic  anthropic SDK, ANTHROPIC_API_KEY, model CLAUDE_MODEL
  ollama     local Ollama at OLLAMA_HOST, model OLLAMA_MODEL (PDF page 1 is
             rendered to PNG because Ollama accepts images only)

All providers get the same prompt and must return the same JSON shape.
Any failure raises ExtractorError: an Arabic user-facing message, a `kind`
(see ERROR_KINDS) and a technical `detail` (secrets redacted) that is logged.
"""
import base64
import io
import json
import logging
import mimetypes
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger("balady_watch.extractor")

_PROMPT_TEMPLATE = """أنت خبير في التراخيص الحكومية السعودية.
استخرج بيانات الشهادة المرفقة وأرجع JSON فقط بهذا الشكل:
{{
  "type": "{types}",
  "number": "رقم الرخصة",
  "issue_date": "YYYY-MM-DD",
  "expiry_date": "YYYY-MM-DD",
  "branch_name": "اسم المنشأة/الفرع",
  "city": "المدينة",
  "municipality": "الأمانة/البلدية",
  "confidence": 0.0,
  "uncertain_fields": ["أسماء الحقول التي لست متأكدًا من قراءتها"]
}}
{portals}- حوّل التواريخ الهجرية إلى ميلادية.
- لو حقل غير موجود ضع null.
- ضع في uncertain_fields أي حقل النص فيه غير واضح أو التاريخ تحويله غير مؤكد.
"""


def build_prompt() -> str:
    """The extraction prompt: asset kinds and each portal's certificate hints come from the
    Portal Adapters (app.portals), so a new portal needs no change here."""
    from app.portals.registry import asset_kinds, extraction_prompt_lines
    lines = extraction_prompt_lines()
    portals = ("أنواع الشهادات:\n" + "\n".join(lines) + "\n") if lines else ""
    return _PROMPT_TEMPLATE.format(types=" | ".join(asset_kinds()), portals=portals)

PROBE_PROMPT = 'This is a connectivity test. Reply with exactly this JSON and nothing else: {"ok": true}'

PROVIDERS: tuple[str, ...] = ("gemini", "anthropic", "ollama")
DEFAULT_PROVIDER = "gemini"
SUPPORTED_MIME: frozenset[str] = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif"})
MAX_TOKENS = 1024
OLLAMA_TIMEOUT_S = 300.0
MB = 1024 * 1024


@dataclass(frozen=True)
class ProviderInfo:
    key_var: str | None
    model_var: str
    default_model: str
    max_bytes: int              # whole file, sent inline
    max_image_bytes: int        # per image (Anthropic is stricter for images)


PROVIDER_INFO: dict[str, ProviderInfo] = {
    "gemini": ProviderInfo("GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.8-flash", 20 * MB, 20 * MB),
    "anthropic": ProviderInfo("ANTHROPIC_API_KEY", "CLAUDE_MODEL", "claude-sonnet-5-5", 32 * MB, 5 * MB),
    "ollama": ProviderInfo(None, "OLLAMA_MODEL", "qwen2.5vl", 20 * MB, 20 * MB),
}

ERROR_KINDS: tuple[str, ...] = (
    "config", "auth", "model_not_found", "rate_limit", "too_large",
    "unavailable", "bad_response", "unsupported_file", "unknown",
)


class ExtractorError(RuntimeError):
    """Extraction failed. str(e) is user-facing Arabic; `detail` is technical."""

    def __init__(self, message: str, *, kind: str = "unknown", detail: str = "") -> None:
        super().__init__(message)
        self.kind = kind
        self.detail = detail


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def current_provider() -> str:
    return (_env("LLM_PROVIDER") or DEFAULT_PROVIDER).lower()


def current_model(provider: str | None = None) -> str:
    info = PROVIDER_INFO.get(provider or current_provider())
    return (_env(info.model_var) or info.default_model) if info else ""


def _redact(text: str) -> str:
    """Remove any configured API key values from a technical message."""
    for info in PROVIDER_INFO.values():
        secret = _env(info.key_var) if info.key_var else ""
        if len(secret) >= 6:
            text = text.replace(secret, "***")
    return text


def _ollama_host() -> str:
    return (_env("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")


# --- providers: (file bytes, mime, prompt) -> raw model text ----------------------

def _require_key(provider: str) -> str:
    var = PROVIDER_INFO[provider].key_var
    key = _env(var) if var else ""
    if var and not key:
        raise ExtractorError(f"{var} غير مضبوط في ملف .env", kind="config",
                             detail=f"environment variable {var} is empty or missing")
    return key


def _call_gemini(data: bytes, mime: str, prompt: str) -> str:
    key = _require_key("gemini")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    resp = client.models.generate_content(
        model=current_model("gemini"),
        contents=[types.Part.from_bytes(data=data, mime_type=mime), prompt],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=MAX_TOKENS,
            temperature=0,
        ),
    )
    return resp.text or ""


def _call_anthropic(data: bytes, mime: str, prompt: str) -> str:
    _require_key("anthropic")
    import anthropic

    b64 = base64.standard_b64encode(data).decode()
    kind = "document" if mime == "application/pdf" else "image"
    block = {"type": kind, "source": {"type": "base64", "media_type": mime, "data": b64}}
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=current_model("anthropic"),
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": [block, {"type": "text", "text": prompt}]}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _pdf_first_page_png(data: bytes) -> bytes:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
        image = pdf[0].render(scale=2).to_pil()
    except Exception as e:
        raise ExtractorError("تعذّر قراءة ملف الـ PDF — جرّب ترفع صورة للشهادة",
                             kind="unsupported_file", detail=f"{type(e).__name__}: {e}") from e
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _call_ollama(data: bytes, mime: str, prompt: str) -> str:
    if mime == "application/pdf":
        data = _pdf_first_page_png(data)
    resp = httpx.post(
        f"{_ollama_host()}/api/chat",
        json={
            "model": current_model("ollama"),
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": prompt,
                          "images": [base64.standard_b64encode(data).decode()]}],
        },
        timeout=OLLAMA_TIMEOUT_S,
    )
    resp.raise_for_status()
    return resp.json().get("message", {}).get("content", "")


_PROVIDER_FUNCS: dict[str, Callable[[bytes, str, str], str]] = {
    "gemini": _call_gemini,
    "anthropic": _call_anthropic,
    "ollama": _call_ollama,
}


# --- error classification ------------------------------------------------------

def _status_code(exc: Exception) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def _technical_detail(exc: Exception) -> str:
    parts = [f"{type(exc).__name__}: {exc}"]
    response = getattr(exc, "response", None)
    if isinstance(response, httpx.Response):
        try:
            parts.append(f"response body: {response.text[:1000]}")
        except Exception:  # streaming/closed responses
            pass
    return _redact("\n".join(parts))


_AUTH_HINTS = ("api key not valid", "api_key_invalid", "invalid api key", "invalid x-api-key",
               "authentication", "unauthenticated", "permission denied")
_SIZE_HINTS = ("too large", "exceeds the maximum", "payload size", "request entity",
               "maximum allowed size", "file size")
_MODEL_HINTS = ("model not found", "is not found", "not supported for generatecontent",
                "unknown model")


def classify_error(provider: str, exc: Exception) -> ExtractorError:
    """Map a provider/SDK/HTTP exception to an ExtractorError with an Arabic reason."""
    code = _status_code(exc)
    text = str(exc).lower()
    info = PROVIDER_INFO[provider]
    model = current_model(provider)
    detail = _technical_detail(exc)
    if code is not None:
        detail = f"HTTP {code}\n{detail}"

    def err(message: str, kind: str) -> ExtractorError:
        return ExtractorError(message, kind=kind, detail=detail)

    if isinstance(exc, httpx.ConnectError) and provider == "ollama":
        return err(f"Ollama مش شغال على {_ollama_host()} — شغّله بـ: ollama serve", "unavailable")
    if isinstance(exc, (httpx.TimeoutException, TimeoutError)) or "timed out" in text:
        return err(f"{provider} اتأخر في الرد (timeout) — حاول تاني أو جرّب ملف أصغر", "unavailable")
    if code in (401, 403) or (code == 400 and any(h in text for h in _AUTH_HINTS)):
        var = info.key_var or "OLLAMA_HOST"
        return err(f"مفتاح {var} غلط أو مش مفعّل أو ملوش صلاحية — راجعه في .env", "auth")
    if code == 404 or any(h in text for h in _MODEL_HINTS):
        hint = f"نزّله بـ: ollama pull {model}" if provider == "ollama" else f"غيّر {info.model_var} في .env"
        return err(f"الموديل {model} مش موجود أو مش متاح لحسابك — {hint}", "model_not_found")
    if code == 429 or "resource_exhausted" in text or "quota" in text or "rate limit" in text:
        return err("تجاوزت حد الطلبات أو الحصة المجانية (429) — استنى دقيقة وحاول تاني، "
                   "أو راجع حدود خطتك عند المزوّد", "rate_limit")
    if code == 413 or any(h in text for h in _SIZE_HINTS):
        return err(f"الملف كبير على {provider} — صغّر الصورة أو ارفع صفحة واحدة بس", "too_large")
    if code is not None and code >= 500:
        return err(f"خدمة {provider} مش متاحة دلوقتي ({code}) — حاول بعد شوية", "unavailable")
    if isinstance(exc, (httpx.TransportError, ConnectionError)) or "connection" in text:
        return err(f"مفيش اتصال بـ {provider} — اتأكد من النت وحاول تاني", "unavailable")
    return err(f"تعذّر قراءة الشهادة عن طريق {provider} — حاول مرة أخرى", "unknown")


# --- shared pipeline -------------------------------------------------------------

def parse_json(text: str) -> dict:
    """Parse the model reply: plain JSON, fenced ```json, or JSON inside prose."""
    t = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", t, re.DOTALL)
    if fenced:
        t = fenced.group(1).strip()
    if not t.startswith("{"):
        start, end = t.find("{"), t.rfind("}")
        t = t[start:end + 1] if start != -1 and end > start else t
    detail = f"model reply (first 500 chars):\n{text[:500]}"
    try:
        data = json.loads(t)
    except json.JSONDecodeError:
        raise ExtractorError("رد الموديل مش JSON صالح — حاول تاني",
                             kind="bad_response", detail=detail) from None
    if not isinstance(data, dict):
        raise ExtractorError("رد الموديل مش JSON صالح — حاول تاني",
                             kind="bad_response", detail=detail)
    return data


def _check_size(provider: str, data: bytes, mime: str) -> None:
    info = PROVIDER_INFO[provider]
    limit = info.max_image_bytes if mime.startswith("image/") else info.max_bytes
    if len(data) > limit:
        raise ExtractorError(
            f"الملف كبير ({len(data) / MB:.1f} ميجا) — الحد لـ {provider} هو "
            f"{limit / MB:.0f} ميجا. صغّر الصورة أو ارفع صفحة واحدة بس",
            kind="too_large", detail=f"{len(data)} bytes > limit {limit} bytes ({mime})")


def _run(provider: str, data: bytes, mime: str, prompt: str) -> str:
    call = _PROVIDER_FUNCS.get(provider)
    if call is None:
        raise ExtractorError(
            f"LLM_PROVIDER غير معروف: {provider} — القيم المتاحة: {' | '.join(PROVIDERS)}",
            kind="config", detail=f"LLM_PROVIDER={provider!r}")
    _check_size(provider, data, mime)
    try:
        return call(data, mime, prompt)
    except ExtractorError:
        raise
    except Exception as e:
        raise classify_error(provider, e) from e


def _log_failure(action: str, provider: str, e: ExtractorError) -> None:
    log.error("%s failed: provider=%s model=%s kind=%s reason=%s\n%s",
              action, provider, current_model(provider), e.kind, e, e.detail,
              exc_info=e.__cause__ is not None)


def extract(file_path: str) -> dict:
    """Read a certificate file and return the extracted fields as a dict."""
    provider = current_provider()
    path = Path(file_path)
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    try:
        if mime not in SUPPORTED_MIME:
            raise ExtractorError("نوع الملف غير مدعوم — ارفع PDF أو صورة (PNG/JPG/WEBP)",
                                 kind="unsupported_file", detail=f"mime={mime} file={path.name}")
        return parse_json(_run(provider, path.read_bytes(), mime, build_prompt()))
    except ExtractorError as e:
        _log_failure(f"extract({path.name})", provider, e)
        raise


# --- connectivity check (python cli.py test-llm) ----------------------------------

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
                         f"{provider} شغال بالموديل {model}")
