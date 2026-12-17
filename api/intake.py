"""License intake (docs/features/license-intake.md): the certificate upload in two steps
(extract, then confirm after review), a license's suspended / cancelled status and its
documents with download links. Thin layer over app.services.intake, asset_status and
asset_documents."""
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy.orm import Session

from app.models import Asset, Branch, LicenseDraft
from app.services import asset_documents, asset_status, assets, intake, supersede
from app.services.access import Principal

from .audit_denied import audit_target
from .deps import get_db, require
from .errors import refusal
from .schemas import AssetItem
from .schemas_common import DbId
from .schemas_intake import (
    AssetDocument,
    AssetStatusChange,
    AssetStatusOut,
    ConfirmResult,
    DraftConfirm,
    LicenseDraftOut,
    ManualStatus,
    StatusPreviewOut,
)

router = APIRouter(tags=["license intake"])
ENVELOPE = 64 * 1024              # multipart boundaries and form fields around the file


def _fail(db: Session, error: Exception) -> HTTPException:
    """The service's refusal as an HTTP error (with its code, when it has one)."""
    db.rollback()
    return refusal(error.status, error.message, getattr(error, "code", None))


def _draft_out(db: Session, draft: LicenseDraft) -> dict:
    branch = db.get(Branch, draft.branch_id)
    fields = draft.extracted
    expiry = intake.parse_iso(fields.get("expiry_date"))
    found = supersede.plan(db, draft.tenant_id, draft.branch_id, fields["kind"], expiry)
    old = found.asset
    preview = None if old is None else {
        "asset_id": old.id, "kind": old.kind, "number": old.number,
        "expiry_date": old.expiry_date, "status": old.status,
        "open_case_id": found.case.id if found.case else None, "case_rule": found.case_rule}
    saved = intake.confirmed(db, draft)
    return {"draft_id": draft.id, "branch_code": branch.code, "filename": draft.filename,
            "content_type": draft.content_type, "size": draft.size,
            "created_at": draft.created_at, "expires_at": draft.expires_at,
            "extracted": fields, "supersedes": None if saved else preview,
            "confirmed_at": draft.confirmed_at,
            "result": _result(db, *saved) if saved else None}


def _result(db: Session, asset: Asset, archived: list[Asset]) -> dict:
    return {"asset": _asset_out(asset), "superseded_asset_ids": [a.id for a in archived],
            "document_id": intake.certificate_id(db, asset),
            "dependency_warnings": intake.dependency_warnings(
                db, asset.tenant_id, asset.branch_id)}


def _asset_out(asset: Asset) -> dict:
    return {"id": asset.id, "kind": asset.kind, "number": asset.number,
            "branch_id": asset.branch_id, "branch_code": asset.branch.code,
            "issue_date": asset.issue_date, "expiry_date": asset.expiry_date,
            "days_left": asset.days_left(), "status": asset.status}


@router.post("/licenses/extract", response_model=LicenseDraftOut, status_code=201)
def extract_license(request: Request, branch_code: Annotated[str, Form(max_length=64)],
                    kind: Annotated[str | None, Form(max_length=64)] = None,
                    file: UploadFile = File(...),
                    principal: Principal = Depends(require("assets", "create")),
                    db: Session = Depends(get_db)) -> dict:
    """Step 1 of the certificate upload. PDF, JPEG, PNG or WEBP up to 20 MB, recognised by
    its content. The file is stored and read by the vision model; the answer is a draft to
    review. **No license is created.** `kind` fixes the kind instead of the model's guess."""
    if int(request.headers.get("content-length") or 0) > intake.MAX_BYTES + ENVELOPE:
        raise HTTPException(413, detail="حجم الملف أكبر من 20 ميجابايت")
    data = file.file.read(intake.MAX_BYTES + 1)
    try:
        draft = intake.extract_draft(db, principal, branch_code, file.filename or "", data,
                                     kind)
    except intake.IntakeError as e:
        raise _fail(db, e) from None
    return _draft_out(db, draft)


