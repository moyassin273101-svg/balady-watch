"""Branch management (docs/features/branches.md): create, read one, edit, deactivate, and
the master sheet import (preview -> commit). Thin layer over app.services.branches and
master_import. Branches: branches:manage, scoped; out of scope is 404; no delete. The
master sheet import: imports:create, like the license import, each row checked against
the caller's scope."""
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Branch, LicenseImport
from app.services import branches, import_file, import_plan, master_import
from app.services.access import Principal

from .audit_denied import audit_target
from .deps import get_db, require
from .errors import refusal
from .schemas_branches import (
    BranchCreate,
    BranchDetail,
    BranchPatch,
    MasterImportPreview,
    MasterImportResult,
)
from .schemas_common import DbId

router = APIRouter(tags=["branches"])
manage = require("branches", "manage")
importer = require("imports", "create")         # the license import's permission
ENVELOPE = 64 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _fail(db: Session, error: Exception) -> HTTPException:
    db.rollback()
    return refusal(error.status, error.message, getattr(error, "code", None))


@router.post("/branches", response_model=BranchDetail, status_code=201)
def create_branch(body: BranchCreate, principal: Principal = Depends(manage),
                  db: Session = Depends(get_db)) -> Branch:
    """A new branch. A region-scoped manager creates branches in their region only; a
    branch-scoped one cannot create. 409 when the code is taken."""
    try:
        branch = branches.create(db, principal, branches.BranchFields(**body.model_dump()))
    except branches.BranchError as e:
        raise _fail(db, e) from None
    db.commit()
    return branch


@router.get("/branches/details", response_model=list[BranchDetail])
def list_branch_details(include_inactive: bool = Query(
                            True, description="Also the deactivated branches"),
                        principal: Principal = Depends(require("branches", "read")),
                        db: Session = Depends(get_db)) -> list[Branch]:
    """The branch screen: the branches in the caller's scope with region and state."""
    q = select(Branch).where(Branch.tenant_id == principal.tenant_id)
    scope = principal.branch_scope("branches", "read")
    if scope is not None:
        q = q.where(Branch.id.in_(scope))
    if not include_inactive:
        q = q.where(Branch.is_active.is_(True))
    return list(db.scalars(q.order_by(Branch.code)))


@router.get("/branches/{branch_id}", response_model=BranchDetail)
def get_branch(branch_id: DbId, principal: Principal = Depends(require("branches", "read")),
               db: Session = Depends(get_db)) -> Branch:
    """One branch, active or not. 404 outside the caller's branches."""
    branch = db.get(Branch, branch_id)
    if (branch is None or branch.tenant_id != principal.tenant_id
            or not principal.can("branches", "read", branch.id)):
        raise HTTPException(404, detail=branches.NOT_FOUND)
    return branch


@router.patch("/branches/{branch_id}", response_model=BranchDetail)
def update_branch(request: Request, branch_id: DbId, body: BranchPatch,
                  principal: Principal = Depends(manage),
                  db: Session = Depends(get_db)) -> Branch:
    """Edit, deactivate (is_active=false) or reactivate. Only the fields sent change. 409
    when deactivating a branch with a running case."""
    audit_target(request, "branch", branch_id)
    sent = body.model_dump(exclude_unset=True)
    if any(sent.get(f, True) is None for f in ("name", "is_active")):
        raise HTTPException(422, detail="لا يُقبل إرسال قيمة فارغة للاسم أو للتفعيل")
    try:
        return branches.update(db, principal, branch_id, sent)
    except branches.BranchError as e:
        raise _fail(db, e) from None


def _preview(batch: LicenseImport, missing: list[str]) -> dict:
    return {"import_id": batch.id, "filename": batch.filename,
            "created_at": batch.created_at, "expires_at": batch.expires_at,
            "missing_columns": missing, "notices": master_import.notices(batch.plan),
            "counts": master_import.counts(batch.plan),
            "rows": batch.plan}


@router.get("/imports/master/template", response_class=Response, tags=["master sheet import"],
            responses={200: {"content": {XLSX: {}}, "description": "The .xlsx template"}})
def get_master_import_template(_principal: Principal = Depends(importer)) -> Response:
    """The empty master sheet with the expected header row."""
    return Response(master_import.template_bytes(), media_type=XLSX, headers={
        "Content-Disposition": 'attachment; filename="master-sheet-template.xlsx"'})


@router.post("/imports/master", response_model=MasterImportPreview, status_code=201,
             tags=["master sheet import"])
def preview_master_import(request: Request, file: UploadFile = File(...),
                          principal: Principal = Depends(importer),
                          db: Session = Depends(get_db)) -> dict:
    """Upload the master sheet (.xlsx, 5 MB, 2000 rows): one row per branch with its
    licenses. Per row: the branch action and one action per license, with reasons and
    warnings. **Nothing is written.** .xlsm and formulas are refused."""
    if int(request.headers.get("content-length") or 0) > import_file.MAX_BYTES + ENVELOPE:
        raise HTTPException(413, detail="حجم الملف أكبر من 5 ميجابايت")
    data = file.file.read(import_file.MAX_BYTES + 1)
    try:
        return _preview(*master_import.preview(db, principal, file.filename or "", data))
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None


@router.get("/imports/master/{import_id}", response_model=MasterImportPreview,
            tags=["master sheet import"])
def get_master_import(import_id: DbId, principal: Principal = Depends(importer),
                      db: Session = Depends(get_db)) -> dict:
    """The caller's own preview again (404 for anyone else's)."""
    try:
        batch = import_plan.get_import(db, principal, import_id, kind=master_import.KIND)
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None
    return _preview(batch, (batch.result or {}).get("missing_columns", []))


@router.post("/imports/master/{import_id}/commit", response_model=MasterImportResult,
             tags=["master sheet import"])
def commit_master_import(request: Request, import_id: DbId,
                         principal: Principal = Depends(importer),
                         db: Session = Depends(get_db)) -> dict:
    """Write the preview's valid rows in one transaction: all or none. 409 when the data
    changed since the preview. Idempotent: a committed import answers its counts again."""
    audit_target(request, "import", import_id)
    try:
        return {"import_id": import_id,
                "counts": master_import.commit(db, principal, import_id)}
    except import_plan.LicenseImportError as e:
        raise _fail(db, e) from None
