"""The status preview (docs/features/license-intake.md "Status preview"): what changing a
license's status will do, from the same plan the change carries out
(app/services/status_plan.py)."""
import json
from datetime import timedelta

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    Asset,
    AuditLog,
    Branch,
    Case,
    CaseTrigger,
    Company,
    Tenant,
    WorkflowTemplate,
)
from app.services import case_opening, engine, status_plan
from app.services.robot_definitions import case_definitions
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY, auth
from .test_case_triggers import (
    LIFT,
    REASON,
    admin,  # noqa: F401 (fixture)
    asset_of,
    cases_of,
    lift_robot,
    patch,
    rows,
    storage,  # noqa: F401 (fixture)
    world,  # noqa: F401 (fixture)
)
from .test_robots import ADMIN, OPERATOR, T0

FAR = "far.manager@deraah.test"


def preview(client: TestClient, asset_id: int, status: str = "suspended",
            who: str = ADMIN) -> Response:
    return client.get(f"/api/v1/assets/{asset_id}/status-preview",
                      params={"status": status}, headers=auth(who))


def change(client: TestClient, asset_id: int, status: str = "suspended",
           who: str = ADMIN) -> Response:
    return client.post(f"/api/v1/assets/{asset_id}/status",
                       json={"status": status, "reason": REASON}, headers=auth(who))


def plan_of(client: TestClient, asset_id: int, status: str = "suspended") -> dict:
    r = preview(client, asset_id, status)
    assert r.status_code == 200, r.text
    return r.json()


def link(client: TestClient, session: Session, robot: bool) -> int | None:
    """Enable the suspension link, with the lift robot or without one."""
    robot_id = lift_robot(client, session).id if robot else None
    r = patch(client, rows(client)["suspended"]["id"], enabled=True,
              robot_definition_id=robot_id)
    assert r.status_code == 200, r.text
    return robot_id


def opened_steps(case: Case) -> list[tuple[int, str, str]]:
    return [(s.seq, s.type, s.name) for s in sorted(case.template.steps, key=lambda s: s.seq)]


