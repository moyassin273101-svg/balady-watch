"""Tasks for the signed-in user (docs/API_CONTRACT_P2.md, "My Tasks"; P2.5 human tasks):
the task list, "تم", approval decisions, email links and evidence uploads. Thin layer over
app.services.human_tasks, task_links and documents."""
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.models import Task
from app.services import (
    documents,
    human_tasks,
    masar_branch,
    portal_submission,
    proof_recheck,
    task_links,
)
from app.services.access import Principal
from app.services.cases import task_view
from app.services.handoff import HandoffError
from app.services.robot_views import annotate_task
from app.services.tasks import my_tasks

from .audit_denied import audit_target
from .cases import TOTAL_HEADER, Limit, Offset
from .deps import get_db, get_principal, require
from .errors import refusal
from .schemas import TaskOut
from .schemas_common import DbId
from .schemas_live import MyTaskOut
from .schemas_stages import PortalSubmissionIn
from .schemas_tasks import (
    DocumentOut,
    MasarBranchConfirm,
    TaskComplete,
    TaskDecide,
    TaskLinkOut,
    TaskLinkResolve,
)

router = APIRouter(tags=["tasks"])
ENVELOPE = 64 * 1024              # multipart boundaries and form fields around the file


@router.get("/me/tasks", response_model=list[MyTaskOut])
def get_my_tasks(response: Response, limit: Limit = 50, offset: Offset = 0,
                 principal: Principal = Depends(require("tasks", "read")),
                 db: Session = Depends(get_db)) -> list[dict]:
    """Open tasks assigned to the caller (assigned, rejected, escalated; submitted and
    checking wait for verification): overdue first, then nearest due date. Header
    X-Total-Count."""
    items, total = my_tasks(db, principal.user_id, principal.branch_scope("tasks", "read"),
                            limit=limit, offset=offset, tenant_id=principal.tenant_id)
    response.headers[TOTAL_HEADER] = str(total)
    return items


def _out(db: Session, principal: Principal, task: Task) -> dict:
    db.refresh(task)
    return annotate_task(db, principal, task.case, task_view(task))


def _fail(db: Session, status: int, message: str, code: str | None = None) -> HTTPException:
    db.rollback()
    return refusal(status, message, code)


@router.post("/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(task_id: DbId, body: TaskComplete,
                  principal: Principal = Depends(require("tasks", "complete")),
                  db: Session = Depends(get_db)) -> dict:
    """"تم": a human step becomes `submitted` (agent_check verifies it) or `done` when the
    step has no check; a handed-off task is closed as a human decision (note required)."""
    try:
        task = human_tasks.complete_task(db, principal, task_id, body.note,
                                         body.evidence_file_id, outcome=body.outcome,
                                         new_expiry=body.new_expiry_date)
    except HandoffError as e:
        raise _fail(db, e.status, e.message, e.code) from None
    return _out(db, principal, task)


@router.post("/tasks/{task_id}/proof-recheck", response_model=TaskOut,
             responses={403: {"description": "Not the caller's task"},
                        404: {"description": "Unknown task or out of branch scope"},
                        409: {"description": "Not a handed-off step that waits for a robot's "
                                             "reading, the reading is already stored, or a "
                                             "closed case"}})
def recheck_proof(task_id: DbId,
                  principal: Principal = Depends(require("tasks", "complete")),
                  db: Session = Depends(get_db)) -> dict:
    """Renewal v5: give a handed-off step whose proof only the robot can read (the Nafath
    reading) back to the agent, which asks the robot to read the portal again."""
    try:
        task = proof_recheck.recheck(db, principal, task_id)
    except HandoffError as e:
        raise _fail(db, e.status, e.message, e.code) from None
    return _out(db, principal, task)


@router.post("/tasks/{task_id}/portal-submission", response_model=TaskOut,
             responses={403: {"description": "Not the caller's task"},
                        404: {"description": "Unknown task or out of branch scope"},
                        409: {"description": "Not a staged case's submission step handed to "
                                             "a person, or a closed case"},
                        422: {"description": "A bad time, or not a portal screenshot of the "
                                             "same case"}})
