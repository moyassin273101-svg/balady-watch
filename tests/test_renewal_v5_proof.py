"""Renewal v5: no stage is done without proof (renewal stages design §2.2, §2.3, §7).
A person's «تم» or hand-off decision without the proof is a 409 (`proof_missing`); a robot
result without its proof values fails the run; the engine never starts a later stage over a
finished one that has no proof; stage 3 by hand records the request number and screenshot.
No network."""
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AgentStep, AuditLog, Branch, Case, RobotRun, Task, User
from app.services import robot_results
from app.services.handoff import hand_to_human
from tests.conftest import auth
from tests.v5 import (
    MANAGER,
    T0,
    add_doc,
    add_run,
    advance,
    current,
    finish,
    open_v5_case,
    step,
    tasks,
)

ACCOUNTANT = "accountant@deraah.test"


@pytest.fixture
def case(session: Session, branch: Branch, grant) -> Case:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    return open_v5_case(session, branch)


def _stage(api_client: TestClient, case: Case, key: str) -> dict:
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    return next(s for s in detail["stages"] if s["key"] == key)


def _complete(api_client: TestClient, task: Task, email: str = MANAGER, **body: object):  # noqa: ANN202
    return api_client.post(f"/api/v1/tasks/{task.id}/complete", headers=auth(email), json=body)


def _handed(session: Session, case: Case, key: str) -> Task:
    """The task of step `key`, handed to the licensing manager (a robot that failed)."""
    task = advance(session, case, until=key)
    hand_to_human(session, task, "فشل الروبوت", 1.0, T0)
    session.commit()
    return task


# --- A person's «تم» ----------------------------------------------------------------------


def test_done_on_the_documents_stage_needs_both_files(api_client: TestClient,
                                                      session: Session, case: Case) -> None:
    task = advance(session, case, until="request_documents")
    r = _complete(api_client, task)
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    lacking = r.json()["detail"].split("الناقص:")[1]
    assert "عقد الإيجار" in lacking and "الدفاع المدني" in lacking
    add_doc(session, case, "lease_contract", task.assignee_id)
    session.commit()
    r = _complete(api_client, task)                         # one of the two is not enough
    assert r.status_code == 409
    assert "عقد الإيجار" not in r.json()["detail"].split("الناقص:")[1]
    session.expire_all()
    assert task.state == "assigned"
    assert _stage(api_client, case, "documents")["status"] == "needs_human"
    add_doc(session, case, "cd_certificate", task.assignee_id)
    session.commit()
    assert _complete(api_client, task).status_code == 200
    assert _stage(api_client, case, "documents")["status"] == "done_with_proof"


def test_the_new_document_kinds_are_accepted_by_the_upload(api_client: TestClient,
                                                           session: Session, case: Case,
                                                           memory_storage) -> None:  # noqa: ANN001
    advance(session, case, until="request_documents")
    for kind in ("cd_certificate", "portal_screenshot"):
        r = api_client.post("/api/v1/documents", headers=auth(MANAGER),
                            data={"case_id": str(case.id), "kind": kind},
                            files={"file": ("f.pdf", b"%PDF-1.4 fake", "application/pdf")})
        assert r.status_code == 201 and r.json()["kind"] == kind


def test_a_robot_step_closed_by_hand_needs_an_evidence_file(api_client: TestClient,
                                                            session: Session,
                                                            case: Case) -> None:
    task = _handed(session, case, "attach_documents")       # owner answer 7
    r = _complete(api_client, task, note="أُرفقت يدويًا")
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    shot = add_doc(session, case, "evidence", task.assignee_id)
    session.commit()
    r = _complete(api_client, task, note="أُرفقت يدويًا", evidence_file_id=shot.id)
    assert r.status_code == 200 and r.json()["state"] == "done"
    stage = _stage(api_client, case, "attach")
    assert stage["status"] == "done_with_proof" and stage["done_by"]["kind"] == "person"
    [proof] = stage["proof"]
    assert (proof["kind"], proof["document_id"]) == ("attach_confirmation", shot.id)
    step(session, case)
    assert current(session, case).step.key == "approve_fees"


def test_the_robots_nafath_reading_is_never_replaced_by_a_person(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="nafath_verify")
    add_run(session, task, "read_nafath_status", {"approved": "false", "read_at": "x"})
    hand_to_human(session, task, "لم تظهر الموافقة في بلدي", 1.0, T0)
    session.commit()
    assert _stage(api_client, case, "nafath")["status"] == "blocked"
    shot = add_doc(session, case, "evidence", task.assignee_id)
    session.commit()
    r = _complete(api_client, task, note="وافقت", evidence_file_id=shot.id)
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    assert "قراءة الروبوت" in r.json()["detail"]
    session.expire_all()
    assert task.state != "done" and "request_documents" not in tasks(session, case)


