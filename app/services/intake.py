"""License intake by certificate upload, in two steps (docs/features/license-intake.md):

1. extract_draft: the file is checked by its first bytes and its size, read by the vision
   model, stored in S3 under a random server-made key, and kept as a LicenseDraft. Nothing
   is created.
2. confirm_draft: the draft's owner sends the fields they reviewed; the same rules as an
   imported row validate them; the license is created, the branch's current license of the
   kind is archived (app/services/supersede.py) and the file becomes the license's document.

Replacing a license that has a running case ends or moves that case, so it also needs
assets:update on the branch (the licensing manager), not only assets:create.

A draft is its uploader's (a tenant-wide admin may also confirm it): anyone else, another
branch scope or another tenant gets the same 404 as a missing draft. It expires after 24
hours. The file's content and the extracted values are never logged.
"""
import logging
import secrets
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import extractor, rules
from app.models import DRAFT_TTL, VERSIONED_EXCEPT, Asset, Branch, Document, LicenseDraft
from app.portals import asset_kinds
from app.services import audit, supersede
from app.services.access import Principal
from app.services.documents import sniff
from app.services.licenses import MAX_NUMBER, asset_fields, field_problems, uncertain_fields
from app.services.storage import get_storage
from app.timeutil import utc_now

log = logging.getLogger("balady_watch.intake")

MAX_BYTES = 20 * 1024 * 1024
CERTIFICATE = "license_certificate"          # documents.kind of a license's own file
NOT_FOUND = "هذه المسودة غير موجودة"
_STATUS = {"rate_limit": 429, "too_large": 413, "unsupported_file": 415}


