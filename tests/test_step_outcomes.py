"""Step outcomes (docs/features/renewal-v4-design.md §b): a finished step's outcome chooses
the next step; the steps between are skipped, END closes the case without a renewal.

The cases run on a test template (`branching` fixture): the v3 steps behind two person
steps that branch, as v4 will (the Masar steps come in later PRs)."""
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import AgentStep, Alert, Asset, AuditLog, Case, User
from app.portals import registry
from app.portals.adapters.balady import ADAPTER, BALADY_RENEWAL
from app.services import engine
from app.services.cases import open_due_cases
from app.templates import DAY, END, StepDef, TemplateDef, outcome_problems
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY, auth
from .steps import open_task, task_at, task_keys
from .test_cases import _asset

NOW = datetime(2026, 1, 1, 9, 0)
MANAGER = "licensing.manager@deraah.test"
OFFICER = "officer@deraah.test"

ASK = StepDef(1, "clearance", "إفادة الإخلاء", "human", default_role="licensing_manager",
              sla_minutes=3 * DAY, outcomes=("no_closure", "closure"),
              next_by_outcome=(("no_closure", "submit_renewal"),
                               ("closure", "closure_decision")))
DECIDE = StepDef(2, "closure_decision", "قرار الإغلاق", "human",
                 default_role="licensing_manager", sla_minutes=2 * DAY,
                 outcomes=("transfer", "cancel"),
                 next_by_outcome=(("transfer", END), ("cancel", END)))
BRANCHING = TemplateDef(
    kind="balady_renewal", asset_kind="balady", name="تجديد رخصة بلدي", version=90,
    steps=(ASK, DECIDE, *(replace(s, seq=s.seq + 2) for s in BALADY_RENEWAL.steps)))


@pytest.fixture
def branching() -> Iterator[None]:
    registry.register(replace(ADAPTER, template=BRANCHING))
    yield
    registry.unregister("balady")


@pytest.fixture
def case(session: Session, branch, grant, branching) -> Case:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    _asset(session, branch.id, "civil_defense", 400, number="CD-1")
    [c] = open_due_cases(session, today=TODAY)
    engine.step_case(session, T, c.id, NOW)
    return c


def finish(session: Session, case: Case, key: str, outcome: str | None) -> None:
    task = task_at(case, key)
    task.state, task.outcome, task.completed_at = "done", outcome, NOW
    session.commit()


def step(session: Session, case: Case) -> engine.Next:
    return engine.step_case(session, T, case.id, NOW)


def states(case: Case) -> dict[str, str]:
    return {t.step.key: t.state for t in case.tasks}


# --- The template rule ------------------------------------------------------------------


def test_the_registered_templates_branch_only_forward() -> None:
    for t in registry.templates():
        assert outcome_problems(t.steps) == [], t.kind
    assert outcome_problems(BRANCHING.steps) == []


@pytest.mark.parametrize("bad, problem", [
    (replace(ASK, next_by_outcome=(("no_closure", "clearance"), ("closure", END))),
     "must jump forward"),
    (replace(ASK, next_by_outcome=(("no_closure", END),)), "name every outcome"),
    (replace(ASK, outcomes=("x", "x"), next_by_outcome=(("x", END),)), "without repeats"),
    (replace(ASK, type="approval"), "cannot have outcomes"),
    (replace(ASK, next_by_outcome=(("no_closure", "nowhere"), ("closure", END))),
     "must jump forward"),
])
def test_a_wrong_branch_is_refused(bad: StepDef, problem: str) -> None:
    assert any(problem in p for p in outcome_problems((bad, DECIDE))), problem


def test_old_templates_store_no_outcomes(session: Session, case: Case) -> None:
    linear = [s for s in case.template.steps if s.key not in ("clearance", "closure_decision")]
    assert all(s.outcomes is None and s.next_by_outcome is None for s in linear)
    assert task_at(case, "clearance").step.outcomes == ["no_closure", "closure"]


# --- The engine -------------------------------------------------------------------------


