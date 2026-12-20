"""P2.5 endpoints: POST /tasks/{id}/complete ("تم"), POST /tasks/{id}/decide (approvals),
POST /documents (evidence) and POST /task-links/resolve (email links)."""
from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AgentStep, AuditLog, Case, CaseEvent, Document, Notification, Task, User
from app.services import mailer
from app.services.cases import open_due_cases
from app.services.storage import MemoryStorage, set_storage
from app.timeutil import utc_now

from .conftest import TODAY, auth
from .test_cases import NOW, _advance, _asset
from .test_task_emails import Outbox

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

OFFICER = "officer@deraah.test"
OTHER = "other.officer@deraah.test"
MANAGER = "licensing.manager@deraah.test"
FINANCE = "finance@deraah.test"
VIEWER = "viewer@deraah.test"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


@pytest.fixture
def case(session: Session, branch, grant) -> Case:
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    grant(OTHER, "branch_officer", "branch", "RYD-001")
    grant(MANAGER, "licensing_manager")
    grant(FINANCE, "finance_approver")
    grant(VIEWER, "viewer")
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    [c] = open_due_cases(session, today=TODAY)
    return c


def _uid(session: Session, email: str) -> int:
    return session.query(User).filter_by(email=email).one().id


def _task(session: Session, case: Case, step: str, email: str, state: str = "assigned",
          **kw: object) -> int:
    return _advance(session, case, step, state, assignee_id=_uid(session, email), **kw).id


def _upload(client: TestClient, case_id: int, data: bytes = PNG, email: str = OFFICER,
            name: str = "receipt.png") -> object:
    return client.post("/documents", headers=auth(email), data={"case_id": str(case_id)},
                       files={"file": (name, data, "application/octet-stream")})


# --- Documents -------------------------------------------------------------------------


def test_upload_without_s3_settings_is_refused_cleanly(api_client: TestClient, session: Session,
                                                        case: Case,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """S3 fails closed: 503 with an Arabic detail (no variable names), nothing saved."""
    for name in ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_ALLOW_AWS"):
        monkeypatch.delenv(name, raising=False)
    set_storage(None)
    r = _upload(api_client, case.id)
    assert r.status_code == 503
    assert "تخزين الملفات غير متاح" in r.json()["detail"]
    assert "S3_" not in r.json()["detail"]
    session.expire_all()
    assert not session.query(Document).count()


def test_upload_checks_the_content_and_stores_it(api_client: TestClient, session: Session,
                                                 case: Case, storage: MemoryStorage) -> None:
    r = _upload(api_client, case.id)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["kind"], body["content_type"], body["size"]) == ("evidence", "image/png",
                                                                  len(PNG))
    [(key, (data, ctype))] = storage.objects.items()
    assert key.startswith(f"deraah/cases/{case.id}/uploads/") and data == PNG
    assert session.query(AuditLog).filter_by(action="document.upload").count() == 1
    assert _upload(api_client, case.id, b"hello", name="x.pdf").status_code == 415
    big = b"%PDF-" + b"0" * (10 * 1024 * 1024)
    assert _upload(api_client, case.id, big).status_code == 413
    assert _upload(api_client, 999).status_code == 404
    assert _upload(api_client, case.id, email=VIEWER).status_code == 403
    robot_kind = api_client.post("/documents", headers=auth(OFFICER),
                                 data={"case_id": str(case.id), "kind": "license_pdf"},
                                 files={"file": ("x.png", PNG, "image/png")})
    assert robot_kind.status_code == 422                  # robots' kinds are not for people


# --- Complete ---------------------------------------------------------------------------


def test_done_with_evidence_submits_for_the_agent_check(api_client: TestClient,
                                                        session: Session, case: Case) -> None:
    tid = _task(session, case, "complete_documents", OFFICER)
    url = f"/tasks/{tid}/complete"
    assert api_client.post(url, headers=auth(OFFICER), json={}).status_code == 422
    assert api_client.post(url, headers=auth(OTHER), json={}).status_code == 403
    assert api_client.post(url, headers=auth(VIEWER), json={}).status_code == 403
    doc = _upload(api_client, case.id).json()["id"]
    r = api_client.post(url, headers=auth(OFFICER),
                        json={"note": "رفعت العقد", "evidence_file_id": doc})
    assert r.status_code == 200, r.text
    assert (r.json()["state"], r.json()["evidence_file_id"]) == ("submitted", doc)
    assert session.query(AuditLog).filter_by(action="task.complete").count() == 1
    assert session.query(CaseEvent).filter_by(type="task").count() >= 1
    assert api_client.post(url, headers=auth(OFFICER), json={}).status_code == 409


