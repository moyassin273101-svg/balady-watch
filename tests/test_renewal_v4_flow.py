"""Renewal v4 end to end on the real template (renewal v4 design §a–§e): the tenant is
switched to v4, the mock batch robot drives the Masar steps over the API, the engine
branches, and the reply step's waiting stages fire at 3 and 7 days. No network."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Alert, Asset, Branch, Case, MasarRequest, Notification, Task
from app.services import audit, engine, renewal_version
from app.services import robot_clients as clients
from app.services.cases import open_due_cases
from app.tenancy import DEFAULT_TENANT_ID as T
from orchestrator.mock_batch import MockBatchRobot
from tests.conftest import auth
from tests.test_renewal_switch import masar_ready

OPEN, READ = "masar_open_request", "masar_read_reply"
MANAGER = "manager@deraah.test"
TODAY = date(2026, 12, 21)
T0 = datetime(2026, 12, 21, 9, 0)


@pytest.fixture
def v4(session: Session, branch: Branch, grant) -> dict:  # noqa: ANN001
    """A tenant on v4 with one Balady license due, its case opened, and the robot token."""
    grant(MANAGER, "licensing_manager")
    masar_ready(session)
    renewal_version.set_version(session, T, "balady_renewal", 4, audit.CLI)
    session.add_all([
        Asset(tenant_id=T, branch_id=branch.id, kind="balady", number="LIC-V4",
              expiry_date=date(2027, 2, 1)),
        Asset(tenant_id=T, branch_id=branch.id, kind="civil_defense", number="CD-V4",
              expiry_date=date(2027, 9, 1))])
    session.commit()
    [case] = open_due_cases(session, today=TODAY)
    issued = clients.create(session, T, audit.CLI, key="masar_daily",
                            display_name_ar="روبوت مسار", actions=[OPEN, READ])
    session.commit()
    return {"case": case, "token": issued.token}


def _tasks(session: Session, case: Case) -> dict[str, Task]:
    session.expire_all()
    return {t.step.key: t for t in case.tasks}


def _step(session: Session, case: Case, now: datetime = T0) -> engine.Next:
    session.expire_all()                  # the robot's API calls wrote in another session
    return engine.step_case(session, T, case.id, now)


def _opened(api_client: TestClient, session: Session, v4: dict) -> MasarRequest:
    case = v4["case"]
    _step(session, case)
    assert [v["verdict"] for v in MockBatchRobot(api_client, v4["token"]).run(OPEN)] == [
        "recorded"]
    _step(session, case)
    request = session.query(MasarRequest).one()
    request.opened_at = T0                       # the clock of the waiting stages
    session.commit()
    assert _tasks(session, case)["masar_clearance_reply"].state == "pending"
    return request


def test_no_closure_goes_on_with_v3s_steps(api_client: TestClient, session: Session,
                                          v4: dict) -> None:
    case = v4["case"]
    assert case.template.version == 4
    _opened(api_client, session, v4)
    assert [v["verdict"] for v in MockBatchRobot(api_client, v4["token"]).run(READ)] == [
        "recorded"]
    _step(session, case)
    tasks = _tasks(session, case)
    assert tasks["masar_clearance_reply"].outcome == "no_closure"
    assert tasks["closure_decision"].state == "skipped"
    assert tasks["submit_renewal"].state == "pending"           # v3 from here, unchanged
    for key in [s.key for s in sorted(case.template.steps, key=lambda s: s.seq)][3:]:
        tasks = _tasks(session, case)
        if key not in tasks:
            _step(session, case)
            tasks = _tasks(session, case)
        tasks[key].state = "done"
        session.commit()
    assert _step(session, case).action == "closed"
    session.expire_all()
    assert case.state == "closed" and case.outcome is None


def test_closure_waits_for_the_managers_decision(api_client: TestClient, session: Session,
                                                v4: dict) -> None:
    case = v4["case"]
    _opened(api_client, session, v4)
    MockBatchRobot(api_client, v4["token"], "closure").run(READ)
    _step(session, case)
    tasks = _tasks(session, case)
    decision = tasks["closure_decision"]
    assert decision.state == "assigned" and decision.assignee.email == MANAGER
    assert "submit_renewal" not in tasks
    r = api_client.post(f"/api/v1/tasks/{decision.id}/complete", headers=auth(MANAGER),
                        json={"note": "نقل", "outcome": "transfer"})
    assert r.status_code == 409 and "قرار الإغلاق" in r.json()["detail"]   # its own action


def test_a_reply_that_never_comes_alerts_at_3_days_and_escalates_at_7(
        api_client: TestClient, session: Session, v4: dict) -> None:
    case = v4["case"]
    _opened(api_client, session, v4)
    reply = _tasks(session, case)["masar_clearance_reply"]
    nxt = _step(session, case, T0 + timedelta(days=2))
    assert nxt.wait_seconds == int(timedelta(days=1).total_seconds()) + 1
    assert session.query(Alert).filter_by(level="warn").count() == 0
    nxt = _step(session, case, T0 + timedelta(days=3, hours=1))
    session.expire_all()
    assert reply.sla_stage == 1 and reply.state == "pending"     # still the robot's
    [alert] = session.query(Alert).filter_by(level="warn").all()
    assert "لم تصل إفادة الإخلاء" in alert.message
    assert session.query(Notification).filter_by(kind="reminder").count() == 1
    assert nxt.wait_seconds == int(timedelta(days=3, hours=23).total_seconds()) + 1
    _step(session, case, T0 + timedelta(days=3, hours=5))        # nothing sent twice
    assert session.query(Notification).filter_by(kind="reminder").count() == 1
    _step(session, case, T0 + timedelta(days=7, hours=1))
    session.expire_all()
    assert reply.sla_stage == 2 and case.state == "escalated"
    assert session.query(Alert).filter_by(level="escalate").count() == 1
    assert session.query(Notification).filter_by(kind="escalated").count() >= 1
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    view = next(t for t in detail["timeline"] if t["id"] == reply.id)
    assert view["waiting_ar"].startswith("في انتظار إفادة مسار منذ")
    # The reply still arrives: the case goes on.
    MockBatchRobot(api_client, v4["token"]).run(READ)
    session.expire_all()
    assert reply.state == "done" and case.state == "in_progress"


def test_both_stages_at_once_act_on_the_last_only(api_client: TestClient, session: Session,
                                                 v4: dict) -> None:
    """The worker was down past both: one escalation, no late reminder."""
    case = v4["case"]
    _opened(api_client, session, v4)
    _step(session, case, T0 + timedelta(days=9))
    assert session.query(Notification).filter_by(kind="reminder").count() == 0
    assert session.query(Alert).filter_by(level="escalate").count() == 1


def test_thresholds_come_from_env_with_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services.masar_wait import thresholds
    assert thresholds() == (3, 7)
    monkeypatch.setenv("MASAR_REPLY_ALERT_DAYS", "2")
    monkeypatch.setenv("MASAR_REPLY_ESCALATE_DAYS", "5")
    assert thresholds() == (2, 5)
    monkeypatch.setenv("MASAR_REPLY_ESCALATE_DAYS", "2")       # not after the alert
    assert thresholds() == (3, 7)
    monkeypatch.setenv("MASAR_REPLY_ESCALATE_DAYS", "nope")
    assert thresholds() == (3, 7)


def test_confirm_branch_still_needs_an_uncertain_branch_under_v4(
        api_client: TestClient, session: Session, v4: dict) -> None:
    case = v4["case"]
    _step(session, case)
    MockBatchRobot(api_client, v4["token"], "uncertain").run(OPEN)
    task = _tasks(session, case)["masar_clearance_request"]
    assert task.state == "escalated"
    url = f"/api/v1/tasks/{task.id}/masar-branch"
    task.check_result = {**task.check_result, "code": "RETRY_NEEDS_CHECK"}
    session.commit()
    assert api_client.post(url, headers=auth(MANAGER),
                           json={"masar_branch_name": "العليا"}).status_code == 409
    task.check_result = {**task.check_result, "code": "BRANCH_MATCH_UNCERTAIN"}
    session.commit()
    assert api_client.post(url, headers=auth(MANAGER),
                           json={"masar_branch_name": "العليا"}).status_code == 200


def test_an_escalated_reply_step_is_not_finished_with_done(
        api_client: TestClient, session: Session, v4: dict) -> None:
    """"تم" with an outcome would skip the Masar request's rules: its own action (409)."""
    _opened(api_client, session, v4)
    reply = _tasks(session, v4["case"])["masar_clearance_reply"]
    reply.state = "escalated"
    session.commit()
    r = api_client.post(f"/api/v1/tasks/{reply.id}/complete", headers=auth(MANAGER),
                        json={"note": "لا إغلاق", "outcome": "no_closure"})
    assert r.status_code == 409 and "إفادة الإخلاء" in r.json()["detail"]
    session.expire_all()
    assert reply.state == "escalated" and reply.outcome is None


def test_a_disabled_reply_robot_still_has_its_request_watched(
        api_client: TestClient, session: Session, v4: dict) -> None:
    from app.models import RobotDefinition
    case = v4["case"]
    _opened(api_client, session, v4)
    for d in session.query(RobotDefinition).filter_by(action=READ):
        d.is_active = False
    session.commit()
    _step(session, case, T0 + timedelta(days=3, hours=1))
    assert session.query(Alert).filter_by(level="warn").count() == 1
    detail = api_client.get(f"/api/v1/cases/{case.id}", headers=auth(MANAGER)).json()
    reply = _tasks(session, case)["masar_clearance_reply"]
    assert next(t for t in detail["timeline"] if t["id"] == reply.id)["waiting_ar"]