def test_a_linked_active_robot_serves_the_robot_step(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    robot_id = link(api_client, session, robot=True)
    asset_id = asset_of(world)
    renewal = cases_of(session, asset_id)["expiring"]
    plan = plan_of(api_client, asset_id)
    assert plan["opens_case"] is True
    assert (plan["template_key"], plan["template_label"]) == (
        "balady_suspension_lift", "رفع إيقاف رخصة بلدي")
    robot_step, person_step = plan["steps"]
    assert (robot_step["type"], robot_step["robot_name"], robot_step["human_fallback"]) == (
        "robot", LIFT["display_name_ar"], False)
    assert (person_step["type"], person_step["robot_name"], person_step["human_fallback"]) == (
        "human", None, False)
    assert plan["note"] == status_plan.OPENS_AR.format(label="رفع إيقاف رخصة بلدي")
    # a renewal runs: it keeps running and the suspension case opens beside it
    assert plan["running_case"] == {
        "id": renewal.id, "template_label": renewal.template.name,
        "what_happens": status_plan.BESIDE_AR.format(label="رفع إيقاف رخصة بلدي")}
    # only what the screen needs: no robot ids, account keys or workflow ids
    assert set(plan) == {"opens_case", "template_key", "template_label", "steps",
                         "running_case", "note"}
    assert set(robot_step) == {"seq", "type", "label", "robot_name", "human_fallback"}
    assert "balady_main" not in json.dumps(plan) and robot_id not in robot_step.values()

    r = change(api_client, asset_id)
    found = cases_of(session, asset_id)
    assert r.json()["opened_case_id"] == found["suspended"].id
    assert found["expiring"].state == renewal.state == "open"          # as the plan said


def test_the_preview_is_the_case_that_opens(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    for code, robot in (("RYD-001", True), ("RYD-002", False)):
        if robot:
            link(api_client, session, robot=True)
        else:
            patch(api_client, rows(api_client)["suspended"]["id"], robot_definition_id=None)
        asset_id = asset_of(world, code)
        plan = plan_of(api_client, asset_id)
        r = change(api_client, asset_id)
        case = session.get(Case, r.json()["opened_case_id"])
        assert case.template.kind == plan["template_key"]
        assert opened_steps(case) == [(s["seq"], s["type"], s["label"])
                                      for s in plan["steps"]]
        served = case_definitions(session, case)
        assert {s["label"] for s in plan["steps"] if s["robot_name"]} == {
            st.name for st in case.template.steps if st.key in served}


def test_no_robot_means_a_person_does_the_robot_step(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    link(api_client, session, robot=False)
    asset_id = asset_of(world)
    robot_step, person_step = plan_of(api_client, asset_id)["steps"]
    assert (robot_step["robot_name"], robot_step["human_fallback"]) == (None, True)
    assert person_step["human_fallback"] is False
    case = session.get(Case, change(api_client, asset_id).json()["opened_case_id"])
    engine.step_case(session, T, case.id, T0)                # the engine does what it said
    session.expire_all()
    assert {t.step.type: t.state for t in case.tasks} == {"robot": "skipped",
                                                          "human": "assigned"}


def test_a_disabled_link_is_the_alert_only(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    asset_id = asset_of(world)
    plan = plan_of(api_client, asset_id, "cancelled")
    assert (plan["opens_case"], plan["template_key"], plan["steps"]) == (False, None, [])
    assert plan["note"] == status_plan.ALERT_ONLY_AR
    assert plan["running_case"]["what_happens"] == status_plan.KEEPS_AR
    assert change(api_client, asset_id, "cancelled").json()["opened_case_id"] is None
    assert list(cases_of(session, asset_id)) == ["expiring"]


def test_a_running_case_of_the_same_situation_stays_and_none_opens(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    link(api_client, session, robot=False)
    asset_id = asset_of(world)
    first = change(api_client, asset_id).json()["opened_case_id"]
    back = plan_of(api_client, asset_id, "active")
    assert (back["opens_case"], back["note"]) == (False, status_plan.ACTIVE_AR)
    assert back["running_case"]["id"] == first                       # the active status
    assert back["running_case"]["what_happens"] == status_plan.KEEPS_AR   # does not end it
    assert change(api_client, asset_id, "active").json()["opened_case_id"] is None
    plan = plan_of(api_client, asset_id)
    assert plan["opens_case"] is False
    assert plan["running_case"] == {"id": first, "template_label": "رفع إيقاف رخصة بلدي",
                                    "what_happens": status_plan.STAYS_AR}
    assert plan["note"] == status_plan.SAME_RUNNING_AR.format(label="رفع إيقاف رخصة بلدي")
    assert change(api_client, asset_id).json()["opened_case_id"] is None
    assert session.query(Case).filter_by(asset_id=asset_id, trigger="suspended").count() == 1
    same = plan_of(api_client, asset_id)                         # already suspended: a no-op
    assert (same["opens_case"], same["note"]) == (False, status_plan.UNCHANGED_AR)


def test_the_preview_refuses_as_the_change_does(
        api_client: TestClient, session: Session, world: dict, admin: str, grant) -> None:  # noqa: ANN001, F811
    asset_id = asset_of(world)
    grant(FAR, "licensing_manager", "branch", "JED-014")
    for who, code in ((OPERATOR, 403), (FAR, 404)):      # no assets:update; another branch
        assert preview(api_client, asset_id, who=who).status_code == code
        assert change(api_client, asset_id, who=who).status_code == code
    assert preview(api_client, asset_id, "renewing").status_code == 422
    old = session.get(Asset, asset_id)
    old.superseded_at = T0
    session.commit()
    r = preview(api_client, asset_id)
    assert (r.status_code, r.json()["code"]) == (409, "asset_archived")
    assert change(api_client, asset_id).status_code == 409


def test_another_tenants_license_is_not_found(
        api_client: TestClient, session: Session, admin: str) -> None:  # noqa: F811
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    co = Company(tenant_id="other", name="Other Co")
    session.add(co)
    session.flush()
    branch = Branch(tenant_id="other", company_id=co.id, code="OTH-1", name="OTH-1")
    session.add(branch)
    session.flush()
    theirs = Asset(tenant_id="other", branch_id=branch.id, kind="balady", number="LIC-OTH",
                   expiry_date=TODAY + timedelta(days=30), status="active")
    session.add(theirs)
    session.commit()
    r = preview(api_client, theirs.id)
    assert r.status_code == 404 and r.json() == preview(api_client, 2147483647).json()


def test_the_preview_writes_nothing(
        api_client: TestClient, session: Session, world: dict, admin: str) -> None:  # noqa: F811
    link(api_client, session, robot=True)
    tables = (Case, Alert, AuditLog, CaseTrigger, WorkflowTemplate)

    def counts() -> list[int]:
        session.expire_all()
        return [session.query(t).count() for t in tables]

    before = counts()
    for code in ("RYD-001", "JED-014"):
        for status in ("suspended", "cancelled", "active"):
            assert preview(api_client, asset_of(world, code), status).status_code == 200
    assert counts() == before
    assert session.get(Asset, asset_of(world)).status == "active"


def test_with_no_link_rows_yet_the_plan_reads_the_defaults_and_writes_nothing(
        session: Session, world: dict) -> None:  # noqa: F811
    """A tenant whose case-trigger rows were never created: suspended and cancelled read as
    disabled (alert only), in the service itself, not only behind the route's rollback."""
    session.query(CaseTrigger).delete()
    session.commit()
    asset = session.get(Asset, asset_of(world))
    for status in ("suspended", "cancelled"):
        plan = status_plan.plan_for_status(session, asset, status)
        assert (plan.opens_case, plan.note) == (False, status_plan.ALERT_ONLY_AR)
        assert not session.new and not session.dirty and not session.deleted
    asset.status = "suspended"
    assert case_opening.open_for_status(session, asset, T0) is None
    session.flush()
    assert session.query(CaseTrigger).count() == 0
    assert session.query(Case).filter_by(asset_id=asset.id, trigger="suspended").count() == 0
