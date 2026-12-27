"""Renewal v5 follow-ups (the findings on PR #164): a handed-off close_case is closed with
its archive record written in the same transaction, once; a license download closed by
hand needs the new expiry date and the asset takes it; a Nafath step waiting for the
robot's reading can be given back to the robot; a robot's repeated refused result is 409.
No network."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_CASE_STATES,
    AgentStep,
    AuditLog,
    Branch,
    Case,
    RobotDefinition,
    RobotRun,
    RobotRunStep,
    Task,
    User,
)
from app.services import agent_checks, robot_results, stage_gate
from app.services.access import load_principal
from app.services.handoff import HandoffError, close_handoff, hand_to_human
from app.services.robot_errors import RobotError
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

OFFICER = "officer@deraah.test"
NEW_EXPIRY = (T0 + timedelta(days=400)).date().isoformat()


@pytest.fixture
def case(session: Session, branch: Branch, grant) -> Case:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    return open_v5_case(session, branch)


def _stage(api_client: TestClient, case: Case, key: str) -> dict:
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    return next(s for s in detail["stages"] if s["key"] == key)


def _complete(api_client: TestClient, task: Task, **body: object):  # noqa: ANN202
    return api_client.post(f"/api/v1/tasks/{task.id}/complete", headers=auth(MANAGER),
                           json=body)


def _archives(session: Session) -> int:
    return session.query(AuditLog).filter_by(action="case.archive").count()


# --- 1. close_case handed to a person -------------------------------------------------------


def test_a_person_closes_the_handed_close_step_and_the_archive_is_written_once(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="close_case")
    hand_to_human(session, task, "ثقة الوكيل منخفضة", 0.4, T0)
    session.commit()
    assert _archives(session) == 0
    r = _complete(api_client, task, note="روجعت المراحل كلها")
    assert r.status_code == 200 and r.json()["state"] == "done", r.text
    row = session.query(AuditLog).filter_by(action="case.archive").one()
    assert [s["no"] for s in row.after["stages"]] == list(range(1, 13))
    assert all(s["proof"] for s in row.after["stages"][:11])
    assert _stage(api_client, case, "archive")["status"] == "done_with_proof"
    assert step(session, case).action == "closed"           # the engine does not write a second
    session.expire_all()
    assert case.state == "closed" and _archives(session) == 1
    assert stage_gate.archive(session, case, T0) is False   # idempotent
    assert _archives(session) == 1


def test_the_close_step_is_refused_and_nothing_is_archived_over_an_unproven_stage(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="close_case")
    for run in session.query(RobotRun).filter_by(action="check_status"):
        run.result_json = {"status": "under_review"}         # stage 10's proof is gone
    hand_to_human(session, task, "ثقة الوكيل منخفضة", 0.4, T0)
    session.commit()
    r = _complete(api_client, task, note="روجعت")
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    session.expire_all()
    assert _archives(session) == 0 and task.state != "done"


def test_a_case_cancelled_while_the_close_waited_is_not_archived(
        session: Session, case: Case) -> None:
    task = advance(session, case, until="close_case")
    hand_to_human(session, task, "ثقة الوكيل منخفضة", 0.4, T0)
    session.commit()
    assert case.state in ACTIVE_CASE_STATES
    # Another transaction cancelled the case after this one had loaded it.
    session.execute(update(Case).where(Case.id == case.id).values(state="cancelled")
                    .execution_options(synchronize_session=False))
    with pytest.raises(HandoffError) as refused:
        stage_gate.require(session, task, None, T0)
    assert refused.value.status == 409 and refused.value.code is None
    assert _archives(session) == 0 and stage_gate.archive(session, case, T0) is False


# --- 2. the license downloaded by hand ------------------------------------------------------


def _handed_download(session: Session, case: Case) -> tuple[Task, int]:
    task = advance(session, case, until="download_license")
    hand_to_human(session, task, "فشل الروبوت", 1.0, T0)
    shot = add_doc(session, case, "evidence", task.assignee_id)
    session.commit()
    return task, shot.id


def test_a_download_closed_by_hand_needs_the_new_expiry_date(
        api_client: TestClient, session: Session, case: Case) -> None:
    task, file_id = _handed_download(session, case)
    r = _complete(api_client, task, note="نزّلتها بنفسي", evidence_file_id=file_id)
    assert r.status_code == 409 and r.json()["code"] == "proof_missing"
    assert "تاريخ الانتهاء الجديد" in r.json()["detail"].split("الناقص:")[1]
    assert "ملف الرخصة" not in r.json()["detail"].split("الناقص:")[1]
    stage = _stage(api_client, case, "license")
    assert stage["status"] != "done_with_proof"
    for bad in ("2020-01-01", T0.date().isoformat()):         # not after today
        r = _complete(api_client, task, note="x", evidence_file_id=file_id,
                      new_expiry_date=bad)
        assert r.status_code == 422, r.text
    session.expire_all()
    assert task.state != "done"


def test_a_hand_off_takes_one_decision(session: Session, case: Case) -> None:
    task, file_id = _handed_download(session, case)
    who = load_principal(session, session.query(User).filter_by(email=MANAGER).one())
    # Another request closed the hand-off after this one had read the task.
    session.execute(update(Task).where(Task.id == task.id).values(state="done")
                    .execution_options(synchronize_session=False))
    with pytest.raises(HandoffError) as refused:
        close_handoff(session, who, task.id, "تاريخ آخر", file_id, T0,
                      new_expiry=date(2028, 6, 1))
    assert refused.value.status == 409 and "غير محوّلة" in refused.value.message
    assert "new_expiry_date" not in (task.check_result or {})


def test_today_for_the_new_expiry_is_the_riyadh_day(session: Session, case: Case) -> None:
    task, file_id = _handed_download(session, case)
    late = datetime(2026, 12, 27, 21, 30)                     # already 28 December in Riyadh
    with pytest.raises(HandoffError) as refused:
        stage_gate.require(session, task, file_id, late, date(2026, 12, 28))
    assert refused.value.status == 422
    assert stage_gate.require(session, task, file_id, late, date(2026, 12, 29)) == "2026-12-29"


def test_the_date_given_by_hand_proves_the_stage_and_renews_the_asset(
        api_client: TestClient, session: Session, case: Case) -> None:
    task, file_id = _handed_download(session, case)
    before = case.asset.expiry_date
    r = _complete(api_client, task, note="نزّلتها بنفسي", evidence_file_id=file_id,
                  new_expiry_date=NEW_EXPIRY)
    assert r.status_code == 200 and r.json()["state"] == "done", r.text
    stage = _stage(api_client, case, "license")
    assert stage["status"] == "done_with_proof"
    assert {p["kind"]: (p["state"], p["value"], p["document_id"]) for p in stage["proof"]} == {
        "license_file": ("present", None, file_id), "new_expiry": ("present", NEW_EXPIRY, None)}
    row = session.query(AuditLog).filter_by(action="task.human_decision").one()
    assert row.after["new_expiry_date"] == NEW_EXPIRY
    assert advance(session, case) is None                    # the case closes
    session.expire_all()
    assert case.state == "closed" and before != case.asset.expiry_date
    assert case.asset.expiry_date.isoformat() == NEW_EXPIRY
    assert case.asset.expiry_update_due_at is None
    assert session.query(AuditLog).filter_by(action="asset.renewed").count() == 1


def test_the_expiry_date_has_no_place_on_another_task(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="request_documents")   # a person's own step
    r = _complete(api_client, task, new_expiry_date=NEW_EXPIRY)
    assert r.status_code == 422
    handed = advance(session, case, until="attach_documents")
    hand_to_human(session, handed, "فشل الروبوت", 1.0, T0)
    shot = add_doc(session, case, "evidence", handed.assignee_id)
    session.commit()
    r = _complete(api_client, handed, note="x", evidence_file_id=shot.id,
                  new_expiry_date=NEW_EXPIRY)
    assert r.status_code == 422
    session.expire_all()
    assert handed.state != "done"


# --- 4. the Nafath reading: status and the way back to the robot ----------------------------


def _queued_reading(session: Session, task: Task) -> RobotRun:
    session.expire_all()
    return session.query(RobotRun).filter(
        RobotRun.task_id == task.id, RobotRun.action == "read_nafath_status",
        RobotRun.status.in_(("queued", "ready"))).one()


def _finish_run(session: Session, run: RobotRun, result: dict[str, str]) -> None:
    run.status, run.result_json, run.finished_at = "done", result, T0
    session.add(RobotRunStep(tenant_id=run.tenant_id, run_id=run.id, seq=10,
                             name="open_portal", status="success", screenshot_key="k/s"))
    session.commit()


def _recheck(api_client: TestClient, task: Task, email: str = MANAGER):  # noqa: ANN202
    return api_client.post(f"/api/v1/tasks/{task.id}/proof-recheck", headers=auth(email))


def test_a_handed_nafath_step_with_the_reading_stored_is_not_blocked(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="nafath_verify")
    add_run(session, task, "read_nafath_status", {"approved": "true", "read_at": "x"})
    hand_to_human(session, task, "ثقة الوكيل منخفضة", 0.4, T0)
    session.commit()
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    stage = next(s for s in detail["stages"] if s["key"] == "nafath")
    assert stage["status"] == "needs_human"
    assert detail["current_stage"]["status"] == detail["stage"]["status"] == "needs_human"
    assert _recheck(api_client, task).status_code == 409      # nothing to read again
    r = _complete(api_client, task, note="القراءة مخزَّنة وموافَق عليها")
    assert r.status_code == 200 and r.json()["state"] == "done"
    assert _stage(api_client, case, "nafath")["status"] == "done_with_proof"


def test_a_blocked_nafath_step_goes_back_to_the_robot_and_is_proven_by_a_new_reading(
        api_client: TestClient, session: Session, case: Case, grant) -> None:  # noqa: ANN001
    task = advance(session, case, until="nafath_verify")
    add_run(session, task, "read_nafath_status", {"approved": "false", "read_at": "x"})
    hand_to_human(session, task, "لم تظهر الموافقة في بلدي", 1.0, T0)
    session.commit()
    assert _stage(api_client, case, "nafath")["status"] == "blocked"
    grant(OFFICER, "accountant")                              # tasks:complete, not theirs
    assert _recheck(api_client, task, OFFICER).status_code == 403
    grant("viewer@deraah.test", "viewer")
    assert _recheck(api_client, task, "viewer@deraah.test").status_code == 403
    session.expire_all()
    assert task.state != "pending"
    r = _recheck(api_client, task)
    assert r.status_code == 200 and r.json()["state"] == "pending", r.text
    session.expire_all()
    assert task.check_result is None and task.assignee_id is None
    assert case.state == "in_progress"
    row = session.query(AuditLog).filter_by(action="task.proof_recheck").one()
    assert row.actor == MANAGER and row.after["missing"] == ["nafath_reading"]
    assert session.query(AgentStep).filter_by(tool="proof_recheck").count() == 1
    assert _stage(api_client, case, "nafath")["status"] == "running"
    assert _recheck(api_client, task).status_code == 409      # no longer a hand-off
    new = _queued_reading(session, task)                      # the robot reads again
    assert new.requested_by is not None and row.after["robot_run_id"] == new.id
    assert agent_checks.request_agent_run(session, task, T0).id == new.id   # the agent waits
    _finish_run(session, new, {"approved": "true", "read_at": "y"})
    finish(session, task, proof=False)                        # the agent passes the check
    step(session, case)
    assert _stage(api_client, case, "nafath")["status"] == "done_with_proof"
    assert current(session, case).step.key == "request_documents"


def test_a_recheck_reads_again_after_three_failed_runs_and_needs_an_active_robot(
        api_client: TestClient, session: Session, case: Case) -> None:
    task = advance(session, case, until="nafath_verify")
    for _ in range(3):
        failed = add_run(session, task, "read_nafath_status", {})
        failed.status, failed.error_code = "failed", "SYSTEM_ERROR"
    hand_to_human(session, task, "فشل الروبوت ثلاث مرات", 1.0, T0)
    session.commit()
    with pytest.raises(agent_checks.CheckError):              # the agent itself is stopped
        agent_checks.request_agent_run(session, task, T0)
    session.rollback()
    robot = session.query(RobotDefinition).filter_by(action="read_nafath_status").one()
    robot.is_active = False
    session.commit()
    r = _recheck(api_client, task)                            # nobody could read it
    assert r.status_code == 409, r.text
    session.expire_all()
    assert task.state != "pending" and (task.check_result or {}).get("handoff") is True
    assert session.query(AuditLog).filter_by(action="task.proof_recheck").count() == 0
    robot.is_active = True
    session.commit()
    assert _recheck(api_client, task).status_code == 200
    assert _queued_reading(session, task).status in ("queued", "ready")


def test_the_recheck_is_for_a_robot_only_proof_and_stays_in_scope(
        api_client: TestClient, session: Session, case: Case, grant) -> None:  # noqa: ANN001
    task = advance(session, case, until="attach_documents")
    hand_to_human(session, task, "فشل الروبوت", 1.0, T0)
    session.commit()
    assert _recheck(api_client, task).status_code == 409      # a person can prove this one
    assert _recheck(api_client, tasks(session, case)["request_documents"]).status_code == 409
    session.add(Branch(tenant_id=case.tenant_id, company_id=case.asset.branch.company_id,
                       code="JED-001", name="فرع جدة", city="جدة"))
    session.commit()
    grant("far@deraah.test", "licensing_manager", "branch", "JED-001")
    assert _recheck(api_client, task, "far@deraah.test").status_code == 404   # out of scope
    assert api_client.post("/api/v1/tasks/2147483000/proof-recheck",
                           headers=auth(MANAGER)).status_code == 404
    assert api_client.post(f"/api/v1/tasks/{task.id}/proof-recheck").status_code == 401


# --- 5. a robot repeats a result refused for its missing proof ------------------------------


def test_a_repeated_done_result_refused_for_missing_proof_is_a_409(session: Session,
                                                                   case: Case) -> None:
    """Intended (robot contract §5.3): the run is over; the repeat changes nothing."""
    task = advance(session, case, until="submit_renewal")
    run = add_run(session, task, "submit_renewal", {}, shot=False)
    run.status, run.result_json, run.finished_at = "running", None, None
    session.commit()
    body = {"status": "done", "contract_version": "3",
            "output": {"request_number": "REQ-1", "already_submitted": "false",
                       "sadad_bill_number": "S", "fee_amount": "1", "portal_status": "x"}}
    robot_results.record_result(session, run, body, T0)       # accepted once, stored failed
    session.expire_all()
    assert (run.status, run.error_code) == ("failed", "SYSTEM_ERROR")
    with pytest.raises(RobotError) as refused:
        robot_results.record_result(session, run, body, T0)
    assert refused.value.status == 409
    session.expire_all()
    assert (run.status, run.error_code) == ("failed", "SYSTEM_ERROR")
