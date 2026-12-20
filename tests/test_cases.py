"""P2.1: templates from code, opening renewal cases, and the case/asset/dashboard reads."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.authz import ROLES, role_allows
from app.models import (
    Alert,
    Asset,
    Branch,
    Case,
    Company,
    Region,
    Task,
    TemplateStep,
    WorkflowTemplate,
)
from app.portals.adapters.balady import BALADY_RENEWAL
from app.services.assets import AssetFilters, list_assets, summary
from app.services.cases import CaseFilters, get_case, list_cases, open_case, open_due_cases
from app.services.templates import TemplateMismatchError, ensure_template, ensure_templates
from app.templates import RENEWAL_WINDOW_DAYS
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import riyadh_today

from .conftest import TODAY, auth

NOW = datetime(2026, 1, 1, 12, 0)
ADMIN = "admin@deraah.test"
OFFICER = "officer@deraah.test"
VIEWER = "viewer@deraah.test"


@pytest.fixture
def org(session: Session) -> dict[str, int]:
    """Branches RYD-001 + RYD-002 (region central) and JED-014 (western)."""
    co = Company(tenant_id=T, name="Demo")
    central = Region(tenant_id=T, code="central", name="الوسطى")
    western = Region(tenant_id=T, code="western", name="الغربية")
    session.add_all([co, central, western])
    session.flush()
    ids = {}
    for code, name, region in (("RYD-001", "فرع العليا", central),
                               ("RYD-002", "فرع الملز", central),
                               ("JED-014", "فرع التحلية", western)):
        b = Branch(tenant_id=T, company_id=co.id, code=code, name=name, region_id=region.id)
        session.add(b)
        session.flush()
        ids[code] = b.id
    session.commit()
    return ids


def _asset(session: Session, branch_id: int, kind: str, days: int, today: date = TODAY,
           number: str | None = None) -> Asset:
    a = Asset(tenant_id=T, branch_id=branch_id, kind=kind, number=number or f"{kind}-{days}",
              expiry_date=today + timedelta(days=days), status="active")
    session.add(a)
    session.commit()
    return a


# --- Templates ------------------------------------------------------------------------


def test_templates_are_written_once_from_code(session: Session) -> None:
    first = ensure_templates(session)
    again = ensure_templates(session)
    assert [t.id for t in first] == [t.id for t in again]
    tpl = first[0]
    assert (tpl.kind, tpl.asset_kind, tpl.version, tpl.is_active) == ("balady_renewal",
                                                                       "balady", 3, True)
    steps = sorted(tpl.steps, key=lambda s: s.seq)
    assert [(s.seq, s.key, s.type) for s in steps] == [
        (s.seq, s.key, s.type) for s in BALADY_RENEWAL.steps]
    assert session.query(TemplateStep).filter_by(template_id=tpl.id).count() == len(
        BALADY_RENEWAL.steps)
    nafath = next(s for s in steps if s.key == "nafath_approval")
    assert nafath.sla_minutes == 5


def test_changed_steps_without_new_version_fail(session: Session) -> None:
    ensure_templates(session)
    changed = BALADY_RENEWAL.__class__(**{**BALADY_RENEWAL.__dict__,
                                          "steps": BALADY_RENEWAL.steps[:-1]})
    with pytest.raises(TemplateMismatchError):
        ensure_template(session, changed)


def test_new_version_deactivates_the_old_one(session: Session) -> None:
    old = ensure_template(session, BALADY_RENEWAL)
    bumped = BALADY_RENEWAL.version + 1
    nxt = BALADY_RENEWAL.__class__(**{**BALADY_RENEWAL.__dict__, "version": bumped})
    new = ensure_template(session, nxt)
    session.refresh(old)
    assert (old.is_active, new.is_active, new.version) == (False, True, bumped)
    assert session.query(WorkflowTemplate).count() == 2


# --- Opening cases --------------------------------------------------------------------


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_cases_open_inside_the_window_only_for_kinds_with_a_template(
        session: Session, org: dict[str, int]) -> None:
    inside = _asset(session, org["RYD-001"], "balady", RENEWAL_WINDOW_DAYS)
    expired = _asset(session, org["RYD-002"], "balady", -3)
    _asset(session, org["JED-014"], "balady", RENEWAL_WINDOW_DAYS + 1)      # too early
    _asset(session, org["RYD-001"], "civil_defense", 10)                    # no template

    opened = open_due_cases(session, today=TODAY)

    assert sorted(c.asset_id for c in opened) == sorted([inside.id, expired.id])
    for c in opened:
        assert c.state == "open"
        [task] = c.tasks
        assert (task.state, task.step.seq, task.step.key) == ("pending", 1,
                                                              "check_requirements")


def test_opening_is_idempotent_and_reopens_after_close(session: Session,
                                                       org: dict[str, int]) -> None:
    a = _asset(session, org["RYD-001"], "balady", 30)
    [first] = open_due_cases(session, today=TODAY)
    assert open_due_cases(session, today=TODAY) == []
    first.state, first.closed_at = "closed", NOW
    session.commit()
    [second] = open_due_cases(session, today=TODAY)
    assert second.id != first.id and second.asset_id == a.id
    assert session.query(Case).count() == 2


def test_open_case_loses_quietly_to_a_parallel_winner(session: Session,
                                                       org: dict[str, int]) -> None:
    """Another check opened the case between our query and our insert: the unique index
    rejects ours, and open_case reports None instead of failing the whole run."""
    a = _asset(session, org["RYD-001"], "balady", 30)
    [winner] = open_due_cases(session, today=TODAY)
    assert open_case(session, T, winner.template, a) is None
    session.commit()
    assert session.query(Case).filter_by(asset_id=a.id).count() == 1


def test_run_daily_saves_alerts_and_cases_together(session: Session, org: dict[str, int],
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.checks as checks
    _asset(session, org["RYD-001"], "balady", 30)

    def boom(*_args: object, **_kw: object) -> list[Case]:
        raise RuntimeError("cases failed")

    monkeypatch.setattr(checks, "open_due_cases", boom)
    with pytest.raises(RuntimeError):
        checks.run_daily(session, today=TODAY)
    assert session.query(Alert).count() == 0          # rolled back with the cases
    monkeypatch.undo()
    alerts, opened = checks.run_daily(session, today=TODAY)
    assert len(alerts) == 1 and len(opened) == 1


@pytest.mark.parametrize("role", list(ROLES))
def test_every_role_may_read_cases(role: str) -> None:
    assert role_allows(role, "cases", "read")
    assert not role_allows(role, "cases", "delete") or role == "admin"


def test_database_refuses_two_running_cases_per_asset(session: Session,
                                                      org: dict[str, int]) -> None:
    from sqlalchemy.exc import IntegrityError
    a = _asset(session, org["RYD-001"], "balady", 30)
    [c] = open_due_cases(session, today=TODAY)
    session.add(Case(tenant_id=T, asset_id=a.id, template_id=c.template_id, state="escalated"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


# --- Case reads -----------------------------------------------------------------------


def _advance(session: Session, case: Case, step_key: str, state: str, *,
             assignee_id: int | None = None, assigned_hours_ago: float = 2,
             due_in_hours: float = 2, check_result: dict | None = None) -> Task:
    """Finish the case's open tasks and put a task on `step_key` (test helper)."""
    for t in case.tasks:
        if t.state not in ("done", "skipped", "cancelled"):
            t.state = "done"
            t.completed_at = NOW
    step = next(s for s in case.template.steps if s.key == step_key)
    task = Task(tenant_id=T, case_id=case.id, step_id=step.id, state=state,
                assignee_id=assignee_id,
                assigned_at=NOW - timedelta(hours=assigned_hours_ago),
                due_at=NOW + timedelta(hours=due_in_hours), check_result=check_result,
                attempts=1 if check_result else 0)
    session.add(task)
    case.state = "waiting_human"
    session.commit()
    session.refresh(case)
    return task


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_list_cases_orders_overdue_first_then_days_left(session: Session,
                                                        org: dict[str, int]) -> None:
    _asset(session, org["RYD-001"], "balady", 10)
    _asset(session, org["RYD-002"], "balady", 60)
    _asset(session, org["JED-014"], "balady", 40)
    cases = {c.asset.branch.code: c for c in open_due_cases(session, today=TODAY)}
    _advance(session, cases["RYD-002"], "complete_documents", "assigned", due_in_hours=-1)

    items, total = list_cases(session, None, today=TODAY, now=NOW)

    assert total == 3
    assert [i["branch_code"] for i in items] == ["RYD-002", "RYD-001", "JED-014"]
    top = items[0]
    assert top["current_step"]["overdue"] is True
    assert top["current_step"]["name"] == "استكمال المستندات الناقصة"
    assert top["ref"] == f"BW-CASE-{top['id']:06d}"
    assert top["region_code"] == "central" and top["template_kind"] == "balady_renewal"
    assert items[1]["current_step"] == {"name": "فحص المتطلبات (إيجار، دفاع مدني، سجل)",
                                        "type": "agent_check", "assignee": None,
                                        "due_at": None, "overdue": False}