def test_evidence_must_belong_to_the_same_case(api_client: TestClient, session: Session,
                                               case: Case, branch) -> None:
    other = _asset(session, branch.id, "balady", 40, number="LIC-2")
    open_due_cases(session, today=TODAY)
    other_case = session.query(Case).filter_by(asset_id=other.id).one()
    doc = _upload(api_client, other_case.id).json()["id"]
    tid = _task(session, case, "complete_documents", OFFICER)
    r = api_client.post(f"/tasks/{tid}/complete", headers=auth(OFFICER),
                        json={"evidence_file_id": doc})
    assert r.status_code == 422


def test_a_step_without_a_check_is_done_at_once(api_client: TestClient, session: Session,
                                                case: Case, grant) -> None:
    grant("accountant@deraah.test", "accountant")
    tid = _task(session, case, "pay_sadad", "accountant@deraah.test")
    doc = _upload(api_client, case.id, email="accountant@deraah.test").json()["id"]
    r = api_client.post(f"/tasks/{tid}/complete", headers=auth("accountant@deraah.test"),
                        json={"evidence_file_id": doc})
    assert r.status_code == 200 and r.json()["state"] == "done"


def test_an_escalated_task_may_be_done_by_the_licensing_manager(
        api_client: TestClient, session: Session, case: Case) -> None:
    tid = _task(session, case, "complete_documents", OFFICER, state="escalated")
    doc = _upload(api_client, case.id, email=MANAGER).json()["id"]
    r = api_client.post(f"/tasks/{tid}/complete", headers=auth(MANAGER),
                        json={"evidence_file_id": doc})
    assert r.status_code == 200 and r.json()["state"] == "submitted"


def test_complete_refuses_an_approval(api_client: TestClient, session: Session,
                                      case: Case) -> None:
    tid = _task(session, case, "approve_fees", FINANCE)
    r = api_client.post(f"/tasks/{tid}/complete", headers=auth(FINANCE), json={})
    assert r.status_code == 409


def test_a_handed_off_task_needs_a_reason_and_is_a_human_decision(
        api_client: TestClient, session: Session, case: Case) -> None:
    tid = _task(session, case, "check_requirements", OFFICER,
                check_result={"ok": False, "reason": "شك", "handoff": True})
    url = f"/tasks/{tid}/complete"
    assert api_client.post(url, headers=auth(OFFICER), json={}).status_code == 422
    r = api_client.post(url, headers=auth(OFFICER), json={"note": "راجعت العقد بنفسي"})
    assert r.status_code == 200 and r.json()["state"] == "done"
    assert r.json()["check_result"]["decided_by"] == "human"
    assert session.query(AuditLog).filter_by(action="task.human_decision").count() == 1


# --- Decide -----------------------------------------------------------------------------


def test_approve_closes_the_approval(api_client: TestClient, session: Session,
                                     case: Case) -> None:
    tid = _task(session, case, "approve_fees", FINANCE)
    r = api_client.post(f"/tasks/{tid}/decide", headers=auth(FINANCE),
                        json={"decision": "approve"})
    assert r.status_code == 200 and r.json()["state"] == "done"
    assert r.json()["check_result"]["decided_by"] == "human"
    assert session.query(AuditLog).filter_by(action="task.approve").count() == 1


def test_reject_needs_a_reason_and_goes_to_the_licensing_manager(
        api_client: TestClient, session: Session, case: Case) -> None:
    tid = _task(session, case, "approve_fees", FINANCE)
    url = f"/tasks/{tid}/decide"
    assert api_client.post(url, headers=auth(FINANCE),
                           json={"decision": "reject"}).status_code == 422
    r = api_client.post(url, headers=auth(FINANCE),
                        json={"decision": "reject", "note": "المبلغ غلط"})
    assert r.status_code == 200, r.text
    task = session.get(Task, tid)
    session.refresh(task)
    assert (task.state, task.assignee.email) == ("escalated", MANAGER)
    assert task.check_result["handoff"] and "المبلغ غلط" in task.check_result["reason"]
    step = session.query(AgentStep).filter_by(task_id=tid, tool="approval").one()
    assert step.decision == "rejected" and "finance" in step.summary_ar
    assert ("escalated", MANAGER) in [(n.kind, n.user.email)
                                      for n in session.query(Notification)]
    assert api_client.post(url, headers=auth(MANAGER),          # a hand-off: not decided
                           json={"decision": "reject", "note": "تاني"}).status_code == 409
    r = api_client.post(f"/tasks/{tid}/complete", headers=auth(MANAGER),
                        json={"note": "اتفقت مع المالية على المبلغ الصح"})
    assert r.status_code == 200 and r.json()["state"] == "done"


