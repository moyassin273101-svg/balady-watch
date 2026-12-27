"""People's uploads to a case (POST /documents, P2.5): the evidence of a human task.
PDF, JPEG, PNG or WEBP, at most 10 MB, recognised by the file's first bytes (the declared
content type is not trusted). Stored in S3 under the case; audited."""
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Case, Document
from app.services import audit
from app.services.access import Principal
from app.services.storage import get_storage
from app.timeutil import utc_now

MAX_BYTES = 10 * 1024 * 1024
# What a person may upload; robot files (license_pdf, ...) are written by the RPA Bridge only.
PERSON_KINDS: tuple[str, ...] = ("evidence", "lease_contract", "payment_receipt", "other",
                                 "portal_screenshot", "cd_certificate")    # renewal v5
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


class DocumentError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message, self.status = message, status


def sniff(data: bytes) -> tuple[str, str] | None:
    """(content type, extension) from the magic bytes, or None."""
    if data.startswith(b"%PDF-"):
        return "application/pdf", "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def upload(session: Session, principal: Principal, case_id: int, filename: str,
           data: bytes, kind: str | None = None, now: datetime | None = None) -> Document:
    """Store a person's file on a running case in their scope. Commits."""
    at = now or utc_now()
    tid = principal.tenant_id
    case = session.scalars(select(Case).join(Asset, Case.asset_id == Asset.id).where(
        Case.tenant_id == tid, Asset.tenant_id == tid, Case.id == case_id)).first()
    branch_id = case.asset.branch_id if case is not None else None
    if case is None or not principal.can("cases", "read", branch_id):
        raise DocumentError("هذه الحالة غير موجودة", 404)
    if not principal.can("documents", "create", branch_id):
        raise DocumentError("غير مسموح لك برفع مستندات على هذه الحالة", 403)
    if case.state not in ACTIVE_CASE_STATES:
        raise DocumentError("هذه الحالة مغلقة", 409)
    kind = (kind or "evidence").strip() or "evidence"
    if kind not in PERSON_KINDS:
        raise DocumentError(f"يجب أن يكون نوع المستند أحد: {', '.join(PERSON_KINDS)}", 422)
    if len(data) > MAX_BYTES:
        raise DocumentError("حجم الملف أكبر من 10 ميجابايت", 413)
    found = sniff(data)
    if found is None:
        raise DocumentError("يجب أن يكون نوع الملف PDF أو JPEG أو PNG أو WEBP", 415)
    content_type, ext = found
    name = (filename or f"file.{ext}").strip()[-255:] or f"file.{ext}"
    doc = Document(tenant_id=tid, case_id=case.id, kind=kind, s3_key="", filename=name,
                   content_type=content_type, size=len(data), uploaded_by=principal.user_id,
                   uploaded_at=at)
    session.add(doc)
    session.flush()
    safe = _SAFE.sub("_", name.rsplit(".", 1)[0])[:80] or "file"
    doc.s3_key = f"{tid}/cases/{case.id}/uploads/{doc.id}-{safe}.{ext}"
    get_storage().put(doc.s3_key, data, content_type)
    audit.record(session, tid, audit.Actor(principal.email, principal.user_id),
                 "document.upload", "document", doc.id,
                 after={"case_id": case.id, "kind": kind, "filename": name,
                        "content_type": content_type, "size": len(data)})
    session.commit()
    return doc
