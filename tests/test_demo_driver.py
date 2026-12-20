"""The demo's happy path and failure path without Temporal (P2.6): the real engine, the
real agent with the scripted model, the mock robot through the callback checks, and the
people's actions through their services (app/services/demo_driver.py)."""
from collections.abc import Iterator
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from agents.renewal import run_check
from agents.renewal.scripted import scripted_model
from app.models import AgentStep, AuditLog, Case, CaseEvent, Notification, RobotRun, Task
from app.runtime import ProductionRefusedError
from app.services.cases import open_due_cases
from app.services.demo_driver import act, drive, run_live
from app.services.seed import seed_base
from app.services.storage import MemoryStorage, set_storage
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_date, utc_now

from .steps import step_keys

# one clock for the whole module: the seed, the engine, the agent and the mock robot
NOW = utc_now()
TODAY = riyadh_date(NOW)


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


def check(session: Session, task_id: int) -> None:
    run_check(session, task_id, model=scripted_model(), today=TODAY, now=NOW, tenant_id=T)


def _case(session: Session, code: str) -> Case:
    seed_base(session, T, TODAY)
    cases = open_due_cases(session, today=TODAY, tenant_id=T)
    return next(c for c in cases if c.asset.branch.code == code and c.asset.kind == "balady")


def test_the_happy_path_closes_the_case_with_a_new_expiry(session: Session) -> None:
    case = _case(session, "BRD-006")                  # Civil Defense valid after Balady
    old_expiry = case.asset.expiry_date
    assert drive(session, T, case.id, check, at=NOW) == "closed"
    session.expire_all()
    case = session.get(Case, case.id)
    assert case.state == "closed"
    assert case.asset.expiry_date == TODAY + timedelta(days=365) != old_expiry
    states = {t.step.key: t.state for t in case.tasks}
    assert set(states.values()) == {"done"}, states
    assert len(states) == len(case.template.steps)
    renewed = session.query(AuditLog).filter_by(action="asset.renewed").one()
    assert renewed.after["case_id"] == case.id
    kinds = {n.kind for n in session.query(Notification).filter(
        Notification.task_id.in_([t.id for t in case.tasks]))}
    assert {"assigned", "nafath"} <= kinds
    tools = [s.tool for s in session.query(AgentStep).filter_by(case_id=case.id)
             .order_by(AgentStep.id)]
    assert step_keys(case)[0] == "submit_renewal"           # v3: the robot first
    assert "request_robot_run" in tools and tools[-1] == "workflow"
    submitted = session.query(AuditLog).filter_by(action="asset.in_renewal").one()
    assert submitted.after["case_id"] == case.id and submitted.after["run_id"]
    assert (case.asset.status, case.asset.status_before_renewal) == ("active", None)
    events = [e.type for e in session.query(CaseEvent).filter_by(case_id=case.id)
              .order_by(CaseEvent.id)]
    assert events[0] == "case" and events[-1] == "case"
    assert {"task", "robot_run", "robot_step", "agent_step"} <= set(events)


def test_an_expired_civil_defense_goes_to_a_person_with_the_reason(session: Session) -> None:
    case = _case(session, "JED-014")                  # Civil Defense ends before Balady
    assert drive(session, T, case.id, check, at=NOW) == "wait"
    session.expire_all()
    first = session.query(Task).filter_by(case_id=case.id).order_by(Task.id).first()
    assert first.step.key == "submit_renewal" and first.state == "escalated"
    assert first.check_result["handoff"] is True
    assert session.query(RobotRun).filter_by(case_id=case.id).count() == 0   # never ran
    assert "الدفاع المدني" in first.check_result["reason"]
    assert first.assignee.email == "licensing.manager@deraah.test"
    assert session.get(Case, case.id).state == "waiting_human"


def test_without_people_a_case_stops_at_the_first_persons_task(session: Session) -> None:
    case = _case(session, "BRD-006")
    assert drive(session, T, case.id, check, people=False, at=NOW) == "wait"
    task = session.query(Task).filter_by(case_id=case.id).order_by(Task.id.desc()).first()
    assert (task.step.key, task.state) == ("submit_renewal", "pending")  # the operator's


def test_the_driver_refuses_production(session: Session, monkeypatch) -> None:
    case = _case(session, "BRD-006")
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(ProductionRefusedError):
        drive(session, T, case.id, check, at=NOW)
    with pytest.raises(ProductionRefusedError):
        act(session, T, case.id, NOW)
    with pytest.raises(ProductionRefusedError):
        run_live(lambda: session, T, case.id, timeout=1)