def test_overdue_and_assignee_filters_ignore_other_tenants_tasks(
        session: Session, org: dict[str, int], grant) -> None:
    """A task row of another tenant that points at our case never counts (P2.1 round 3)."""
    from app.models import Tenant
    officer = grant(OFFICER, "branch_officer", "branch", "RYD-001").user_id
    _asset(session, org["RYD-001"], "balady", 10)
    [our] = open_due_cases(session, today=TODAY)
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    step = our.template.steps[1]               # steps[0] has our open task (uq_tasks_open_step)
    session.add(Task(tenant_id="other", case_id=our.id, step_id=step.id, state="assigned",
                     assignee_id=officer, assigned_at=NOW - timedelta(hours=5),
                     due_at=NOW - timedelta(hours=1)))
    session.commit()

    def total(**kw) -> int:
        return list_cases(session, None, CaseFilters(**kw), today=TODAY, now=NOW)[1]

    assert total(overdue=True) == 0 and total(overdue=False) == 1
    assert total(assignee_id=officer) == 0


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_list_cases_filters_and_pages(session: Session, org: dict[str, int], grant) -> None:
    officer = grant(OFFICER, "branch_officer", "branch", "RYD-001").user_id
    for code, days in (("RYD-001", 10), ("RYD-002", 20), ("JED-014", 30)):
        _asset(session, org[code], "balady", days)
    cases = {c.asset.branch.code: c for c in open_due_cases(session, today=TODAY)}
    _advance(session, cases["RYD-001"], "complete_documents", "assigned", assignee_id=officer)
    cases["JED-014"].state = "escalated"
    session.commit()

    def codes(**kw) -> list[str]:
        items, _ = list_cases(session, None, CaseFilters(**kw), today=TODAY, now=NOW)
        return [i["branch_code"] for i in items]

    assert codes(region="central") == ["RYD-001", "RYD-002"]
    assert codes(branch_code="JED-014") == ["JED-014"]
    assert codes(states=("escalated", "waiting_human")) == ["RYD-001", "JED-014"]
    assert codes(assignee_id=officer) == ["RYD-001"]
    assert codes(asset_kind="civil_defense") == []
    assert codes(overdue=False) == ["RYD-001", "RYD-002", "JED-014"]
    page, total = list_cases(session, None, limit=1, offset=1, today=TODAY, now=NOW)
    assert total == 3 and [i["branch_code"] for i in page] == ["RYD-002"]
    scoped, total = list_cases(session, {org["JED-014"]}, today=TODAY, now=NOW)
    assert total == 1 and scoped[0]["branch_code"] == "JED-014"


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_case_detail_timeline_has_every_step(session: Session, org: dict[str, int],
                                             grant) -> None:
    officer = grant(OFFICER, "branch_officer", "branch", "RYD-001").user_id
    _asset(session, org["RYD-001"], "balady", 10)
    [c] = open_due_cases(session, today=TODAY)
    # Step 2 (documents) was not needed (the engine writes a `skipped` row); the robot
    # step was rejected once by the agent.
    docs = next(s for s in c.template.steps if s.key == "complete_documents")
    session.add(Task(tenant_id=T, case_id=c.id, step_id=docs.id, state="skipped"))
    _advance(session, c, "submit_renewal", "rejected", assignee_id=officer,
             check_result={"ok": False, "reason": "صورة الإيصال غير واضحة"})

    detail = get_case(session, c.id, None, today=TODAY, now=NOW)

    timeline = detail["timeline"]
    assert [s["seq"] for s in timeline] == list(range(1, 11))
    assert [s["state"] for s in timeline[:4]] == ["done", "skipped", "rejected", "upcoming"]
    assert timeline[1]["id"] is not None and timeline[3]["id"] is None
    robot = timeline[2]
    assert robot["return_reason"] == "صورة الإيصال غير واضحة" and robot["attempts"] == 1
    assert robot["assignee"]["email"] == OFFICER
    assert (robot["robot"], robot["can_run_robot"]) == (None, False)
    assert detail["documents"] == []
    assert detail["current_step"]["name"] == "الدخول وتقديم طلب التجديد"
    assert get_case(session, c.id, {org["JED-014"]}, today=TODAY, now=NOW) is None
    assert get_case(session, 999, None, today=TODAY, now=NOW) is None


