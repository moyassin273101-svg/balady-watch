"""The core routes that predate the feature routers: the signed-in user, regions, branches,
licenses (list + certificate upload with LLM extraction), the daily check and the legacy
renewal queue. Mounted by api/versioning.py like every other router."""
import logging
import os
import uuid
from pathlib import Path
from typing import Literal, cast

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session, joinedload

from app import extractor
from app.models import Branch, License, Region, RenewalJob
from app.services import audit, daily_job
from app.services.access import Principal
from app.services.checks import run_daily
from app.services.licenses import ExtractionError, create_from_extraction
from app.services.supersede import SupersedeError
from app.services.templates import TemplateMismatchError

from .deps import FORBIDDEN, get_db, get_principal, require, require_global
from .schemas import (
    AlertOut,
    BranchOut,
    CheckResult,
    GrantOut,
    LicenseOut,
    MeOut,
    RegionOut,
    RenewalJobOut,
    UploadResult,
)

log = logging.getLogger("balady_watch.api")
router = APIRouter()

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
ALLOWED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

LicenseStatus = Literal["active", "renewing", "expired", "suspended", "cancelled",
                        "in_renewal"]

# Every endpoint needs a Keycloak access token (Authorization: Bearer ...). What the user
# may do comes from their roles in the platform DB (Casbin), limited to their scope.


def _license_out(lic: License) -> LicenseOut:
    return LicenseOut(
        id=lic.id, branch_id=lic.branch_id, branch_code=lic.branch.code, type=lic.type,
        number=lic.number, issue_date=lic.issue_date, expiry_date=lic.expiry_date,
        status=lic.status, days_left=lic.days_left(),
    )


@router.get("/me", response_model=MeOut, tags=["auth"])
def me(principal: Principal = Depends(get_principal)) -> MeOut:
    """The signed-in user, their roles (with scope) and resulting permissions."""
    return MeOut(id=principal.user_id, email=principal.email,
                 display_name=principal.display_name, tenant_id=principal.tenant_id,
                 roles=[GrantOut(id=g.id, role=g.role, scope_type=g.scope_type,
                                 scope_code=g.scope_code) for g in principal.grants],
                 permissions=principal.permissions())


@router.get("/regions", response_model=list[RegionOut])
def list_regions(principal: Principal = Depends(require("regions", "read")),
                 db: Session = Depends(get_db)) -> list[Region]:
    q = db.query(Region).filter(Region.tenant_id == principal.tenant_id)
    scope = principal.region_scope("regions", "read")
    if scope is not None:
        q = q.filter(Region.id.in_(scope))
    return q.order_by(Region.code).all()


@router.get("/branches", response_model=list[BranchOut])
def list_branches(principal: Principal = Depends(require("branches", "read")),
                  db: Session = Depends(get_db)) -> list[Branch]:
    """The active branches in the caller's scope (deactivated ones: /branches/details)."""
    q = db.query(Branch).options(joinedload(Branch.region)).filter(
        Branch.tenant_id == principal.tenant_id, Branch.is_active.is_(True))
    scope = principal.branch_scope("branches", "read")
    if scope is not None:
        q = q.filter(Branch.id.in_(scope))
    return q.order_by(Branch.code).all()


@router.get("/licenses", response_model=list[LicenseOut])
def list_licenses(status: LicenseStatus | None = None,
                  principal: Principal = Depends(require("assets", "read")),
                  db: Session = Depends(get_db)) -> list[LicenseOut]:
    q = db.query(License).filter(License.tenant_id == principal.tenant_id,
                                 License.superseded_at.is_(None))
    scope = principal.branch_scope("assets", "read")
    if scope is not None:
        q = q.filter(License.branch_id.in_(scope))
    if status:
        q = q.filter(License.status == status)
    return [_license_out(l) for l in q.order_by(License.expiry_date).all()]