def test_a_rejected_fee_approval_is_settled_by_the_manager(api_client: TestClient,
                                                          session: Session, case: Case) -> None:
    task = advance(session, case, until="approve_fees")
    r = api_client.post(f"/api/v1/tasks/{task.id}/decide", headers=auth(MANAGER),
                        json={"decision": "reject", "note": "المبلغ غير مطابق"})
    assert r.status_code == 200 and r.json()["state"] == "escalated", r.text
    assert _stage(api_client, case, "fees")["status"] == "needs_human"
    r = _complete(api_client, task, note="رُوجع المبلغ مع المالية ويُعتمد")
    assert r.status_code == 200 and r.json()["state"] == "done", r.text
    stage = _stage(api_client, case, "fees")
    assert stage["status"] == "done_with_proof"
    assert stage["proof"][0]["value"] == "decided_by_manager"
    step(session, case)
    assert current(session, case).step.key == "pay_sadad"


# --- The engine's gate --------------------------------------------------------------------


def test_the_engine_never_starts_the_next_stage_over_a_missing_proof(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="masar_clearance_request")
    finish(session, task, proof=False)                      # done, but no Masar request
    nxt = step(session, case)
    session.expire_all()
    assert nxt.action == "wait" and nxt.task_id == task.id
    assert task.state == "escalated" and task.completed_at is None
    assert task.assignee.email == MANAGER and "رقم طلب مسار" in task.check_result["reason"]
    assert "masar_clearance_reply" not in tasks(session, case)
    row = session.query(AuditLog).filter_by(action="task.proof_missing").one()
    assert row.after["missing"] == ["masar_request_no"] and row.after["stage"] == 1
    assert session.query(AgentStep).filter_by(tool="stage_gate").count() == 1
    assert _stage(api_client, case, "masar_request")["status"] == "needs_human"
    step(session, case)                                     # idempotent: handed back once
    assert session.query(AuditLog).filter_by(action="task.proof_missing").count() == 1


def test_the_case_never_closes_over_a_missing_proof(session: Session, case: Case) -> None:
    last = advance(session, case, until="close_case")
    for run in session.query(RobotRun).filter_by(action="check_status"):
        run.result_json = {"status": "under_review"}        # stage 10's proof is gone
    finish(session, last)
    nxt = step(session, case)
    session.expire_all()
    assert nxt.action == "wait" and case.state != "closed"
    assert tasks(session, case)["track_request"].state == "escalated"
    assert session.query(AuditLog).filter_by(action="case.archive").count() == 0


# --- A robot's result -----------------------------------------------------------------------


@pytest.mark.parametrize(("action", "step_key", "output", "shot", "lacking"), [
    ("submit_renewal", "submit_renewal",
     {"request_number": "", "already_submitted": "false", "sadad_bill_number": "S",
      "fee_amount": "1", "portal_status": "x"}, True, "request_number"),
    ("submit_renewal", "submit_renewal",
     {"request_number": "REQ-1", "already_submitted": "false", "sadad_bill_number": "S",
      "fee_amount": "1", "portal_status": "x"}, False, "screenshot"),
    ("read_nafath_status", "nafath_verify",
     {"request_number": "REQ-1", "approved": "", "read_at": ""}, True, "approved"),
])
def test_a_robot_result_without_its_proof_fails_the_run(
        session: Session, case: Case, action: str, step_key: str, output: dict[str, str],
        shot: bool, lacking: str) -> None:
    task = advance(session, case, until=step_key)
    run = add_run(session, task, action, {}, shot=shot)
    run.status, run.result_json, run.finished_at = "running", None, None
    session.commit()
    robot_results.record_result(session, run, {"status": "done", "output": output,
                                               "contract_version": "3"}, T0)
    session.expire_all()
    assert (run.status, run.error_code) == ("failed", "SYSTEM_ERROR")
    assert lacking in run.error and task.state != "checking"


def test_a_robot_result_with_its_proof_goes_to_the_agents_check(session: Session,
                                                                case: Case) -> None:
    task = advance(session, case, until="submit_renewal")
    run = add_run(session, task, "submit_renewal", {})
    run.status, run.result_json, run.finished_at = "running", None, None
    session.commit()
    output = {"request_number": "REQ-1", "already_submitted": "false",
              "sadad_bill_number": "S", "fee_amount": "1", "portal_status": "x"}
    robot_results.record_result(session, run, {"status": "done", "output": output,
                                               "contract_version": "3"}, T0)
    session.expire_all()
    assert run.status == "done" and task.state == "checking"