def test_closed_case_has_no_current_step(session: Session, org: dict[str, int]) -> None:
    _asset(session, org["RYD-001"], "balady", 10)
    [c] = open_due_cases(session, today=TODAY)
    c.state = "closed"
    session.commit()
    assert get_case(session, c.id, None, today=TODAY, now=NOW)["current_step"] is None


# --- Assets and dashboard ----------------------------------------------------------------


def test_list_assets_filters_and_open_case(session: Session, org: dict[str, int]) -> None:
    a1 = _asset(session, org["RYD-001"], "balady", 10, number="BAL-100")
    _asset(session, org["RYD-002"], "civil_defense", -5)
    _asset(session, org["JED-014"], "balady", 200)
    open_due_cases(session, today=TODAY)

    items, total = list_assets(session, None, today=TODAY)
    assert total == 3
    assert [i["days_left"] for i in items] == [-5, 10, 200]
    assert items[1]["open_case_id"] is not None and items[0]["open_case_id"] is None
    assert items[1]["branch_name"] == "فرع العليا" and items[1]["region_code"] == "central"

    def ids(**kw) -> list[int]:
        return [i["id"] for i in list_assets(session, None, AssetFilters(**kw),
                                             today=TODAY)[0]]

    assert ids(q="bal-1") == [a1.id]
    assert ids(q="العليا") == [a1.id]
    assert len(ids(q="%")) == 0                      # LIKE wildcards are literal
    assert len(ids(expires_within=90)) == 2         # expired included
    assert len(ids(expired=True)) == 1
    assert len(ids(kind="balady", region="central")) == 1
    assert len(list_assets(session, {org["JED-014"]}, today=TODAY)[0]) == 1


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_summary_counts_per_scope(session: Session, org: dict[str, int]) -> None:
    _asset(session, org["RYD-001"], "balady", 10)
    _asset(session, org["RYD-002"], "balady", -1)
    _asset(session, org["JED-014"], "civil_defense", 300)
    cases = {c.asset.branch.code: c for c in open_due_cases(session, today=TODAY)}
    _advance(session, cases["RYD-001"], "complete_documents", "assigned", due_in_hours=-1)

    s = summary(session, None, None, today=TODAY, now=NOW)
    assert (s["assets_total"], s["in_renewal_window"], s["expired"]) == (3, 1, 1)
    assert s["cases_active"] == 2
    assert s["cases_by_state"] == {"open": 1, "waiting_human": 1}
    assert (s["tasks_waiting_human"], s["tasks_overdue"]) == (1, 1)

    only_jed = summary(session, {org["JED-014"]}, frozenset(), today=TODAY, now=NOW)
    assert (only_jed["assets_total"], only_jed["cases_active"]) == (1, 0)