def test_decide_is_for_the_assignee_and_for_approvals_only(
        api_client: TestClient, session: Session, case: Case, grant) -> None:
    grant("finance2@deraah.test", "finance_approver")
    tid = _task(session, case, "approve_fees", FINANCE)
    assert api_client.post(f"/tasks/{tid}/decide", headers=auth("finance2@deraah.test"),
                           json={"decision": "approve"}).status_code == 403
    assert api_client.post(f"/tasks/{tid}/decide", headers=auth(OFFICER),
                           json={"decision": "approve"}).status_code == 403
    docs = _task(session, case, "complete_documents", MANAGER)
    assert api_client.post(f"/tasks/{docs}/decide", headers=auth(MANAGER),
                           json={"decision": "approve"}).status_code == 409


# --- Email links ------------------------------------------------------------------------


def _emailed_token(session: Session, at: datetime) -> str:
    outbox = Outbox()
    mailer.send_pending(session, now=at, send=outbox, today=TODAY)
    return outbox.sent[-1][1].text.split("token=")[1].split()[0]


def test_an_email_link_opens_the_task_once_for_its_recipient(
        api_client: TestClient, session: Session, case: Case) -> None:
    tid = _task(session, case, "complete_documents", OFFICER, assigned_hours_ago=0)
    session.add(Notification(tenant_id="deraah", task_id=tid, user_id=_uid(session, OFFICER),
                             kind="assigned", status="queued", attempts=0))
    session.commit()
    token = _emailed_token(session, utc_now())
    assert api_client.post("/task-links/resolve", headers=auth(OTHER),
                           json={"token": token}).status_code == 403
    r = api_client.post("/task-links/resolve", headers=auth(OFFICER), json={"token": token})
    assert r.status_code == 200 and r.json() == {"task_id": tid, "case_id": case.id}
    again = api_client.post("/task-links/resolve", headers=auth(OFFICER), json={"token": token})
    assert again.status_code == 410
    assert api_client.post("/task-links/resolve", headers=auth(OFFICER),
                           json={"token": "nope"}).status_code == 404


def test_an_expired_link_is_refused(api_client: TestClient, session: Session,
                                    case: Case) -> None:
    tid = _task(session, case, "complete_documents", OFFICER)
    session.add(Notification(tenant_id="deraah", task_id=tid, user_id=_uid(session, OFFICER),
                             kind="assigned", status="queued", attempts=0))
    session.commit()
    token = _emailed_token(session, NOW)   # sent at NOW (2026-01-01), long expired today
    r = api_client.post("/task-links/resolve", headers=auth(OFFICER), json={"token": token})
    assert r.status_code == 410 and "صلاحية" in r.json()["detail"]


def test_who_may_decide_approvals_and_upload_documents() -> None:
    from app.authz import ROLES, role_allows
    deciders = {r for r in ROLES if role_allows(r, "approvals", "decide")}
    uploaders = {r for r in ROLES if role_allows(r, "documents", "create")}
    assert deciders == {"admin", "finance_approver", "regional_manager", "licensing_manager"}
    assert uploaders == {"admin", "branch_officer", "accountant", "licensing_manager"}


def test_the_worker_mail_pass_sends_the_queue(session_factory, session: Session,
                                              case: Case, monkeypatch) -> None:
    from workflows import mail
    tid = _task(session, case, "complete_documents", OFFICER, assigned_hours_ago=0)
    session.add(Notification(tenant_id="deraah", task_id=tid, user_id=_uid(session, OFFICER),
                             kind="assigned", status="queued", attempts=0))
    session.commit()
    outbox = Outbox()
    monkeypatch.setattr(mailer, "smtp_send", outbox)
    assert mail.send_once(session_factory) == 1 and outbox.sent[0][0] == OFFICER


def test_a_rejection_needs_someone_to_own_it(api_client: TestClient, session: Session,
                                             case: Case) -> None:
    from app.models import Role, UserRole
    session.query(UserRole).filter(UserRole.role_id.in_(
        session.query(Role.id).filter(Role.key.in_(("licensing_manager", "admin"))))).delete(
        synchronize_session=False)
    session.commit()
    tid = _task(session, case, "approve_fees", FINANCE)
    r = api_client.post(f"/tasks/{tid}/decide", headers=auth(FINANCE),
                        json={"decision": "reject", "note": "غلط"})
    assert r.status_code == 409 and session.get(Task, tid).state == "assigned"


def test_an_oversized_upload_is_refused_before_it_is_read(api_client: TestClient,
                                                          case: Case) -> None:
    r = api_client.post("/documents", headers={**auth(OFFICER), "Content-Length": "99999999"},
                        data={"case_id": str(case.id)},
                        files={"file": ("x.png", PNG, "image/png")})
    assert r.status_code == 413