def record_portal_submission(task_id: DbId, body: PortalSubmissionIn,
                             principal: Principal = Depends(require("tasks", "complete")),
                             db: Session = Depends(get_db)) -> dict:
    """Stage 3 by hand (v5): the Balady request number and its screenshot, when the robot
    is off or failed. Closes the hand-off as the person's decision (audited)."""
    try:
        task = portal_submission.record(db, principal, task_id, body.portal_request_no,
                                        body.submitted_at, body.document_id, body.note)
    except HandoffError as e:
        raise _fail(db, e.status, e.message, e.code) from None
    return _out(db, principal, task)


@router.post("/tasks/{task_id}/masar-branch", response_model=TaskOut,
             responses={403: {"description": "Not the caller's task"},
                        404: {"description": "Unknown task or out of branch scope"},
                        409: {"description": "Not waiting for a Masar branch name"},
                        422: {"description": "Empty name or longer than 200 characters"}})
def confirm_masar_branch(task_id: DbId, body: MasarBranchConfirm,
                         principal: Principal = Depends(require("tasks", "complete")),
                         db: Session = Depends(get_db)) -> dict:
    """The licensing manager confirms the branch's name in Masar after the robot reported
    BRANCH_MATCH_UNCERTAIN; the task goes back to the Masar robot (audited)."""
    try:
        task = masar_branch.confirm_branch(db, principal, task_id, body.masar_branch_name)
    except HandoffError as e:
        raise _fail(db, e.status, e.message) from None
    return _out(db, principal, task)


@router.post("/tasks/{task_id}/decide", response_model=TaskOut)
def decide_task(task_id: DbId, body: TaskDecide,
                principal: Principal = Depends(require("approvals", "decide")),
                db: Session = Depends(get_db)) -> dict:
    """Approve, or reject with a reason (the task then goes to the licensing manager)."""
    try:
        task = human_tasks.decide(db, principal, task_id, body.decision, body.note)
    except HandoffError as e:
        raise _fail(db, e.status, e.message) from None
    return _out(db, principal, task)


@router.post("/task-links/resolve", response_model=TaskLinkOut)
def resolve_task_link(body: TaskLinkResolve, principal: Principal = Depends(get_principal),
                      db: Session = Depends(get_db)) -> TaskLinkOut:
    """The task of an email link, for its recipient only, once, before it expires
    (404 unknown, 403 someone else's, 410 used or expired)."""
    try:
        found = task_links.resolve(db, principal, body.token)
    except task_links.TaskLinkError as e:
        raise _fail(db, e.status, e.message) from None
    return TaskLinkOut(task_id=found.task_id, case_id=found.case_id)


@router.post("/documents", response_model=DocumentOut, status_code=201, tags=["documents"])
def upload_document(request: Request, case_id: Annotated[DbId, Form()],
                    kind: str | None = Form(None), file: UploadFile = File(...),
                    principal: Principal = Depends(require("documents", "create")),
                    db: Session = Depends(get_db)) -> DocumentOut:
    """PDF, JPEG, PNG or WEBP up to 10 MB (checked on content): 413 / 415. At most 10 MB
    (plus the multipart envelope) is read into memory per request."""
    if int(request.headers.get("content-length") or 0) > documents.MAX_BYTES + ENVELOPE:
        raise HTTPException(413, detail="حجم الملف أكبر من 10 ميجابايت")
    data = file.file.read(documents.MAX_BYTES + 1)
    audit_target(request, "case", case_id)        # a refusal names the case
    try:
        doc = documents.upload(db, principal, case_id, file.filename or "", data, kind)
    except documents.DocumentError as e:
        raise _fail(db, e.status, e.message) from None
    return DocumentOut(id=doc.id, case_id=doc.case_id, kind=doc.kind, filename=doc.filename,
                       content_type=doc.content_type, size=doc.size,
                       uploaded_at=doc.uploaded_at)
