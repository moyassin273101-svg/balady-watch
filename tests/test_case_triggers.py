"""Case triggers (docs/features/case-triggers.md): the admin links each license situation of
a kind (expiring, suspended, cancelled) to a case template and a robot. The defaults keep
today's renewal; a link change reaches new cases only."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.models import (
    AgentStep,
    Alert,
    Asset,
    AuditLog,
    Case,
    CaseTrigger,
    RobotDefinition,
    Tenant,
)
from app.portals.adapters.balady import ADAPTER, BALADY_SUSPENSION_LIFT
from app.services import case_triggers, engine, robots, supersede
from app.services.cases import open_due_cases
from app.services.robot_definitions import case_definitions
from app.services.robot_registry import ensure_robot_setup
from app.templates import StepDef
from app.tenancy import DEFAULT_TENANT_ID as T

from . import test_robots as base
from .conftest import TODAY, auth
from .test_robots import ADMIN, MANAGER, OPERATOR, T0, principal

storage = base.storage
world = base.world

URL = "/admin/case-triggers"
LIFT = {"key": "balady_lift", "display_name_ar": "روبوت رفع الإيقاف",
        "process_name": "Balady_Lift", "step_key": "lift_suspension",
        "account_key": "balady_main"}
REASON = "مخالفة اشتراطات"


@pytest.fixture
def admin(session: Session, grant, world: dict) -> str:
    grant(ADMIN, "admin")
    ensure_robot_setup(session, T)
    session.commit()
    return ADMIN


def rows(client: TestClient, who: str = ADMIN) -> dict[str, dict]:
    r = client.get(URL, headers=auth(who))
    assert r.status_code == 200, r.text
    return {row["trigger"]: row for row in r.json() if row["asset_kind"] == "balady"}


def patch(client: TestClient, row_id: int, who: str = ADMIN, **body: object) -> Response:
    return client.patch(f"{URL}/{row_id}", json=body, headers=auth(who))


def lift_robot(client: TestClient, session: Session, **extra: object) -> RobotDefinition:
    r = client.post("/admin/robot-definitions", json={**LIFT, **extra}, headers=auth(ADMIN))
    assert r.status_code == 201, r.text
    return session.query(RobotDefinition).filter_by(tenant_id=T, key=r.json()["key"]).one()


def suspend(client: TestClient, asset_id: int, status: str = "suspended") -> None:
    r = client.post(f"/api/v1/assets/{asset_id}/status",
                    json={"status": status, "reason": REASON}, headers=auth(ADMIN))
    assert r.status_code == 200, r.text


def cases_of(session: Session, asset_id: int) -> dict[str, Case]:
    session.expire_all()
    return {c.trigger: c for c in session.query(Case).filter_by(tenant_id=T, asset_id=asset_id)}


def asset_of(world: dict, code: str = "RYD-001") -> int:
    return world["cases"][code].asset_id


# --- Defaults: nothing changes on deploy -------------------------------------------------


def test_the_default_rows_keep_todays_renewal(api_client: TestClient, session: Session,
                                              world: dict, admin: str) -> None:
    found = rows(api_client)
    assert {t: (r["template_key"], r["enabled"], r["robot_definition_id"])
            for t, r in found.items()} == {
        "expiring": ("balady_renewal", True, None),
        "suspended": ("balady_suspension_lift", False, None),
        "cancelled": ("balady_reissue", False, None),
        "unpaid_fine": ("balady_pay_fine", True, None),       # opened by a button only
        "objection": ("balady_file_objection", True, None)}
    assert found["suspended"]["trigger_ar"] == "رخصة موقوفة"
    assert found["suspended"]["templates"] == [{
        "key": "balady_suspension_lift", "name_ar": "رفع إيقاف رخصة بلدي",
        "robot_step_key": "lift_suspension"}]
    assert found["expiring"]["templates"][0]["robot_step_key"] is None
    assert found["expiring"]["updated_by"] is None
    # the renewal cases of the fixture: opened from the default link, robots from the registry
    for case in world["cases"].values():
        assert (case.trigger, case.template.kind, case.robot_definition_id) == (
            "expiring", "balady_renewal", None)
        assert "submit_renewal" in case_definitions(session, case)
    assert open_due_cases(session, today=TODAY) == []          # and nothing new on a re-run
    assert rows(api_client) == found                           # the list creates rows once


def test_a_disabled_renewal_link_opens_no_case(api_client: TestClient, session: Session,
                                               world: dict, admin: str) -> None:
    assert patch(api_client, rows(api_client)["expiring"]["id"], enabled=False).json()[
        "enabled"] is False
    session.add(Asset(tenant_id=T, branch_id=world["branches"]["RYD-002"], kind="balady",
                      number="LIC-NEW", expiry_date=TODAY + timedelta(days=5),
                      status="active", superseded_at=None))
    session.query(Case).filter_by(tenant_id=T).update({"state": "closed"})
    session.commit()
    assert open_due_cases(session, today=TODAY) == []


# --- Suspended and cancelled --------------------------------------------------------------


def test_a_disabled_link_means_the_alert_only(api_client: TestClient, session: Session,
                                              world: dict, admin: str) -> None:
    asset_id = asset_of(world)
    suspend(api_client, asset_id)
    assert list(cases_of(session, asset_id)) == ["expiring"]
    alerts = session.query(Alert).filter_by(tenant_id=T, asset_id=asset_id, level="critical")
    assert alerts.count() == 1


def test_no_robot_linked_makes_the_robot_step_a_persons_work(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:
    assert patch(api_client, rows(api_client)["suspended"]["id"], enabled=True
                 ).status_code == 200
    asset_id = asset_of(world)
    suspend(api_client, asset_id)
    found = cases_of(session, asset_id)
    assert set(found) == {"expiring", "suspended"}             # the renewal keeps running
    listed = api_client.get("/assets", headers=auth(ADMIN)).json()
    mine = [a for a in listed if a["id"] == asset_id]
    assert len(mine) == 1 and mine[0]["open_case_id"] == found["expiring"].id
    assert len([a for a in listed if a["kind"] == "balady"]) == 3
    case = found["suspended"]
    assert (case.template.kind, case.robot_definition_id) == ("balady_suspension_lift", None)
    assert session.query(Alert).filter_by(tenant_id=T, asset_id=asset_id,
                                          level="critical").count() == 1
    opened = session.query(AuditLog).filter_by(action="case.open", entity_id=str(case.id)).one()
    assert (opened.actor, opened.after["trigger"]) == (ADMIN, "suspended")

    nxt = engine.step_case(session, T, case.id, T0)
    session.expire_all()
    states = {t.step.key: t.state for t in case.tasks}
    assert states == {"lift_suspension": "skipped", "confirm_lift": "assigned"}
    person = next(t for t in case.tasks if t.step.key == "confirm_lift")
    assert nxt == engine.Next("wait", person.id, nxt.wait_seconds)
    assert person.assignee_id == world["manager"] and case.state == "waiting_human"
    note = session.query(AgentStep).filter_by(tenant_id=T, case_id=case.id).one()
    assert "لا يوجد روبوت مفعَّل" in note.summary_ar and "متابعة رفع الإيقاف" in note.summary_ar
    skip = session.query(AuditLog).filter_by(tenant_id=T, action="task.skip").one()
    assert skip.after["reason"] == "no_robot_linked"
    r = api_client.get(f"/cases/{case.id}", headers=auth(ADMIN)).json()
    assert r["trigger"] == "suspended"
    assert [t.get("robot") for t in r["timeline"]] == [None, None]


def test_the_linked_robot_serves_the_robot_step(api_client: TestClient, session: Session,
                                                world: dict, admin: str) -> None:
    robot = lift_robot(api_client, session, provider="mock")
    row = rows(api_client)["suspended"]
    assert row["robots"] == [{"id": robot.id, "key": "balady_lift",
                              "display_name_ar": LIFT["display_name_ar"],
                              "template_key": "balady_suspension_lift"}]
    r = patch(api_client, row["id"], enabled=True, robot_definition_id=robot.id)
    assert r.status_code == 200 and r.json()["robot_usable"] is True
    asset_id = asset_of(world)
    suspend(api_client, asset_id)
    case = cases_of(session, asset_id)["suspended"]
    assert case.robot_definition_id == robot.id
    nxt = engine.step_case(session, T, case.id, T0)
    session.expire_all()
    [task] = case.tasks
    assert (task.step.key, task.state, nxt.action) == ("lift_suspension", "pending", "wait")
    run, _ = robots.request_run(session, principal(session, OPERATOR), task.id, T0)
    assert (run.robot_definition_id, run.action) == (robot.id, "lift_suspension")
    detail = api_client.get(f"/cases/{case.id}", headers=auth(ADMIN)).json()
    assert detail["timeline"][0]["robot"]["key"] == "balady_lift"


def test_a_robot_disabled_after_the_case_opened_does_not_stall_it(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:
    robot = lift_robot(api_client, session)
    patch(api_client, rows(api_client)["suspended"]["id"], enabled=True,
          robot_definition_id=robot.id)
    suspend(api_client, asset_of(world))
    case = cases_of(session, asset_of(world))["suspended"]
    engine.step_case(session, T, case.id, T0)
    assert api_client.patch("/admin/robot-definitions/balady_lift", json={"is_active": False},
                            headers=auth(ADMIN)).status_code == 200
    assert rows(api_client)["suspended"]["robot_usable"] is False
    engine.step_case(session, T, case.id, T0)
    session.expire_all()
    assert {t.step.key: t.state for t in case.tasks} == {
        "lift_suspension": "skipped", "confirm_lift": "assigned"}


def test_changing_a_link_does_not_reach_a_running_case(api_client: TestClient,
                                                       session: Session, world: dict,
                                                       admin: str) -> None:
    robot = lift_robot(api_client, session)
    row_id = rows(api_client)["suspended"]["id"]
    patch(api_client, row_id, enabled=True, robot_definition_id=robot.id)
    first, second = asset_of(world, "RYD-001"), asset_of(world, "RYD-002")
    suspend(api_client, first)
    assert patch(api_client, row_id, robot_definition_id=None).status_code == 200
    suspend(api_client, second)
    old, new = cases_of(session, first)["suspended"], cases_of(session, second)["suspended"]
    assert (old.robot_definition_id, new.robot_definition_id) == (robot.id, None)
    assert list(case_definitions(session, old)) == ["lift_suspension"]
    assert case_definitions(session, new) == {}
    patch(api_client, row_id, enabled=False)
    suspend(api_client, asset_of(world, "JED-014"))
    assert "suspended" not in cases_of(session, asset_of(world, "JED-014"))
    assert cases_of(session, first)["suspended"].state == "open"       # untouched


def test_the_daily_check_opens_the_case_of_a_license_already_cancelled(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:
    asset_id = asset_of(world)
    suspend(api_client, asset_id, "cancelled")                 # link disabled: alert only
    assert "cancelled" not in cases_of(session, asset_id)
    patch(api_client, rows(api_client)["cancelled"]["id"], enabled=True)
    [case] = open_due_cases(session, today=TODAY)
    assert (case.asset_id, case.trigger, case.template.kind) == (
        asset_id, "cancelled", "balady_reissue")
    assert open_due_cases(session, today=TODAY) == []          # one per asset and situation
    case.state = "closed"                # the case ended, the license is still cancelled:
    session.commit()                     # the daily check does not open it again
    assert open_due_cases(session, today=TODAY) == []
    suspend(api_client, asset_id, "cancelled")                 # same status again: no-op
    assert session.query(Case).filter_by(asset_id=asset_id, trigger="cancelled").count() == 1


def test_a_new_license_is_refused_while_a_suspension_case_runs(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:
    patch(api_client, rows(api_client)["suspended"]["id"], enabled=True)
    asset_id = asset_of(world)
    suspend(api_client, asset_id)
    old = session.get(Asset, asset_id)
    new = Asset(tenant_id=T, branch_id=old.branch_id, kind="balady", number="LIC-NEXT",
                expiry_date=old.expiry_date + timedelta(days=365), status="active")
    session.add(new)
    session.flush()
    with pytest.raises(supersede.SupersedeError) as refused:
        supersede.supersede(session, new, robots.audit.CLI, T0)
    assert refused.value.status == 409 and "رفع إيقاف" in refused.value.message
    assert refused.value.code == "other_case_running"
    session.rollback()
    assert cases_of(session, asset_id)["expiring"].state == "open"


# --- The admin API refuses what it must ----------------------------------------------------


def test_only_tenant_wide_admins_manage_the_links(api_client: TestClient, admin: str,
                                                  grant) -> None:
    region_admin = "region.admin@deraah.test"
    grant(region_admin, "admin", "region", "central")
    row_id = rows(api_client)["suspended"]["id"]
    for email in (MANAGER, OPERATOR, region_admin):
        assert api_client.get(URL, headers=auth(email)).status_code == 403
        assert patch(api_client, row_id, email, enabled=True).status_code == 403
    assert api_client.get(URL).status_code == 401
    assert rows(api_client)["suspended"]["enabled"] is False


def test_every_reference_is_checked_on_the_server(api_client: TestClient, session: Session,
                                                  admin: str) -> None:
    found = rows(api_client)
    row_id = found["suspended"]["id"]
    submit = session.query(RobotDefinition).filter_by(
        tenant_id=T, step_key="submit_renewal").one()
    lift = lift_robot(api_client, session, is_active=False)
    refused = [
        (patch(api_client, row_id, template_key="balady_reissue"), 422),   # another situation
        (patch(api_client, row_id, template_key="no_such_template"), 422),
        (patch(api_client, row_id, robot_definition_id=submit.id), 422),   # another step
        (patch(api_client, row_id, robot_definition_id=lift.id), 422),     # disabled
        (patch(api_client, row_id, robot_definition_id=999_999), 404),
        (patch(api_client, found["expiring"]["id"], robot_definition_id=submit.id), 422),
        (patch(api_client, row_id, enabled=None), 422),
        (patch(api_client, row_id, template_key=None), 422),
        (patch(api_client, row_id, tenant_id="other", enabled=True), 422),  # no mass assignment
        (patch(api_client, row_id, asset_kind="other"), 422),
        (patch(api_client, 999_999, enabled=True), 404),
        (api_client.delete(f"{URL}/{row_id}", headers=auth(ADMIN)), 405),
    ]
    assert [r.status_code for r, _ in refused] == [status for _, status in refused]
    assert all("detail" in r.json() for r, _ in refused)
    assert rows(api_client)["suspended"] == found["suspended"]
    assert session.query(AuditLog).filter_by(action="case_trigger.update").count() == 0


def test_another_tenants_rows_and_robots_are_not_found(api_client: TestClient,
                                                       session: Session, admin: str) -> None:
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    theirs = CaseTrigger(tenant_id="other", asset_kind="balady", trigger="suspended",
                         template_key="balady_suspension_lift", enabled=False)
    robot = RobotDefinition(tenant_id="other", key="their_lift", display_name_ar="روبوت",
                            uipath_process_name="Their_Lift", action="lift_suspension",
                            step_key="lift_suspension", account_key="balady_main",
                            provider="mock", is_active=True)
    session.add_all([theirs, robot])
    session.commit()
    mine = rows(api_client)["suspended"]["id"]
    assert patch(api_client, theirs.id, enabled=True).status_code == 404
    assert patch(api_client, mine, robot_definition_id=robot.id).status_code == 404
    session.expire_all()
    assert theirs.enabled is False and theirs.updated_by is None
    assert all(r["id"] != theirs.id for r in api_client.get(URL, headers=auth(ADMIN)).json())
    assert case_triggers.active_link(session, "other", "balady", "suspended") is None


def test_a_change_is_audited_with_before_and_after(api_client: TestClient, session: Session,
                                                   admin: str) -> None:
    robot = lift_robot(api_client, session)
    row_id = rows(api_client)["suspended"]["id"]
    r = patch(api_client, row_id, enabled=True, robot_definition_id=robot.id)
    assert r.json()["updated_by"] is not None
    [log] = session.query(AuditLog).filter_by(tenant_id=T, action="case_trigger.update").all()
    assert (log.actor, log.entity, log.entity_id) == (ADMIN, "case_trigger", str(row_id))
    assert (log.before["enabled"], log.before["robot_definition_id"]) == (False, None)
    assert (log.after["enabled"], log.after["robot_definition_id"]) == (True, robot.id)
    assert patch(api_client, row_id, enabled=True).status_code == 200      # no change
    assert session.query(AuditLog).filter_by(action="case_trigger.update").count() == 1


# --- The templates stay code ---------------------------------------------------------------


def test_a_situation_template_needs_one_robot_step_and_a_persons_step() -> None:
    from dataclasses import replace
    assert ADAPTER.problems() == []
    two_robots = replace(BALADY_SUSPENSION_LIFT, steps=(
        *BALADY_SUSPENSION_LIFT.steps, StepDef(3, "reissue_license", "خطوة", "robot")))
    no_person = replace(BALADY_SUSPENSION_LIFT, steps=BALADY_SUSPENSION_LIFT.steps[:1])
    renewal_again = replace(BALADY_SUSPENSION_LIFT, trigger="expiring")
    for bad in (two_robots, no_person, renewal_again):
        assert replace(ADAPTER, situation_templates=(bad,)).problems(), bad
