"""Extract license data from a certificate image/PDF using Claude Vision."""
import base64
import json
import mimetypes
import os
from pathlib import Path

import anthropic

MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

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


def extract(file_path: str) -> dict:
    path = Path(file_path)
    data = base64.standard_b64encode(path.read_bytes()).decode()
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"

    if mime == "application/pdf":
        block = {"type": "document",
                 "source": {"type": "base64", "media_type": mime, "data": data}}
    else:
        block = {"type": "image",
                 "source": {"type": "base64", "media_type": mime, "data": data}}

    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": [block, {"type": "text", "text": PROMPT}]}],
    )
    text = resp.content[0].text.strip()
    if text.startswith("```"):
        text = text.split("```")[1].removeprefix("json").strip()
    return json.loads(text)
