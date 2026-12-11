"""Balady Watch HTTP API.

Run: uvicorn api.main:app --reload
"""
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app import extractor
from app.db import engine
from app.llm_startup import check_llm_config
from app.models import Branch, License, Region, RenewalJob, init_db
from app.runtime import refuse_sqlite
from app.services.access import Principal
from app.services.checks import run_daily
from app.services.licenses import ExtractionError, create_from_extraction
from app.services.storage import StorageConfigError
from app.services.templates import TemplateMismatchError

from .admin import router as admin_router
from .admin_robots import router as admin_robots_router
from .cases import TOTAL_HEADER
from .cases import router as cases_router
from .deps import FORBIDDEN, get_db, get_principal, require, require_global
from .failsafe import InternalErrorMiddleware, docs_urls
from .limits import BodyCapMiddleware
from .robots import callbacks as robot_callbacks
from .robots import router as robots_router
from .robots import web_origins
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
from .stream import router as stream_router
from .tasks import router as tasks_router

log = logging.getLogger("balady_watch.api")

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
ALLOWED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

LicenseStatus = Literal["active", "renewing", "expired"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    refuse_sqlite(engine.dialect.name)
    check_https()
    check_llm_config()          # production without an LLM, or the offline fake outside local/test
    init_db()
    yield


def check_https() -> None:
    """APP_ENV=production serves over HTTPS only (Robot JS pages and robot callbacks)."""
    from app.services.robots import insecure_urls, rpa_settings
    if os.getenv("APP_ENV", "development") != "production":
        return
    bad = insecure_urls([*web_origins(), rpa_settings().callback_base_url])
    if bad:
        raise RuntimeError(f"APP_ENV=production needs HTTPS URLs, got: {', '.join(bad)} "
                           "(WEB_ORIGINS, RPA_CALLBACK_BASE_URL)")


app = FastAPI(title="Balady Watch API", version="0.1.0", lifespan=lifespan, debug=False,
              **docs_urls())


def _openapi() -> dict:
    """The generated schema: every error status documented (api/errors.py), the case
    stream's events as a clean union."""
    from .errors import document_errors
    from .stream import event_stream_schema
    if app.openapi_schema is None:
        app.openapi_schema = event_stream_schema(document_errors(_generate_openapi(),
                                                                 app.routes))
    return app.openapi_schema


STORAGE_UNAVAILABLE = "تخزين الملفات غير متاح حاليًا لخلل في الإعداد؛ يُرجى إبلاغ مسؤول النظام."


@app.exception_handler(StorageConfigError)
async def _storage_unavailable(_request: Request, error: StorageConfigError) -> JSONResponse:
    """S3 fails closed (app/services/storage.py): the request is refused with 503 and nothing
    is saved (the request's transaction is never committed). The missing variables go to
    the log, not to the user; a robot callback gets 503 and may retry."""
    log.error("file storage refused: %s", error)
    return JSONResponse(status_code=503, content={"detail": STORAGE_UNAVAILABLE})


_generate_openapi = app.openapi
app.openapi = _openapi  # type: ignore[method-assign]
# Endpoints without a Keycloak token (robot callbacks, the tab beacon): cap the body before
# it is parsed, so an anonymous caller cannot send an unbounded upload.
app.add_middleware(BodyCapMiddleware)
# Rule 9: an uncaught exception is a 500 with an Arabic message and a request id, never a trace.
app.add_middleware(InternalErrorMiddleware)
app.include_router(admin_router)
app.include_router(admin_robots_router)
app.include_router(cases_router)
app.include_router(robots_router)
app.include_router(tasks_router)
app.include_router(stream_router)
app.include_router(robot_callbacks)
# The web app (web/) calls the API from the browser; lists return X-Total-Count.
app.add_middleware(
    CORSMiddleware,
    allow_origins=web_origins(),
    allow_methods=["*"], allow_headers=["*"], expose_headers=[TOTAL_HEADER],
)

# Every endpoint needs a Keycloak access token (Authorization: Bearer ...). What the user
# may do comes from their roles in the platform DB (Casbin), limited to their scope.


def _license_out(lic: License) -> LicenseOut:
    return LicenseOut(
        id=lic.id, branch_id=lic.branch_id, branch_code=lic.branch.code, type=lic.type,
        number=lic.number, issue_date=lic.issue_date, expiry_date=lic.expiry_date,
        status=lic.status, days_left=lic.days_left(),
    )


@app.get("/me", response_model=MeOut, tags=["auth"])
def me(principal: Principal = Depends(get_principal)) -> MeOut:
    """The signed-in user, their roles (with scope) and resulting permissions."""
    return MeOut(id=principal.user_id, email=principal.email,
                 display_name=principal.display_name, tenant_id=principal.tenant_id,
                 roles=[GrantOut(id=g.id, role=g.role, scope_type=g.scope_type,
                                 scope_code=g.scope_code) for g in principal.grants],
                 permissions=principal.permissions())


@app.get("/regions", response_model=list[RegionOut])
def list_regions(principal: Principal = Depends(require("regions", "read")),
                 db: Session = Depends(get_db)) -> list[Region]:
    q = db.query(Region).filter(Region.tenant_id == principal.tenant_id)
    scope = principal.region_scope("regions", "read")
    if scope is not None:
        q = q.filter(Region.id.in_(scope))
    return q.order_by(Region.code).all()


@app.get("/branches", response_model=list[BranchOut])
def list_branches(principal: Principal = Depends(require("branches", "read")),
                  db: Session = Depends(get_db)) -> list[Branch]:
    q = db.query(Branch).filter(Branch.tenant_id == principal.tenant_id)
    scope = principal.branch_scope("branches", "read")
    if scope is not None:
        q = q.filter(Branch.id.in_(scope))
    return q.order_by(Branch.code).all()


@app.get("/licenses", response_model=list[LicenseOut])
def list_licenses(status: LicenseStatus | None = None,
                  principal: Principal = Depends(require("assets", "read")),
                  db: Session = Depends(get_db)) -> list[LicenseOut]:
    q = db.query(License).filter(License.tenant_id == principal.tenant_id)
    scope = principal.branch_scope("assets", "read")
    if scope is not None:
        q = q.filter(License.branch_id.in_(scope))
    if status:
        q = q.filter(License.status == status)
    return [_license_out(l) for l in q.order_by(License.expiry_date).all()]


@app.post("/licenses/upload", response_model=UploadResult, status_code=201)
def upload_license(branch_code: str = Form(...), file: UploadFile = File(...),
                   principal: Principal = Depends(require("assets", "create")),
                   db: Session = Depends(get_db)) -> UploadResult:
    branch = db.query(Branch).filter_by(tenant_id=principal.tenant_id, code=branch_code).first()
    # A branch outside the user's scope looks the same as a missing one.
    if not branch or not principal.can("branches", "read", branch.id):
        raise HTTPException(404, detail=f"الفرع {branch_code} غير موجود")
    if not principal.can("assets", "create", branch.id):
        raise HTTPException(403, detail=FORBIDDEN)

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

    try:
        data = extractor.extract(str(saved))
    except extractor.ExtractorError as e:
        status = {"rate_limit": 429, "too_large": 413, "unsupported_file": 415}.get(e.kind, 502)
        raise HTTPException(status, detail=str(e)) from None
    except Exception:
        log.exception("unexpected extractor failure")
        raise HTTPException(502, detail="تعذّر قراءة الشهادة بالذكاء الاصطناعي — حاول مرة أخرى") from None

    try:
        lic = create_from_extraction(db, branch, data, source_file=str(saved))
    except ExtractionError as e:
        raise HTTPException(422, detail=str(e)) from None
    return UploadResult(license=_license_out(lic), extracted=data)


@app.post("/check", response_model=CheckResult)
def check(principal: Principal = Depends(require_global("checks", "run")),
          db: Session = Depends(get_db)) -> CheckResult:
    try:
        alerts, opened = run_daily(db, tenant_id=principal.tenant_id)
    except TemplateMismatchError:
        log.exception("stored workflow template differs from app/templates.py")
        raise HTTPException(500, detail="قالب التجديد في قاعدة البيانات مختلف عن الكود — "
                                        "أبلغ فريق التطوير") from None
    queued = db.query(RenewalJob).filter_by(tenant_id=principal.tenant_id,
                                            status="queued").count()
    return CheckResult(alerts=[AlertOut.model_validate(a) for a in alerts],
                       renewal_jobs_queued=queued, cases_opened=len(opened))


@app.get("/renewal-jobs", response_model=list[RenewalJobOut], deprecated=True,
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
