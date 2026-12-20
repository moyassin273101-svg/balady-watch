"""P2.6 pieces outside the demo: the asset renewed when a case closes, the scripted agent
model refused in production, and a person's step with no role holder."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from agents.renewal.llm import LLMConfigError, build_model
from app.models import (
    AgentStep,
    Alert,
    AuditLog,
    Case,
    PortalAccount,
    RobotDefinition,
    RobotRun,
    Task,
)
from app.services import engine
from app.services.cases import open_due_cases
from app.services.renewal import apply_new_expiry
from app.services.robot_registry import ensure_robot_setup
from app.services.templates import ensure_templates
from app.tenancy import DEFAULT_TENANT_ID as T

from .steps import task_at

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

NOW = datetime(2026, 12, 8, 9, 0)


@pytest.fixture
def case(session: Session, add_license) -> Case:
    add_license("balady", 40)
    add_license("civil_defense", 300)
    ensure_templates(session)
    ensure_robot_setup(session, T)
    session.commit()
    [c] = open_due_cases(session, today=NOW.date(), tenant_id=T)
    return c


def _download(session: Session, case: Case, expiry: str) -> None:
    """A done download run of the case, as the robot's result callback leaves it."""
    step = next(s for s in case.template.steps if s.key == "download_license")
    definition = session.query(RobotDefinition).filter_by(action="download_license").first()
    account = session.query(PortalAccount).first()
    task = Task(tenant_id=T, case_id=case.id, step_id=step.id, state="done")
    session.add(task)
    session.flush()
    session.add(RobotRun(tenant_id=T, case_id=case.id, task_id=task.id,
                         action="download_license", mode="attended", provider="mock",
                         status="done", created_at=NOW, robot_definition_id=definition.id,
                         portal_account_id=account.id,
                         result_json={"new_expiry_date": expiry}))
    session.flush()


def test_a_closing_case_takes_the_new_expiry(session: Session, case: Case) -> None:
    _download(session, case, "2028-01-31")
    assert apply_new_expiry(session, case, NOW) == date(2028, 1, 31)
    assert (case.asset.expiry_date, case.asset.status) == (date(2028, 1, 31), "active")
    row = session.query(AuditLog).filter_by(action="asset.renewed").one()
    assert (row.actor, row.after["expiry_date"]) == ("system", "2028-01-31")
    step = session.query(AgentStep).filter_by(case_id=case.id).one()
    assert "2028-01-31" in step.summary_ar


@pytest.mark.parametrize("raw", ["1449-07-15", "15/07/1449", "غير مقروء"])
def test_an_unreadable_or_hijri_date_is_left_for_a_person(session: Session, case: Case,
                                                          raw: str) -> None:
    before = case.asset.expiry_date
    _download(session, case, raw)
    assert apply_new_expiry(session, case, NOW) is None
    assert case.asset.expiry_date == before
    assert not session.query(AuditLog).filter_by(action="asset.renewed").count()
    assert "يلزم تحديثه يدويًا" in session.query(AgentStep).one().summary_ar


def test_no_download_changes_nothing(session: Session, case: Case) -> None:
    assert apply_new_expiry(session, case, NOW) is None
    assert not session.query(AgentStep).count()


def _alerts(session: Session, case: Case) -> tuple[int, int]:
    """One old expiry alert on the case's asset and one on another asset; their ids."""
    other_asset = next(a for a in case.asset.branch.licenses if a.id != case.asset.id)
    mine = Alert(tenant_id=T, asset_id=case.asset.id, level="warn", message="متبقي 40 يوم")
    theirs = Alert(tenant_id=T, asset_id=other_asset.id, level="info", message="متبقي 300 يوم")
    session.add_all([mine, theirs])
    session.flush()
    return mine.id, theirs.id


def test_renewal_clears_the_assets_old_expiry_alerts(session: Session, case: Case) -> None:
    mine, theirs = _alerts(session, case)
    _download(session, case, "2028-01-31")
    apply_new_expiry(session, case, NOW)
    assert session.get(Alert, mine) is None
    assert session.get(Alert, theirs) is not None              # another asset keeps its own
    row = session.query(AuditLog).filter_by(action="asset.renewed").one()
    assert row.after["alerts_cleared"] == 1
    [kept] = row.before["alerts"]                              # what was deleted is audited
    assert (kept["id"], kept["level"]) == (mine, "warn")


def test_an_unrenewed_asset_keeps_its_alerts(session: Session, case: Case) -> None:
    mine, _ = _alerts(session, case)
    _download(session, case, "1449-07-15")
    apply_new_expiry(session, case, NOW)
    session.expire_all()
    assert session.get(Alert, mine) is not None


def test_a_persons_step_without_a_role_holder_goes_to_the_licensing_manager(
        session: Session, case: Case, grant) -> None:
    grant("lm@deraah.test", "licensing_manager")
    first = task_at(case, "check_requirements")
    first.state = "done"
    session.commit()
    engine.step_case(session, T, case.id, NOW)       # no branch officer on the branch
    task = session.query(Task).filter_by(case_id=case.id).order_by(Task.id.desc()).first()
    assert (task.step.key, task.state) == ("complete_documents", "assigned")
    assert task.assignee.email == "lm@deraah.test"
    assert task.due_at == NOW + timedelta(minutes=task.step.sla_minutes)


def test_the_scripted_model_is_refused_in_production(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_MODEL", "scripted")
    assert build_model().model_name == "scripted"
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(LLMConfigError, match="production"):
        build_model()
