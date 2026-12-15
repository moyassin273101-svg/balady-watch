"""Excel import of licenses through the API (docs/features/license-intake.md, part 2):
upload for a preview, commit the valid rows, download the template. Thin layer over
app.services.import_plan and import_file."""
from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.models import LicenseImport
from app.services import import_file, import_plan
from app.services.access import Principal

from .audit_denied import audit_target
from .deps import get_db, require
from .errors import refusal
from .schemas_common import DbId
from .schemas_imports import ImportPreview, ImportResult

router = APIRouter(tags=["license import"])
ENVELOPE = 64 * 1024              # multipart boundaries around the file
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _fail(db: Session, error: Exception) -> HTTPException:
    """The service's refusal as an HTTP error (with its code, when it has one)."""
    db.rollback()
    return refusal(error.status, error.message, getattr(error, "code", None))


def _preview(batch: LicenseImport) -> dict:
    return {"import_id": batch.id, "filename": batch.filename,
            "created_at": batch.created_at, "expires_at": batch.expires_at,
            "counts": import_plan.counts(batch.plan), "rows": batch.plan}


@router.get("/imports/licenses/template", response_class=Response,
            responses={200: {"content": {XLSX: {}}, "description": "The .xlsx template"}})
def get_import_template(
        _principal: Principal = Depends(require("imports", "create"))) -> Response:
    """The empty Excel template with the expected header row."""
    return Response(import_file.template_bytes(), media_type=XLSX, headers={
        "Content-Disposition": 'attachment; filename="licenses-template.xlsx"'})


@router.post("/imports/licenses", response_model=ImportPreview, status_code=201)
def preview_license_import(request: Request, file: UploadFile = File(...),
                           principal: Principal = Depends(require("imports", "create")),
                           db: Session = Depends(get_db)) -> dict:
    """Upload an .xlsx (5 MB, 2000 rows) and get a preview: each row valid or not, with the
    reasons, and what the commit would do. **Nothing is written to licenses or branches.**
    Rows of branches outside the caller's scope are invalid; .xlsm and formulas are
    refused."""
    if int(request.headers.get("content-length") or 0) > import_file.MAX_BYTES + ENVELOPE:
        raise HTTPException(413, detail="حجم الملف أكبر من 5 ميجابايت")
    data = file.file.read(import_file.MAX_BYTES + 1)
    try:
        return _preview(import_plan.preview(db, principal, file.filename or "", data))
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None


@router.get("/imports/{import_id}", response_model=ImportPreview)
def get_license_import(import_id: DbId,
                       principal: Principal = Depends(require("imports", "create")),
                       db: Session = Depends(get_db)) -> dict:
    """The caller's own preview again (404 for anyone else's)."""
    try:
        return _preview(import_plan.get_import(db, principal, import_id))
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None


@router.post("/imports/{import_id}/commit", response_model=ImportResult)
def commit_license_import(request: Request, import_id: DbId,
                          principal: Principal = Depends(require("imports", "create")),
                          db: Session = Depends(get_db)) -> dict:
    """Write the preview's valid rows in one transaction: all of them or none. 409 when the
    data changed since the preview (upload again). Idempotent: committing a committed
    import again writes nothing and answers with the counts of its one commit."""
    audit_target(request, "import", import_id)
    try:
        return {"import_id": import_id,
                "counts": import_plan.commit(db, principal, import_id)}
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None