def _upload_branch(db: Session, principal: Principal, branch_code: str) -> Branch:
    """A branch outside the user's scope looks the same as a missing one."""
    branch = db.query(Branch).filter_by(tenant_id=principal.tenant_id, code=branch_code).first()
    if not branch or not principal.can("branches", "read", cast(int, branch.id)):
        raise HTTPException(404, detail=f"الفرع {branch_code} غير موجود")
    if not principal.can("assets", "create", cast(int, branch.id)):
        raise HTTPException(403, detail=FORBIDDEN)
    return branch


@router.post("/licenses/upload", response_model=UploadResult, status_code=201,
             deprecated=True,
             summary="One-step certificate upload (replaced by POST /licenses/extract and "
                     "POST /licenses/drafts/{draft_id}/confirm; 409 when the branch already "
                     "has a current license of the kind)")
def upload_license(branch_code: str = Form(...), file: UploadFile = File(...),
                   principal: Principal = Depends(require("assets", "create")),
                   db: Session = Depends(get_db)) -> UploadResult:
    branch = _upload_branch(db, principal, branch_code)

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, detail="نوع الملف غير مدعوم — ارفع PDF أو صورة (PNG/JPG/WEBP)")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(400, detail="الملف فارغ")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, detail="حجم الملف أكبر من 20 ميجابايت")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    saved.write_bytes(content)

    db.rollback()       # no transaction or connection open while the extractor runs
    try:
        data = extractor.extract(str(saved))
    except extractor.ExtractorError as e:
        status = {"rate_limit": 429, "too_large": 413, "unsupported_file": 415}.get(e.kind, 502)
        raise HTTPException(status, detail=str(e)) from None
    except Exception:
        log.exception("unexpected extractor failure")
        raise HTTPException(502, detail="تعذّر قراءة الشهادة بالذكاء الاصطناعي — حاول مرة أخرى") from None

    branch = _upload_branch(db, principal, branch_code)       # checked again
    try:
        lic = create_from_extraction(db, branch, data, source_file=str(saved),
                                     actor=audit.actor_of(principal))
    except ExtractionError as e:
        raise HTTPException(422, detail=str(e)) from None
    except SupersedeError as e:
        raise HTTPException(409, detail=e.message) from None
    return UploadResult(license=_license_out(lic), extracted=data)


@router.post("/check", response_model=CheckResult)
def check(principal: Principal = Depends(require_global("checks", "run")),
          db: Session = Depends(get_db)) -> CheckResult:
    try:
        alerts, opened = run_daily(db, tenant_id=principal.tenant_id,
                                   actor=audit.actor_of(principal))
    except TemplateMismatchError:
        log.exception("stored workflow template differs from app/templates.py")
        raise HTTPException(500, detail="قالب التجديد في قاعدة البيانات مختلف عن الكود — "
                                        "أبلغ فريق التطوير") from None
    daily_job.check_stale(db, tenant_id=principal.tenant_id)   # a late scheduled job's alert
    queued = db.query(RenewalJob).filter_by(tenant_id=principal.tenant_id,
                                            status="queued").count()
    return CheckResult(alerts=[AlertOut.model_validate(a) for a in alerts],
                       renewal_jobs_queued=queued, cases_opened=len(opened))


@router.get("/renewal-jobs", response_model=list[RenewalJobOut], deprecated=True,
         summary="Legacy MVP renewal queue (read-only; replaced by Cases in P2)")
def list_renewal_jobs(status: str | None = None,
                      principal: Principal = Depends(require("legacy_jobs", "read")),
                      db: Session = Depends(get_db)) -> list[RenewalJobOut]:
    q = db.query(RenewalJob, License, Branch).join(
        License, RenewalJob.license_id == License.id).join(Branch, License.branch_id == Branch.id)
    q = q.filter(RenewalJob.tenant_id == principal.tenant_id)
    scope = principal.branch_scope("legacy_jobs", "read")
    if scope is not None:
        q = q.filter(Branch.id.in_(scope))
    if status:
        q = q.filter(RenewalJob.status == status)
    return [
        RenewalJobOut(id=j.id, license_id=j.license_id, branch_code=b.code,
                      license_type=l.type, status=j.status, created_at=j.created_at)
        for j, l, b in q.order_by(RenewalJob.created_at).all()
    ]