# --- API ------------------------------------------------------------------------------


@pytest.fixture
def api_world(session: Session, org: dict[str, int], grant) -> dict[str, int]:
    """Real today (the API uses riyadh_today()); a balady case per branch."""
    today = riyadh_today()
    for code, days in (("RYD-001", 10), ("RYD-002", 20), ("JED-014", 30)):
        _asset(session, org[code], "balady", days, today=today)
    open_due_cases(session, today=today)
    grant(ADMIN, "admin")
    grant(OFFICER, "branch_officer", "branch", "RYD-001")
    grant(VIEWER, "viewer")
    return org


@pytest.mark.parametrize("path", ["/assets", "/cases", "/cases/1", "/dashboard/summary"])
def test_new_endpoints_need_a_token(api_client: TestClient, api_world: dict[str, int],
                                    path: str) -> None:
    assert api_client.get(path).status_code == 401


def test_cases_api_pages_and_counts(api_client: TestClient, api_world: dict[str, int]) -> None:
    r = api_client.get("/cases", params={"limit": 2}, headers=auth(VIEWER))
    assert r.status_code == 200
    assert r.headers["X-Total-Count"] == "3"
    assert [c["branch_code"] for c in r.json()] == ["RYD-001", "RYD-002"]
    r = api_client.get("/cases", params=[("state", "open"), ("state", "closed")],
                       headers=auth(VIEWER))
    assert r.headers["X-Total-Count"] == "3"
    assert api_client.get("/cases", params={"state": "bogus"},
                          headers=auth(VIEWER)).status_code == 422
    assert api_client.get("/cases", params={"limit": 201},
                          headers=auth(VIEWER)).status_code == 422


