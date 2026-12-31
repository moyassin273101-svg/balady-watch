"""demo-seed links the Balady situations (docs/DEMO_SCRIPT.md "تغيير وضع الرخصة"):
suspended and cancelled open their cases with a mock robot; Civil Defense stays alert-only."""
from collections.abc import Iterator
from datetime import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Asset, AuditLog, Branch, CaseTrigger, RobotDefinition, User
from app.services import asset_status, engine, robots, status_plan
from app.services.access import Principal, load_principal
from app.services.demo import SITUATION_LINKS, demo_seed
from app.services.storage import MemoryStorage, set_storage

SCENE = "KHB-003"               # the docs' branch: a Balady license far from its renewal
T0 = datetime(2026, 12, 20, 9, 0)


@pytest.fixture(autouse=True)
def storage() -> Iterator[MemoryStorage]:
    store = MemoryStorage()
    set_storage(store)
    yield store
    set_storage(None)


def _who(session: Session, email: str) -> Principal:
    return load_principal(session, session.scalars(select(User).where(
        User.email == email)).one())


def _license(session: Session, kind: str) -> Asset:
    return session.scalars(select(Asset).join(Branch, Asset.branch_id == Branch.id).where(
        Branch.code == SCENE, Asset.kind == kind)).one()


def _links(session: Session) -> dict[str, tuple]:
    return {r.trigger: (r.template_key, r.enabled, r.robot_definition_id)
            for r in session.scalars(select(CaseTrigger).where(
                CaseTrigger.asset_kind == "balady"))}


def test_a_suspended_balady_license_opens_the_lift_case_with_its_robot(
        session: Session) -> None:
    demo_seed(session)
    manager = _who(session, "licensing.manager@deraah.test")
    balady = _license(session, "balady")
    for status, (_, template, _, robot_name, _) in zip(
            ("suspended", "cancelled"), SITUATION_LINKS, strict=True):
        plan = asset_status.preview_status(session, manager, balady.id, status)
        assert (plan.opens_case, plan.template_key) == (True, template)
        robot_step, person_step = plan.steps
        assert (robot_step.type, robot_step.robot_name, robot_step.human_fallback) == (
            "robot", robot_name, False)
        assert (person_step.type, person_step.human_fallback) == ("human", False)
        assert plan.running_case is None                  # no renewal runs on this license


def test_civil_defense_has_no_link_and_is_the_alert_only(session: Session) -> None:
    demo_seed(session)
    manager = _who(session, "licensing.manager@deraah.test")
    plan = asset_status.preview_status(session, manager,
                                       _license(session, "civil_defense").id, "suspended")
    assert (plan.opens_case, plan.note) == (False, status_plan.ALERT_ONLY_AR)


def test_the_operator_runs_the_lift_robot_of_the_opened_case(session: Session) -> None:
    demo_seed(session)
    balady = _license(session, "balady")
    _, case = asset_status.set_status(session, _who(session, "licensing.manager@deraah.test"),
                                      balady.id, "suspended", "مخالفة اشتراطات", now=T0)
    engine.step_case(session, case.tenant_id, case.id, T0)
    session.expire_all()
    [task] = case.tasks
    run, _ = robots.request_run(session, _who(session, "robot.operator@deraah.test"),
                                task.id, T0)
    robot = session.get(RobotDefinition, run.robot_definition_id)
    assert (run.action, robot.key) == ("lift_suspension", "balady_lift_suspension")


def test_the_links_are_audited_and_a_second_seed_repeats_nothing(session_factory) -> None:
    with session_factory() as s:
        demo_seed(s)
        first = _links(s)
    with session_factory() as s:
        demo_seed(s)
        assert _links(s) == first
        assert {t: v[:2] for t, v in first.items()} == {
            "expiring": ("balady_renewal", True), "suspended": ("balady_suspension_lift", True),
            "cancelled": ("balady_reissue", True),
        "unpaid_fine": ("balady_pay_fine", True), "objection": ("balady_file_objection", True)}
        keys = [link[2] for link in SITUATION_LINKS]
        made = s.scalars(select(RobotDefinition).where(RobotDefinition.key.in_(keys))).all()
        assert len(made) == 2 and all(r.is_active and r.provider == "mock" for r in made)
        assert s.scalar(select(func.count()).select_from(CaseTrigger).where(
            CaseTrigger.asset_kind != "balady")) == 0         # civil defense: no situation row
        audits = s.scalars(select(AuditLog).where(AuditLog.action.in_(
            ("case_trigger.update", "robot_definition.create")))).all()
        updates = [a for a in audits if a.action == "case_trigger.update"]
        assert len(updates) == 2 and len(audits) == 4          # once, not once per seed
        assert {a.after["trigger"]: (a.after["enabled"], a.after["robot_definition_id"])
                for a in updates} == {t: (True, first[t][2]) for t in ("suspended",
                                                                       "cancelled")}
        assert all(a.actor == "cli" for a in audits)