def test_no_closure_skips_the_decision_and_goes_to_the_submission(session: Session,
                                                                  case: Case) -> None:
    finish(session, case, "clearance", "no_closure")
    step(session, case)
    assert task_keys(case) == ["clearance", "closure_decision", "submit_renewal"]
    skipped = task_at(case, "closure_decision")
    assert skipped.state == "skipped" and skipped.note == "branch:no_closure"
    assert open_task(case).step.key == "submit_renewal"
    audit = session.query(AuditLog).filter_by(action="task.skip").one()
    assert audit.after["reason"] == "branch" and audit.after["from"] == "clearance"
    note = session.query(AgentStep).filter_by(case_id=case.id, tool="workflow").one()
    assert "تقديم طلب التجديد" in note.summary_ar and note.output_json["skipped"] == [
        "closure_decision"]
    before = len(case.tasks)
    step(session, case)                                            # idempotent
    assert len(case.tasks) == before


def test_closure_opens_the_decision_then_the_decision_ends_the_case(session: Session,
                                                                    case: Case) -> None:
    finish(session, case, "clearance", "closure")
    step(session, case)
    assert open_task(case).step.key == "closure_decision"
    finish(session, case, "closure_decision", "transfer")
    assert step(session, case) == engine.Next("closed")
    assert case.state == "closed" and case.outcome == "transfer"
    after = [k for k in task_keys(case) if k not in ("clearance", "closure_decision")]
    assert after and all(states(case)[k] == "skipped" for k in after)
    asset = session.get(Asset, case.asset_id)
    assert asset.expiry_update_due_at is None                       # no renewal expected
    assert asset.status != "in_renewal"
    close = session.query(AuditLog).filter_by(action="case.close").one()
    assert close.after["outcome"] == "transfer"


def test_a_finished_branching_step_without_an_outcome_waits_and_alerts_once(
        session: Session, case: Case) -> None:
    finish(session, case, "clearance", None)
    assert step(session, case) == engine.Next("wait")
    assert step(session, case) == engine.Next("wait")
    assert task_keys(case) == ["clearance"]
    alerts = session.query(Alert).filter_by(asset_id=case.asset_id, level="critical").all()
    assert len(alerts) == 1 and "دون نتيجة صالحة" in alerts[0].message


def test_a_linear_case_never_branches(session: Session, branch, grant) -> None:  # noqa: ANN001
    grant(MANAGER, "licensing_manager")
    _asset(session, branch.id, "balady", 30, number="LIC-2")
    _asset(session, branch.id, "civil_defense", 400, number="CD-2")
    [c] = open_due_cases(session, today=TODAY)
    engine.step_case(session, T, c.id, NOW)
    assert task_keys(c) == ["submit_renewal"] and c.outcome is None


# --- "تم" with an outcome (POST /tasks/{id}/complete) ------------------------------------


def _complete(client: TestClient, task_id: int, **body: object) -> object:
    return client.post(f"/tasks/{task_id}/complete", headers=auth(MANAGER), json=body)


def _mine(session: Session, case: Case) -> int:
    task = task_at(case, "clearance")
    # A case opens with its first task pending (case_opening); v4's first step is a robot.
    task.state = "assigned"
    task.assignee_id = session.query(User).filter_by(email=MANAGER).one().id
    session.commit()
    return task.id


def test_the_outcome_is_required_with_a_note_and_stored(api_client: TestClient,
                                                        session: Session, case: Case) -> None:
    task_id = _mine(session, case)
    r = _complete(api_client, task_id, note="لا إغلاق")
    assert r.status_code == 422 and r.json()["detail"] == "اختر نتيجة هذه الخطوة"
    r = _complete(api_client, task_id, outcome="maybe", note="؟")
    assert r.status_code == 422 and r.json()["detail"] == "هذه النتيجة غير متاحة لهذه الخطوة"
    r = _complete(api_client, task_id, outcome="closure")
    assert r.status_code == 422 and r.json()["detail"] == "اكتب السبب أو ملاحظة"
    r = _complete(api_client, task_id, outcome="closure", note="أفاد موظف الإخلاءات بالإغلاق")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["state"], body["outcome"]) == ("done", "closure")
    assert body["outcomes"] == ["no_closure", "closure"]
    audit = session.query(AuditLog).filter_by(action="task.complete").one()
    assert audit.after["outcome"] == "closure"


