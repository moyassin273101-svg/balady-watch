"""Extract license data from a certificate image/PDF with a vision LLM.

Provider is chosen by LLM_PROVIDER (default: gemini):
  gemini     google-genai SDK, GEMINI_API_KEY, model GEMINI_MODEL
  anthropic  anthropic SDK, ANTHROPIC_API_KEY, model CLAUDE_MODEL
  ollama     local Ollama at OLLAMA_HOST, model OLLAMA_MODEL (PDF page 1 is
             rendered to PNG because Ollama accepts images only)

All providers get the same prompt and must return the same JSON shape.
Any failure raises ExtractorError with an Arabic, user-facing message.
"""
import base64
import io
import json
import mimetypes
import os
import re
from collections.abc import Callable
from pathlib import Path

import httpx

PROMPT = """أنت خبير في التراخيص الحكومية السعودية.
استخرج بيانات الشهادة المرفقة وأرجع JSON فقط بهذا الشكل:
{
  "type": "balady | civil_defense | commercial_register | signboard | other",
  "number": "رقم الرخصة",
  "issue_date": "YYYY-MM-DD",
  "expiry_date": "YYYY-MM-DD",
  "branch_name": "اسم المنشأة/الفرع",
  "city": "المدينة",
  "municipality": "الأمانة/البلدية",
  "confidence": 0.0,
  "uncertain_fields": ["أسماء الحقول التي لست متأكدًا من قراءتها"]
}
- حوّل التواريخ الهجرية إلى ميلادية.
- لو حقل غير موجود ضع null.
- ضع في uncertain_fields أي حقل النص فيه غير واضح أو التاريخ تحويله غير مؤكد.
"""

PROVIDERS: tuple[str, ...] = ("gemini", "anthropic", "ollama")
DEFAULT_PROVIDER = "gemini"
SUPPORTED_MIME: frozenset[str] = frozenset(
    {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif"})
MAX_TOKENS = 1024
OLLAMA_TIMEOUT_S = 300.0


class ExtractorError(RuntimeError):
    """Extraction failed. The message is user-facing (Arabic)."""


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def current_provider() -> str:
    return (_env("LLM_PROVIDER") or DEFAULT_PROVIDER).lower()


# --- providers: (file bytes, mime) -> raw model text ---------------------------

def _call_gemini(data: bytes, mime: str) -> str:
    key = _env("GEMINI_API_KEY")
    if not key:
        raise ExtractorError("GEMINI_API_KEY غير مضبوط في ملف .env")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    resp = client.models.generate_content(
        model=_env("GEMINI_MODEL") or "gemini-3.8-flash",
        contents=[types.Part.from_bytes(data=data, mime_type=mime), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=MAX_TOKENS,
            temperature=0,
        ),
    )
    return resp.text or ""


def _call_anthropic(data: bytes, mime: str) -> str:
    if not _env("ANTHROPIC_API_KEY"):
        raise ExtractorError("ANTHROPIC_API_KEY غير مضبوط في ملف .env")
    import anthropic

    b64 = base64.standard_b64encode(data).decode()
    kind = "document" if mime == "application/pdf" else "image"
    block = {"type": kind, "source": {"type": "base64", "media_type": mime, "data": b64}}
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=_env("CLAUDE_MODEL") or "claude-sonnet-5-5",
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": [block, {"type": "text", "text": PROMPT}]}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _pdf_first_page_png(data: bytes) -> bytes:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
        image = pdf[0].render(scale=2).to_pil()
    except Exception:
        raise ExtractorError("تعذّر قراءة ملف الـ PDF — جرّب ترفع صورة للشهادة") from None
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _call_ollama(data: bytes, mime: str) -> str:
    if mime == "application/pdf":
        data = _pdf_first_page_png(data)
    host = (_env("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
    model = _env("OLLAMA_MODEL") or "qwen2.5vl"
    try:
        resp = httpx.post(
            f"{host}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
                "messages": [{"role": "user", "content": PROMPT,
                              "images": [base64.standard_b64encode(data).decode()]}],
            },
            timeout=OLLAMA_TIMEOUT_S,
        )
    except httpx.ConnectError:
        raise ExtractorError(f"Ollama مش شغال على {host} — شغّله بـ: ollama serve") from None
    if resp.status_code == 404:
        raise ExtractorError(f"الموديل {model} مش موجود في Ollama — نزّله بـ: ollama pull {model}")
    resp.raise_for_status()
    return resp.json().get("message", {}).get("content", "")


_PROVIDER_FUNCS: dict[str, Callable[[bytes, str], str]] = {
    "gemini": _call_gemini,
    "anthropic": _call_anthropic,
    "ollama": _call_ollama,
}


# --- shared parsing ------------------------------------------------------------

def parse_json(text: str) -> dict:
    """Parse the model reply: plain JSON, fenced ```json, or JSON inside prose."""
    t = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", t, re.DOTALL)
    if fenced:
        t = fenced.group(1).strip()
    if not t.startswith("{"):
        start, end = t.find("{"), t.rfind("}")
        t = t[start:end + 1] if start != -1 and end > start else t
    try:
        data = json.loads(t)
    except json.JSONDecodeError:
        raise ExtractorError("رد الموديل مش JSON صالح — حاول تاني") from None
    if not isinstance(data, dict):
        raise ExtractorError("رد الموديل مش JSON صالح — حاول تاني")
    return data


def extract(file_path: str) -> dict:
    """Read a certificate file and return the extracted fields as a dict."""
    provider = current_provider()
    call = _PROVIDER_FUNCS.get(provider)
    if call is None:
        raise ExtractorError(
            f"LLM_PROVIDER غير معروف: {provider} — القيم المتاحة: {' | '.join(PROVIDERS)}")

    path = Path(file_path)
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if mime not in SUPPORTED_MIME:
        raise ExtractorError("نوع الملف غير مدعوم — ارفع PDF أو صورة (PNG/JPG/WEBP)")
    data = path.read_bytes()

    try:
        text = call(data, mime)
    except ExtractorError:
        raise
    except Exception as e:
        raise ExtractorError(f"تعذّر قراءة الشهادة عن طريق {provider} — حاول مرة أخرى") from e
    return parse_json(text)
