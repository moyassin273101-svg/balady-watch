"""Rule 10 over the API (docs/AUDIT.md): a signed-in user's refused attempt is an
`access.denied` row, the audit read pages by cursor, and every route that changes something
is either audited or listed here with the reason it is not."""
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import api.audit_denied as audit_denied
import api.main as api_main
from app.models import AuditLog, Branch, Case, Notification, User
from app.services import audit
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now

from .authz_routes import endpoints
from .conftest import auth
from .test_human_tasks_api import (
    FINANCE,
    MANAGER,
    OFFICER,
    PNG,
    VIEWER,
    _emailed_token,
    _task,
    _uid,
)
from .test_human_tasks_api import case as case  # noqa: F401  (fixture)

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

ADMIN = "admin@deraah.test"
RID = {"X-Request-ID": "audit-test-0001"}


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


def denied(session: Session) -> list[AuditLog]:
    session.expire_all()
    return (session.query(AuditLog).filter_by(tenant_id=T, action=audit.DENIED_ACTION)
            .order_by(AuditLog.id).all())


# --- Refused attempts ------------------------------------------------------------------------


def test_a_role_that_may_not_decide_is_recorded(api_client: TestClient, session: Session,
                                                case: Case) -> None:  # noqa: F811
    tid = _task(session, case, "approve_fees", FINANCE)
    r = api_client.post(f"/tasks/{tid}/decide", headers={**auth(VIEWER), **RID},
                        json={"decision": "approve", "note": None})
    assert r.status_code == 403
    [row] = denied(session)
    assert (row.actor, row.actor_user_id) == (VIEWER, _uid(session, VIEWER))
    assert (row.entity, row.entity_id, row.outcome) == ("task", str(tid), "denied")
    assert row.request_id == "audit-test-0001" == r.headers["X-Request-ID"]
    assert row.after == {"method": "POST", "route": "/tasks/{task_id}/decide",
                         "params": {"task_id": str(tid)}, "detail": r.json()["detail"]}


def test_deciding_someone_elses_approval_is_recorded_and_changes_nothing(
        api_client: TestClient, session: Session, case: Case, grant) -> None:  # noqa: F811
    other = "finance2@deraah.test"
    grant(other, "finance_approver")
    tid = _task(session, case, "approve_fees", FINANCE)
    r = api_client.post(f"/api/v1/tasks/{tid}/decide", headers=auth(other),
                        json={"decision": "approve", "note": None})
    assert r.status_code == 403 and "غير مسندة إليك" in r.json()["detail"]
    [row] = denied(session)
    assert (row.actor, row.entity_id) == (other, str(tid))
    assert row.after["route"] == "/api/v1/tasks/{task_id}/decide"
    assert session.query(AuditLog).filter(AuditLog.action.like("task.%")).count() == 0
    ok = api_client.post(f"/tasks/{tid}/decide", headers=auth(FINANCE),
                         json={"decision": "approve", "note": None})
    assert ok.status_code == 200 and len(denied(session)) == 1
    [approved] = session.query(AuditLog).filter_by(action="task.approve").all()
    assert (approved.actor, approved.outcome) == (FINANCE, "success")
    assert approved.request_id == ok.headers["X-Request-ID"]


def test_a_refused_upload_names_the_case(api_client: TestClient, session: Session,
                                         case: Case, grant) -> None:  # noqa: F811
    """May upload on another branch only: the service refuses, the row names the case."""
    company_id = session.query(Branch).one().company_id
    session.add(Branch(tenant_id=T, company_id=company_id, code="JED-014", name="JED-014"))
    session.commit()
    grant("visitor@deraah.test", "viewer")
    grant("visitor@deraah.test", "accountant", "branch", "JED-014")
    r = api_client.post("/documents", headers=auth("visitor@deraah.test"),
                        data={"case_id": str(case.id)},
                        files={"file": ("receipt.png", PNG, "application/octet-stream")})
    assert r.status_code == 403
    [row] = denied(session)
    assert (row.actor, row.entity, row.entity_id) == ("visitor@deraah.test", "case",
                                                      str(case.id))
    assert session.query(AuditLog).filter_by(action="document.upload").count() == 0


def test_a_suspended_account_is_recorded(api_client: TestClient, session: Session,
                                         grant) -> None:
    grant(VIEWER, "viewer")
    assert api_client.get("/me", headers=auth(VIEWER)).status_code == 200
    session.query(User).filter_by(email=VIEWER).update({"is_active": False})
    session.commit()
    assert api_client.get("/me", headers=auth(VIEWER)).status_code == 403
    [row] = denied(session)
    assert (row.actor, row.entity, row.after["route"]) == (VIEWER, "route", "/me")