class IntakeError(Exception):
    def __init__(self, message: str, status: int, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


@dataclass(frozen=True)
class Fields:
    """What the user confirmed."""
    kind: str
    number: str | None
    issue_date: date | None
    expiry_date: date
    case_action: str | None = None           # supersede.CASE_ACTIONS, when asked
    supersedes_asset_id: int | None = None   # kind "other" only: the document it replaces


INACTIVE_BRANCH = "هذا الفرع موقوف؛ لا تُضاف له تراخيص جديدة"


def branch_for(session: Session, principal: Principal, branch_code: str) -> Branch:
    """The branch the caller may add a license to. Out of scope looks like missing (404)."""
    branch = session.scalars(select(Branch).where(
        Branch.tenant_id == principal.tenant_id, Branch.code == branch_code)).first()
    if branch is None or not principal.can("branches", "read", branch.id):
        raise IntakeError("هذا الفرع غير موجود", 404)
    if not principal.can("assets", "create", branch.id):
        raise IntakeError("غير مسموح لك بإضافة تراخيص لهذا الفرع", 403)
    if not branch.is_active:
        raise IntakeError(INACTIVE_BRANCH, 409, "branch_inactive")
    return branch


def parse_iso(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _iso(value: object) -> str | None:
    parsed = parse_iso(value)
    return parsed.isoformat() if parsed else None


def certificate_id(session: Session, asset: Asset) -> int | None:
    """The id of the license's own certificate document (the newest)."""
    return session.scalars(select(Document.id).where(
        Document.tenant_id == asset.tenant_id, Document.asset_id == asset.id,
        Document.kind == CERTIFICATE).order_by(Document.id.desc())).first()


def normalize(data: dict, kind: str | None = None) -> dict[str, Any]:
    """The extractor's answer as the four reviewable fields: a known kind (the user's
    choice wins), a bounded number, ISO dates or null. Unreadable values become null and
    are listed in `uncertain_fields`."""
    raw = dict(data) if isinstance(data, dict) else {}
    found = kind or raw.get("type")
    number = str(raw["number"]).strip()[:MAX_NUMBER] if raw.get("number") else None
    fields = {"kind": found if found in asset_kinds() else "other", "number": number or None,
              "issue_date": _iso(raw.get("issue_date")),
              "expiry_date": _iso(raw.get("expiry_date"))}
    known = raw.get("type") if raw.get("type") in asset_kinds() else None
    unsure = uncertain_fields({**fields, "type": kind or known,
                               "confidence": raw.get("confidence"),
                               "uncertain_fields": raw.get("uncertain_fields")})
    if kind:
        unsure.discard("type")
    names = sorted("kind" if f == "type" else f for f in unsure)
    return {**fields, "uncertain_fields": names}


def _read(data: bytes, content_type: str) -> dict:
    try:
        return extractor.extract(data=data, mime=content_type)
    except extractor.ExtractorError as e:
        raise IntakeError(str(e), _STATUS.get(e.kind, 502)) from None
    except Exception:
        log.exception("unexpected extractor failure")
        raise IntakeError("تعذّرت قراءة الشهادة آليًا؛ يُرجى المحاولة مرة أخرى", 502) from None


def extract_draft(session: Session, principal: Principal, branch_code: str, filename: str,
                  data: bytes, kind: str | None = None,
                  now: datetime | None = None) -> LicenseDraft:
    """Step 1. Commits the draft; creates no license."""
    at = now or utc_now()
    branch = branch_for(session, principal, branch_code)
    if kind is not None and kind not in asset_kinds():
        raise IntakeError("نوع الترخيص غير معروف", 422)
    if not data:
        raise IntakeError("الملف فارغ", 400)
    if len(data) > MAX_BYTES:
        raise IntakeError("حجم الملف أكبر من 20 ميجابايت", 413)
    found = sniff(data)
    if found is None:
        raise IntakeError("يجب أن يكون نوع الملف PDF أو JPEG أو PNG أو WEBP", 415)
    content_type, ext = found
    # The extractor can take seconds (an LLM call): no transaction or connection stays open
    # meanwhile. The branch and the caller's permission are checked again after it.
    branch_id = branch.id
    session.rollback()
    extracted = normalize(_read(data, content_type), kind)
    branch = branch_for(session, principal, branch_code)
    if branch.id != branch_id:
        raise IntakeError("هذا الفرع غير موجود", 404)
    tid = principal.tenant_id
    key = f"{tid}/license-intake/{secrets.token_urlsafe(24)}.{ext}"
    get_storage().put(key, data, content_type)
    name = (filename or "").strip()[-255:] or f"certificate.{ext}"
    draft = LicenseDraft(tenant_id=tid, created_by=principal.user_id, branch_id=branch.id,
                         s3_key=key, filename=name, content_type=content_type,
                         size=len(data), extracted=extracted, created_at=at,
                         expires_at=at + DRAFT_TTL)
    session.add(draft)
    session.flush()
    audit.record(session, tid, audit.actor_of(principal), "license_draft.create",
                 "license_draft", draft.id,
                 after={"branch_id": branch.id, "content_type": content_type,
                        "size": len(data), "kind": extracted["kind"]})
    session.commit()
    return draft


def get_draft(session: Session, principal: Principal, draft_id: int,
              now: datetime | None = None, lock: bool = False) -> LicenseDraft:
    """The caller's draft: 404 when it is not theirs to see, 410 when it expired before it
    was confirmed. A confirmed draft is returned as it is (`confirmed_at` set): reading or
    confirming it again answers with what was saved (see `confirmed`)."""
    q = select(LicenseDraft).where(LicenseDraft.tenant_id == principal.tenant_id,
                                   LicenseDraft.id == draft_id)
    draft = session.scalars(q.with_for_update() if lock else q).first()
    mine = draft is not None and (draft.created_by == principal.user_id
                                  or principal.can("license_drafts", "manage"))
    if not mine or not principal.can("assets", "create", draft.branch_id):
        raise IntakeError(NOT_FOUND, 404)
    if draft.confirmed_at is None and draft.expires_at <= (now or utc_now()):
        raise IntakeError("انتهت صلاحية هذه المسودة؛ ارفع الشهادة من جديد", 410,
                          "draft_expired")
    return draft


def dependency_warnings(session: Session, tenant_id: str, branch_id: int) -> list[str]:
    """The Civil Defense rule for the branch's current Balady license, read again from the
    database (after a Balady or a Civil Defense license changed)."""
    session.expire_all()
    out: list[str] = []
    for lic in supersede.current_versions(session, tenant_id, branch_id, "balady"):
        out.extend(rules.check_dependencies(lic))
    return list(dict.fromkeys(out))


def confirmed(session: Session, draft: LicenseDraft) -> tuple[Asset, list[Asset]] | None:
    """What confirming the draft saved: (the license, the versions it archived), or None
    while the draft is still open."""
    if draft.confirmed_at is None:
        return None
    tid = draft.tenant_id
    asset = session.scalars(select(Asset).where(Asset.tenant_id == tid,
                                                Asset.id == draft.asset_id)).one()
    archived = session.scalars(select(Asset).where(
        Asset.tenant_id == tid, Asset.superseded_by_id == asset.id).order_by(Asset.id))
    return asset, list(archived)


def confirm_draft(session: Session, principal: Principal, draft_id: int, fields: Fields,
                  now: datetime | None = None) -> tuple[Asset, list[Asset], bool]:
    """Step 2: create the license from the reviewed fields, archive the one it replaces and
    attach the file. One transaction. Returns (the new license, the archived ones, True).
    Idempotent: a draft that is already confirmed changes nothing and returns what was
    saved with False, so a client that lost the first answer can ask again."""
    at = now or utc_now()
    tid = principal.tenant_id
    draft = get_draft(session, principal, draft_id, at, lock=True)
    saved = confirmed(session, draft)
    if saved is not None:
        session.rollback()               # releases the row lock; nothing was written
        return (*saved, False)
    number = (fields.number or "").strip() or None
    problems = field_problems(fields.kind, number, fields.issue_date, fields.expiry_date)
    if problems:
        raise IntakeError("؛ ".join(problems), 422)
    picked = fields.supersedes_asset_id
    if picked is not None and fields.kind not in VERSIONED_EXCEPT:
        raise IntakeError("اختيار المستند المستبدَل متاح للمستندات الأخرى فقط؛ الترخيص الجديد "
                          "يحل تلقائيًا محل الترخيص الحالي من النوع نفسه", 422)
    supersede.lock_branch(session, tid, draft.branch_id)
    if not session.get(Branch, draft.branch_id).is_active:
        raise IntakeError(INACTIVE_BRANCH, 409, "branch_inactive")
    if picked is not None and not supersede.current_versions(
            session, tid, draft.branch_id, fields.kind, picked_id=picked):
        raise IntakeError("المستند المراد استبداله غير موجود", 404)
    current = supersede.current_versions(session, tid, draft.branch_id, fields.kind,
                                         picked_id=picked)
    if any(a.number == number and a.expiry_date == fields.expiry_date for a in current):
        raise IntakeError("هذا الترخيص مسجَّل بالرقم وتاريخ الانتهاء نفسيهما", 409,
                          "license_unchanged")
    affected = supersede.plan(session, tid, draft.branch_id, fields.kind, fields.expiry_date,
                              picked_id=picked)
    if affected.case is not None and not principal.can("assets", "update", draft.branch_id):
        raise IntakeError(supersede.NOT_ALLOWED, 403)
    actor = audit.actor_of(principal)
    new = Asset(tenant_id=tid, branch_id=draft.branch_id, kind=fields.kind, number=number,
                issue_date=fields.issue_date, expiry_date=fields.expiry_date, status="active")
    session.add(new)
    session.flush()
    try:
        archived = supersede.supersede(
            session, new, actor, at, fields.case_action,
            may_settle=principal.can("assets", "update", draft.branch_id), picked_id=picked)
    except supersede.SupersedeError as e:
        raise IntakeError(e.message, e.status, e.code) from None
    doc = Document(tenant_id=tid, asset_id=new.id, kind=CERTIFICATE, s3_key=draft.s3_key,
                   filename=draft.filename, content_type=draft.content_type,
                   size=draft.size, uploaded_by=draft.created_by, uploaded_at=at,
                   extracted_json=draft.extracted)
    session.add(doc)
    draft.confirmed_at, draft.asset_id = at, new.id
    session.flush()
    audit.record(session, tid, actor, "asset.create", "asset", new.id,
                 after={**asset_fields(new), "source": "upload", "draft_id": draft.id,
                        "document_id": doc.id, "supersedes": [a.id for a in archived]})
    session.commit()
    return new, archived, True