def test_a_step_without_outcomes_refuses_one(api_client: TestClient, session: Session,
                                             case: Case) -> None:
    finish(session, case, "clearance", "no_closure")
    step(session, case)
    task = task_at(case, "submit_renewal")
    task.state, task.check_result = "done", {"ok": True}
    session.commit()
    step(session, case)
    nafath = task_at(case, "nafath_approval")
    nafath.assignee_id = session.query(User).filter_by(email=MANAGER).one().id
    session.commit()
    r = _complete(api_client, nafath.id, outcome="closure", note="x")
    assert r.status_code == 422 and r.json()["detail"] == "هذه الخطوة لا تقبل نتيجة"


@pytest.mark.parametrize("outcome", ["CLOSURE", "a" * 33, "no closure"])
def test_the_outcome_field_is_validated_by_shape(api_client: TestClient, session: Session,
                                                 case: Case, outcome: str) -> None:
    r = _complete(api_client, _mine(session, case), outcome=outcome, note="x")
    assert r.status_code == 422


def test_an_unrelated_user_cannot_finish_the_step(api_client: TestClient, session: Session,
                                                  case: Case) -> None:
    task_id = _mine(session, case)
    r = api_client.post(f"/tasks/{task_id}/complete", headers=auth(OFFICER),
                        json={"outcome": "closure", "note": "x"})
    assert r.status_code in (403, 404)
    session.expire_all()
    assert task_at(case, "clearance").outcome is None


def test_the_case_view_shows_the_outcome(api_client: TestClient, session: Session,
                                         case: Case) -> None:
    finish(session, case, "clearance", "closure")
    step(session, case)
    finish(session, case, "closure_decision", "cancel")
    step(session, case)
    body = api_client.get(f"/cases/{case.id}", headers=auth(MANAGER)).json()
    assert body["outcome"] == "cancel" and body["state"] == "closed"
    timeline = {t["step_id"]: t for t in body["timeline"]}
    decision = timeline[task_at(case, "closure_decision").step_id]
    assert decision["outcome"] == "cancel"
    assert timeline[task_at(case, "submit_renewal").step_id]["state"] == "skipped"


def test_a_handed_off_branching_step_is_closed_with_an_outcome(api_client: TestClient,
                                                               session: Session,
                                                               case: Case) -> None:
    from app.services.handoff import hand_to_human
    task = task_at(case, "clearance")
    hand_to_human(session, task, "لم يصل الرد", 1.0, NOW)
    session.commit()
    r = _complete(api_client, task.id, note="أكّدتُ الرد من مسار")
    assert r.status_code == 422 and r.json()["detail"] == "اختر نتيجة هذه الخطوة"
    r = _complete(api_client, task.id, note="أكّدتُ الرد من مسار", outcome="no_closure")
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "no_closure"
    audit = session.query(AuditLog).filter_by(action="task.human_decision").one()
    assert audit.after["outcome"] == "no_closure"


def test_the_migration_downgrade_refuses_while_an_outcome_is_stored(tmp_path) -> None:  # noqa: ANN001
    from alembic import command
    from sqlalchemy import create_engine, text

    from app.migrations import alembic_config, upgrade_to_head
    eng = create_engine(f"sqlite:///{tmp_path / 'outcomes.db'}")
    upgrade_to_head(eng)
    with eng.begin() as c:     # later revisions first: SQLite does not roll back their DDL
        command.downgrade(alembic_config(c), "0023_step_outcomes")
    with eng.begin() as c:
        c.execute(text("INSERT INTO workflow_templates (tenant_id, kind, asset_kind, name, "
                       "version, is_active, created_at) VALUES ('deraah', 'k', 'balady', "
                       "'n', 1, 1, '2026-01-01')"))
        c.execute(text("INSERT INTO template_steps (tenant_id, template_id, seq, key, name, "
                       "type, requires_evidence, outcomes) VALUES ('deraah', 1, 1, 's', 'n', "
                       "'human', 0, '[\"a\"]')"))
    with pytest.raises(RuntimeError, match="template_steps.outcomes"), eng.begin() as c:
        command.downgrade(alembic_config(c), "0022_in_renewal")
    with eng.begin() as c:
        c.execute(text("UPDATE template_steps SET outcomes = NULL"))
    with eng.begin() as c:
        command.downgrade(alembic_config(c), "0022_in_renewal")
    with eng.begin() as c:
        columns = {row[1] for row in c.execute(text("PRAGMA table_info(tasks)"))}
    assert "outcome" not in columns
    eng.dispose()