def test_branch_officer_sees_only_their_branch(api_client: TestClient,
                                               api_world: dict[str, int]) -> None:
    r = api_client.get("/cases", headers=auth(OFFICER))
    assert [c["branch_code"] for c in r.json()] == ["RYD-001"]
    others = api_client.get("/cases", headers=auth(ADMIN)).json()
    jed = next(c["id"] for c in others if c["branch_code"] == "JED-014")
    mine = r.json()[0]["id"]
    assert api_client.get(f"/cases/{mine}", headers=auth(OFFICER)).status_code == 200
    hidden = api_client.get(f"/cases/{jed}", headers=auth(OFFICER))
    assert hidden.status_code == 404 and hidden.json()["detail"] == "هذه الحالة غير موجودة"
    assets = api_client.get("/assets", headers=auth(OFFICER))
    assert assets.headers["X-Total-Count"] == "1"
    summary_ = api_client.get("/dashboard/summary", headers=auth(OFFICER)).json()
    assert (summary_["assets_total"], summary_["cases_active"]) == (1, 1)


@pytest.mark.usefixtures("renewal_v2")      # a case opened on v2
def test_case_detail_api_shape(api_client: TestClient, api_world: dict[str, int]) -> None:
    cid = api_client.get("/cases", headers=auth(ADMIN)).json()[0]["id"]
    body = api_client.get(f"/cases/{cid}", headers=auth(ADMIN)).json()
    assert len(body["timeline"]) == 10
    assert body["timeline"][0]["state"] == "pending"
    assert body["timeline"][1]["state"] == "upcoming"


def test_check_opens_cases(api_client: TestClient, session: Session,
                           org: dict[str, int], grant) -> None:
    grant(ADMIN, "admin")
    _asset(session, org["RYD-001"], "balady", 45, today=riyadh_today())
    r = api_client.post("/check", headers=auth(ADMIN))
    assert r.status_code == 200 and r.json()["cases_opened"] == 1
    assert api_client.post("/check", headers=auth(ADMIN)).json()["cases_opened"] == 0


def test_cors_exposes_the_total_header(api_client: TestClient,
                                       api_world: dict[str, int]) -> None:
    r = api_client.get("/assets", headers={**auth(VIEWER), "Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "X-Total-Count" in r.headers["access-control-expose-headers"]


def test_check_reports_a_template_mismatch_in_arabic(api_client: TestClient,
                                                      monkeypatch: pytest.MonkeyPatch,
                                                      grant) -> None:
    import api.routes_core as routes_core
    from app.services.templates import TemplateMismatchError
    grant(ADMIN, "admin")

    def mismatch(*_args: object, **_kw: object) -> None:
        raise TemplateMismatchError("balady_renewal v1 differs")

    monkeypatch.setattr(routes_core, "run_daily", mismatch)
    r = api_client.post("/check", headers=auth(ADMIN))
    assert r.status_code == 500 and "قالب التجديد" in r.json()["detail"]


def test_region_filter_ignores_other_tenants_regions(session: Session,
                                                     org: dict[str, int]) -> None:
    from app.models import Tenant
    session.add(Tenant(id="other", name="Other"))
    session.flush()
    session.add(Region(tenant_id="other", code="central", name="x"))
    session.commit()
    _asset(session, org["JED-014"], "balady", 10)
    assert list_assets(session, None, AssetFilters(region="central"), today=TODAY)[1] == 0
