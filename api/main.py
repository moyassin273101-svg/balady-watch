"""Balady Watch HTTP API.

Run: uvicorn api.main:app --reload
"""
import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import extractor
from app.models import Branch, License, RenewalJob, SessionLocal, init_db
from app.services.checks import run_checks
from app.services.licenses import ExtractionError, create_from_extraction
from app.tenancy import current_tenant

from .schemas import (AlertOut, BranchOut, CheckResult, LicenseOut, RenewalJobOut,
                      UploadResult)

log = logging.getLogger("balady_watch.api")

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
ALLOWED_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

LicenseStatus = Literal["active", "renewing", "expired"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Balady Watch API", version="0.1.0", lifespan=lifespan)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _license_out(lic: License) -> LicenseOut:
    return LicenseOut(
        id=lic.id, branch_id=lic.branch_id, branch_code=lic.branch.code, type=lic.type,
        number=lic.number, issue_date=lic.issue_date, expiry_date=lic.expiry_date,
        status=lic.status, days_left=lic.days_left(),
    )


@app.get("/branches", response_model=list[BranchOut])
def list_branches(db: Session = Depends(get_db)) -> list[Branch]:
    # Tenant from settings until P1 PR 3 resolves it from the signed-in user.
    return db.query(Branch).filter(Branch.tenant_id == current_tenant()).order_by(Branch.code).all()


@app.get("/licenses", response_model=list[LicenseOut])
def list_licenses(status: LicenseStatus | None = None,
                  db: Session = Depends(get_db)) -> list[LicenseOut]:
    q = db.query(License).filter(License.tenant_id == current_tenant())
    if status:
        q = q.filter(License.status == status)
    return [_license_out(l) for l in q.order_by(License.expiry_date).all()]


@app.post("/licenses/upload", response_model=UploadResult, status_code=201)
def upload_license(branch_code: str = Form(...), file: UploadFile = File(...),
                   db: Session = Depends(get_db)) -> UploadResult:
    branch = db.query(Branch).filter_by(tenant_id=current_tenant(), code=branch_code).first()
    if not branch:
        raise HTTPException(404, detail=f"الفرع {branch_code} غير موجود")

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
def check(db: Session = Depends(get_db)) -> CheckResult:
    alerts = run_checks(db)
    queued = db.query(RenewalJob).filter_by(tenant_id=current_tenant(), status="queued").count()
    return CheckResult(alerts=[AlertOut.model_validate(a) for a in alerts],
                       renewal_jobs_queued=queued)


@app.get("/renewal-jobs", response_model=list[RenewalJobOut], deprecated=True,
         summary="Legacy MVP renewal queue (read-only; replaced by Cases in P2)")
def list_renewal_jobs(status: str | None = None,
                      db: Session = Depends(get_db)) -> list[RenewalJobOut]:
    q = db.query(RenewalJob, License, Branch).join(
        License, RenewalJob.license_id == License.id).join(Branch, License.branch_id == Branch.id)
    q = q.filter(RenewalJob.tenant_id == current_tenant())
    if status:
        q = q.filter(RenewalJob.status == status)
    return [
        RenewalJobOut(id=j.id, license_id=j.license_id, branch_code=b.code,
                      license_type=l.type, status=j.status, created_at=j.created_at)
        for j, l, b in q.order_by(RenewalJob.created_at).all()
    ]