@router.get("/licenses/drafts/{draft_id}", response_model=LicenseDraftOut)
def get_license_draft(draft_id: DbId,
                      principal: Principal = Depends(require("assets", "create")),
                      db: Session = Depends(get_db)) -> dict:
    """The caller's own draft (a page reload during review). 404 for anyone else's. Once
    confirmed it says so: `confirmed_at` and `result` (what the confirm answered)."""
    try:
        return _draft_out(db, intake.get_draft(db, principal, draft_id))
    except intake.IntakeError as e:
        raise _fail(db, e) from None


@router.post("/licenses/drafts/{draft_id}/confirm", response_model=ConfirmResult,
             status_code=201, responses={200: {
                 "model": ConfirmResult,
                 "description": "Already confirmed: nothing changed, the saved result again"}})
def confirm_license_draft(request: Request, response: Response, draft_id: DbId,
                          body: DraftConfirm,
                          principal: Principal = Depends(require("assets", "create")),
                          db: Session = Depends(get_db)) -> dict:
    """Step 2: create the license from the reviewed fields. The branch's current license
    of the same kind is archived (never deleted) in the same transaction, and the file
    becomes the new license's document. 409: the same license already exists, a robot is
    working on the old license's case, or `case_action` is needed. Idempotent: confirming
    a confirmed draft again changes nothing and answers 200 with the saved result."""
    audit_target(request, "license_draft", draft_id)
    fields = intake.Fields(body.kind, body.number, body.issue_date, body.expiry_date,
                           body.case_action, body.supersedes_asset_id)
    try:
        asset, archived, created = intake.confirm_draft(db, principal, draft_id, fields)
    except intake.IntakeError as e:
        raise _fail(db, e) from None
    if not created:
        response.status_code = 200
    return _result(db, asset, archived)


@router.post("/assets/{asset_id}/status", response_model=AssetStatusOut, tags=["assets"])
def set_asset_status(request: Request, asset_id: DbId, body: AssetStatusChange,
                     principal: Principal = Depends(require("assets", "update")),
                     db: Session = Depends(get_db)) -> dict:
    """Record that the authority suspended or cancelled the license (a critical alert is
    raised at once), or that it is active again."""
    audit_target(request, "asset", asset_id)
    try:
        asset, case = asset_status.set_status(db, principal, asset_id, body.status,
                                              body.reason)
    except asset_status.StatusError as e:
        raise _fail(db, e) from None
    return {"id": asset.id, "status": asset.status, "status_reason": asset.status_reason,
            "opened_case_id": case.id if case is not None else None}


@router.get("/assets/{asset_id}/status-preview", response_model=StatusPreviewOut,
            tags=["assets"])
def preview_asset_status(asset_id: DbId, status: Annotated[ManualStatus, Query()],
                         principal: Principal = Depends(require("assets", "update")),
                         db: Session = Depends(get_db)) -> dict:
    """What changing the license to this status would do: the case that opens (template,
    steps, the robot or the person on each), what happens to a running case, and a note.
    The change's refusals, except the missing reason; writes nothing."""
    try:
        plan = asset_status.preview_status(db, principal, asset_id, status)
    except asset_status.StatusError as e:
        raise _fail(db, e) from None
    db.rollback()                 # nothing to keep: the preview only reads
    return plan.public()


@router.get("/assets/{asset_id}", response_model=AssetItem, tags=["assets"])
def get_asset(asset_id: DbId, principal: Principal = Depends(require("assets", "read")),
              db: Session = Depends(get_db)) -> dict:
    """One license, current or archived, as the list shows it. 404 when it does not exist
    or is outside the caller's branches."""
    try:
        return assets.get_asset(db, principal, asset_id)
    except asset_status.StatusError as e:
        raise _fail(db, e) from None


@router.get("/assets/{asset_id}/documents", response_model=list[AssetDocument],
            tags=["assets"])
def get_asset_documents(asset_id: DbId,
                        principal: Principal = Depends(require("assets", "read")),
                        db: Session = Depends(get_db)) -> list[dict]:
    """The license's certificate files and, with cases:read on the branch, the files of
    its renewal cases. Each has a download link that works for five minutes."""
    try:
        return asset_documents.list_with_links(db, principal, asset_id)
    except asset_status.StatusError as e:
        raise _fail(db, e) from None