def test_no_row_without_a_user_or_for_a_hidden_object(api_client: TestClient,
                                                      session: Session, grant) -> None:
    grant(OFFICER, "viewer")
    assert api_client.get("/me").status_code == 401                       # nobody to name
    assert api_client.get("/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert api_client.get("/cases/999", headers=auth(OFFICER)).status_code == 404
    assert api_client.post("/robot-runs/999/abandon",
                           json={"launch_token": "x" * 20}).status_code in (403, 404, 422)
    assert denied(session) == []


def test_a_failed_audit_write_does_not_change_the_refusal(
        api_client: TestClient, session: Session, grant, monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture) -> None:
    grant(VIEWER, "viewer")

    def broken(*_args: object, **_kw: object) -> None:
        raise RuntimeError("database is away")

    monkeypatch.setattr(audit_denied.audit, "record_denied", broken)
    r = api_client.post("/check", headers=auth(VIEWER))
    assert r.status_code == 403 and r.json() == {"detail": "غير مسموح لك بتنفيذ هذه العملية"}
    assert "audit row of a refused request was not written" in caplog.text
    assert denied(session) == []


# --- Successes through the API carry the caller and the request ------------------------------


def test_the_check_and_a_used_email_link_are_audited(api_client: TestClient, session: Session,
                                                     case: Case, grant) -> None:  # noqa: F811
    grant(ADMIN, "admin")
    r = api_client.post("/check", headers={**auth(ADMIN), **RID})
    assert r.status_code == 200
    [check] = session.query(AuditLog).filter_by(action="check.run").all()
    assert (check.actor, check.request_id, check.outcome) == (ADMIN, "audit-test-0001",
                                                              "success")

    tid = _task(session, case, "complete_documents", OFFICER, assigned_hours_ago=0)
    session.add(Notification(tenant_id=T, task_id=tid, user_id=_uid(session, OFFICER),
                             kind="assigned", status="queued", attempts=0))
    session.commit()
    token = _emailed_token(session, utc_now())
    assert api_client.post("/task-links/resolve", headers=auth(MANAGER),
                           json={"token": token}).status_code == 403
    assert api_client.post("/task-links/resolve", headers=auth(OFFICER),
                           json={"token": token}).status_code == 200
    [used] = session.query(AuditLog).filter_by(action="task_link.use").all()
    assert (used.actor, used.entity, used.entity_id) == (OFFICER, "task", str(tid))
    assert token not in str(used.after)
    assert [d.actor for d in denied(session)] == [MANAGER]


# --- Reading the log -------------------------------------------------------------------------


def test_the_audit_log_pages_by_cursor(api_client: TestClient, session: Session,
                                       grant) -> None:
    grant(ADMIN, "admin")
    for n in range(7):
        audit.record(session, T, audit.CLI, "x.test", "x", n)
    session.add(AuditLog(tenant_id="other", actor="cli", action="x.test", entity="x"))
    session.commit()
    seen: list[int] = []
    cursor, pages = None, 0
    while True:
        params = {"limit": 3} | ({"cursor": cursor} if cursor else {})
        r = api_client.get("/api/v1/admin/audit-log", headers=auth(ADMIN), params=params)
        assert r.status_code == 200 and len(r.json()) <= 3
        seen += [e["id"] for e in r.json()]
        pages += 1
        cursor = r.headers.get("X-Next-Cursor")
        if cursor is None:
            break
        assert int(cursor) == seen[-1]
    total = session.query(AuditLog).filter_by(tenant_id=T).count()   # + ADMIN's first sign-in
    assert seen == sorted(seen, reverse=True) and len(seen) == len(set(seen)) == total
    assert pages == -(-total // 3)                       # no empty last page
    entry = api_client.get("/admin/audit-log", headers=auth(ADMIN), params={"limit": 1}).json()[0]
    assert entry["outcome"] == "success" and "request_id" in entry
    for bad in ("0", "abc", "-1"):
        assert api_client.get("/admin/audit-log", headers=auth(ADMIN),
                              params={"cursor": bad}).status_code == 422


# --- Every changing route is audited, or says why not ------------------------------------------

# route -> the audit action(s) its service writes (asserted by the tests named in
# docs/AUDIT.md), or "exempt: <reason>".
CHANGING_ROUTES: dict[tuple[str, str], str] = {
    ("POST", "/admin/users"): "user.create",
    ("POST", "/admin/users/{user_id}/roles"): "user_role.grant",
    ("DELETE", "/admin/users/{user_id}/roles/{grant_id}"): "user_role.revoke",
    ("POST", "/admin/robot-definitions"): "robot_definition.create",
    ("PATCH", "/admin/robot-definitions/{key}"): "robot_definition.update",
    ("POST", "/admin/robot-clients"): "robot_client.create",
    ("POST", "/admin/robot-clients/{key}/rotate"): "robot_client.rotate",
    ("POST", "/admin/robot-clients/{key}/revoke"): "robot_client.revoke",
    ("PATCH", "/admin/case-triggers/{trigger_id}"): "case_trigger.update",
    ("POST", "/violations/{violation_id}/cases"): "case.open",
    ("PUT", "/admin/portal-accounts/{key}"): "portal_account.update",
    ("POST", "/tasks/{task_id}/robot-run"): "robot_run.start",
    ("POST", "/robot-runs/{run_id}/launch"): "robot_run.launch",
    ("POST", "/robot-runs/{run_id}/cancel"): "robot_run.cancel",
    ("POST", "/robot-runs/{run_id}/abandon"): "robot_run.abandon",
    ("POST", "/robot-runs/{run_id}/heartbeat"): "exempt: the tab's liveness signal every 15 s; "
                                                "its absence is robot_run.timeout",
    ("POST", "/tasks/{task_id}/complete"): "task.complete, task.human_decision",
    ("POST", "/tasks/{task_id}/decide"): "task.approve, task.reject",
    ("POST", "/tasks/{task_id}/masar-branch"): "branch.masar_name",
    ("PUT", "/admin/renewal-versions/{template_kind}"): "case_settings.renewal_version",
    ("POST", "/tasks/{task_id}/masar-reply"): "masar.reply",
    ("POST", "/tasks/{task_id}/portal-submission"): "case.portal_submission, "
                                                    "task.human_decision",
    ("POST", "/tasks/{task_id}/proof-recheck"): "task.proof_recheck",
    ("POST", "/tasks/{task_id}/closure-decision"): "case.closure_decision",
    ("POST", "/task-links/resolve"): "task_link.use",
    ("POST", "/documents"): "document.upload",
    ("POST", "/rpa/runs/{run_id}/steps"): "exempt: progress of a run, kept in robot_run_steps "
                                          "with its screenshot; the Nafath confirmation it "
                                          "may carry is task.nafath_confirmed",
    ("POST", "/rpa/runs/{run_id}/files"): "document.upload",
    ("POST", "/rpa/batch/{action}/work"): "exempt: a lease on tasks (tasks.batch_claim_*); "
                                          "a lease that ends without a result is counted, and "
                                          "the escalation is in the case timeline",
    ("POST", "/rpa/batch/{action}/snapshot"): "violation.snapshot",
    ("POST", "/rpa/console/runs/{run_id}/reserve"): "robot_run.reserve",
    ("POST", "/rpa/console/heartbeat"): "exempt: the robot console's liveness signal every "
                                        "30 s; its absence is a robot_console alert",
    ("POST", "/rpa/batch/{action}/results"): "masar.request_opened, masar.request_failed, "
                                             "masar.request_conflict, masar.result_refused, "
                                             "masar.reply, masar.reply_conflict, "
                                             "masar.reply_late, masar.reply_refused, "
                                             "branch.masar_name",
    ("POST", "/rpa/runs/{run_id}/result"): "robot_run.result",
    ("POST", "/licenses/upload"): "asset.create",
    ("POST", "/licenses/extract"): "license_draft.create",
    ("POST", "/licenses/drafts/{draft_id}/confirm"): "asset.create, asset.supersede, "
                                                     "case.close, case.cancel, case.transfer",
    ("POST", "/assets/{asset_id}/status"): "asset.status",
    ("POST", "/branches"): "branch.create",
    ("PATCH", "/branches/{branch_id}"): "branch.update",
    ("POST", "/imports/master"): "master_sheet.preview",
    ("POST", "/imports/master/{import_id}/commit"): "master_sheet.import, branch.create, "
                                                    "asset.create, asset.supersede",
    ("POST", "/imports/licenses"): "asset.import_preview",
    ("POST", "/imports/{import_id}/commit"): "asset.import, asset.create, asset.supersede, "
                                             "branch.create",
    ("POST", "/check"): "check.run, case.open",
}


def test_every_changing_route_is_audited_or_exempt_with_a_reason() -> None:
    """A new POST/PUT/PATCH/DELETE route fails here until it writes audit_log and is listed
    (or is listed as exempt with the reason)."""
    changing = {e.key for e in endpoints(api_main.app)
                if e.method in ("POST", "PUT", "PATCH", "DELETE")}
    assert changing == set(CHANGING_ROUTES)
    assert all(v.strip() and (not v.startswith("exempt") or len(v) > 20)
               for v in CHANGING_ROUTES.values())