# --- Stage 3 by hand ------------------------------------------------------------------------


def _submission(api_client: TestClient, task: Task, email: str = MANAGER, **change: object):  # noqa: ANN202
    body = {"portal_request_no": "REQ-2026-0001", "document_id": 1,
            "submitted_at": datetime.now(UTC).isoformat(), **change}   # the case opened now
    return api_client.post(f"/api/v1/tasks/{task.id}/portal-submission", headers=auth(email),
                           json=body)


def test_a_person_records_the_submission_with_its_number_and_screenshot(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = _handed(session, case, "submit_renewal")
    r = _complete(api_client, task, note="قدّمته بنفسي")   # «تم» alone proves nothing
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    shot = add_doc(session, case, "portal_screenshot", task.assignee_id)
    add_doc(session, case, "portal_screenshot", task.assignee_id)   # a newer, unattached one
    session.commit()
    r = _submission(api_client, task, document_id=shot.id)
    assert r.status_code == 200 and r.json()["state"] == "done", r.text
    session.expire_all()
    assert case.portal_request_no == "REQ-2026-0001" and case.portal_submitted_at is not None
    stage = _stage(api_client, case, "submit")
    assert stage["status"] == "done_with_proof"
    assert [(p["kind"], p["value"], p["document_id"]) for p in stage["proof"]] == [
        ("portal_request_no", "REQ-2026-0001", None), ("portal_screenshot", None, shot.id)]
    row = session.query(AuditLog).filter_by(action="case.portal_submission").one()
    assert row.actor == MANAGER and row.after["document_id"] == shot.id
    assert session.query(AuditLog).filter_by(action="task.human_decision").count() == 1
    step(session, case)
    assert current(session, case).step.key == "nafath_approval"


@pytest.mark.parametrize(("change", "status"), [
    ({"portal_request_no": "x" * 65}, 422),
    ({"portal_request_no": "REQ 1; DROP"}, 422),
    ({"submitted_at": "2099-01-01T00:00:00Z"}, 422),             # in the future
    ({"submitted_at": "2020-01-01T00:00:00Z"}, 422),             # before the case opened
    ({"submitted_at": "2026-12-27T08:55:00"}, 422),              # no offset
    ({"document_id": 2147483647}, 422),                          # not a document of the case
    ({"extra": 1}, 422),
])
def test_a_bad_submission_is_refused_and_nothing_is_stored(
        api_client: TestClient, session: Session, case: Case, change: dict,
        status: int) -> None:
    task = _handed(session, case, "submit_renewal")
    shot = add_doc(session, case, "portal_screenshot", task.assignee_id)
    session.commit()
    r = _submission(api_client, task, **{"document_id": shot.id, **change})
    assert r.status_code == status, r.text
    session.expire_all()
    assert case.portal_request_no is None and task.state == "escalated"


def test_the_submission_route_is_for_the_handed_submission_step_only(
        api_client: TestClient, session: Session, case: Case, grant) -> None:  # noqa: ANN001
    task = advance(session, case, until="submit_renewal")    # still the robot's
    shot = add_doc(session, case, "portal_screenshot")
    other = add_doc(session, case, "evidence")
    session.commit()
    assert _submission(api_client, task, document_id=shot.id).status_code == 409
    hand_to_human(session, task, "فشل الروبوت", 1.0, T0)
    session.commit()
    assert _submission(api_client, task, document_id=other.id).status_code == 422
    grant(ACCOUNTANT, "accountant")                           # tasks:complete, not theirs
    r = _submission(api_client, task, ACCOUNTANT, document_id=shot.id)
    assert r.status_code == 403
    r = _submission(api_client, task, ACCOUNTANT, document_id=other.id,
                    submitted_at="2099-01-01T00:00:00Z")      # authorized before validated
    assert r.status_code == 403
    grant("viewer@deraah.test", "viewer")                     # no tasks:complete at all
    assert _submission(api_client, task, "viewer@deraah.test",
                       document_id=shot.id).status_code == 403
    session.expire_all()
    assert case.portal_request_no is None and task.state == "escalated"
    assert session.query(User).filter_by(email=ACCOUNTANT).one() is not None
    masar = tasks(session, case)["masar_clearance_request"]   # another step of the case
    assert _submission(api_client, masar, document_id=shot.id).status_code == 409
