"""P2.3 read API for the web: agent steps, my tasks, and the case event stream (SSE)."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.authz import ROLES, TASK_ROLES, role_allows
from app.models import AgentStep, Case, CaseEvent, Task, User
from app.services.access import Principal, load_principal
from app.services.agent_steps import list_agent_steps, record_agent_step
from app.services.sla import sla_ratio, sla_stage
from app.services.tasks import my_tasks
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY, auth
from .steps import open_task, task_at
from .test_cases import ADMIN, OFFICER, VIEWER, api_world, org  # noqa: F401 - fixtures

T0 = datetime(2026, 1, 1, 12, 0)


def case_of(session: Session, branch_code: str) -> Case:
    return next(c for c in session.query(Case) if c.asset.branch.code == branch_code)


def decide(session: Session, case: Case, n: int = 1, **kw: object) -> list[AgentStep]:
    fields = {"tool": "check_dependencies", "summary_ar": "شهادة الدفاع المدني سارية",
              "decision": "approved", "confidence": 0.93, **kw}
    return [record_agent_step(session, T, case.id, at=T0, **fields) for _ in range(n)]


# --- Agent steps ----------------------------------------------------------------------


def test_recording_a_step_queues_it_for_the_live_stream(session: Session,
                                                        api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    [step] = decide(session, case, task_id=open_task(case).id, input_json={"asset_id": 1},
                    trace_id="trace-1")
    assert (step.tenant_id, step.case_id, step.task_id) == (T, case.id, open_task(case).id)
    event = session.query(CaseEvent).filter_by(case_id=case.id, type="agent_step").one()
    assert (event.tenant_id, event.payload_json) == (T, {"agent_step_id": step.id})


@pytest.mark.parametrize("bad", [{"decision": "pay"}, {"confidence": 1.2},
                                 {"confidence": -0.1}, {"summary_ar": "  "}])
def test_a_step_needs_a_known_decision_a_confidence_and_a_summary(
        session: Session, api_world: dict, bad: dict) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        decide(session, case_of(session, "RYD-001"), **bad)
    assert session.query(AgentStep).count() == 0


def test_the_database_refuses_an_unknown_decision(session: Session,
                                                  api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    session.add(AgentStep(tenant_id=T, case_id=case.id, tool="x", summary_ar="x",
                          decision="pay", confidence=0.5))
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_agent_steps_api_newest_first_with_the_contract_shape(
        api_client: TestClient, session: Session, api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    decide(session, case, 2)
    [last] = decide(session, case, tool="my_new_tool", decision="handoff_human",
                    confidence=0.4, summary_ar="الثقة قليلة: محتاج مراجعة بشرية",
                    input_json={"secret": "not served"}, output_json={"x": 1})
    decide(session, case_of(session, "RYD-002"))            # another case: not listed

    r = api_client.get(f"/cases/{case.id}/agent-steps", params={"limit": 2},
                       headers=auth(VIEWER))

    assert r.status_code == 200 and r.headers["X-Total-Count"] == "3"
    first, second = r.json()
    assert first == {"id": last.id, "at": "2026-01-01T12:00:00Z", "task_id": None,
                     "tool": "my_new_tool", "summary": "الثقة قليلة: محتاج مراجعة بشرية",
                     "decision": "handoff_human", "confidence": 0.4}
    assert second["tool"] == "فحص الاعتماديات" and second["id"] < first["id"]
    page2 = api_client.get(f"/cases/{case.id}/agent-steps", params={"limit": 2, "offset": 2},
                           headers=auth(VIEWER)).json()
    assert len(page2) == 1


def test_agent_steps_of_a_case_outside_the_scope_are_a_404(
        api_client: TestClient, session: Session, api_world: dict) -> None:  # noqa: F811
    mine, other = case_of(session, "RYD-001"), case_of(session, "JED-014")
    decide(session, mine)
    decide(session, other)
    assert len(api_client.get(f"/cases/{mine.id}/agent-steps",
                              headers=auth(OFFICER)).json()) == 1
    hidden = api_client.get(f"/cases/{other.id}/agent-steps", headers=auth(OFFICER))
    assert hidden.status_code == 404 and hidden.json()["detail"] == "هذه الحالة غير موجودة"
    assert api_client.get("/cases/999999/agent-steps", headers=auth(ADMIN)).status_code == 404
    assert api_client.get(f"/cases/{mine.id}/agent-steps").status_code == 401
    assert api_client.get(f"/cases/{mine.id}/agent-steps",
                          headers=auth("stranger@deraah.test")).status_code == 403


def test_agent_steps_stay_inside_the_tenant(session: Session, api_world: dict) -> None:  # noqa: F811
    case = case_of(session, "RYD-001")
    decide(session, case)
    assert list_agent_steps(session, case.id, None, tenant_id=T)[1] == 1
    from app.models import Tenant
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    assert list_agent_steps(session, case.id, None, tenant_id="other") is None


# --- My tasks -------------------------------------------------------------------------

ACCOUNTANT = "accountant@deraah.test"


def uid(session: Session, email: str) -> int:
    return session.query(User).filter_by(tenant_id=T, email=email).one().id


def give(session: Session, case: Case, step_key: str, user_id: int | None, state: str = "assigned",
         due_in_hours: float | None = 2, **kw: object) -> Task:
    """A task on `step_key` assigned 2 hours before T0."""
    step = next(s for s in case.template.steps if s.key == step_key)
    task = Task(tenant_id=T, case_id=case.id, step_id=step.id, state=state, assignee_id=user_id,
                assigned_at=T0 - timedelta(hours=2),
                due_at=None if due_in_hours is None else T0 + timedelta(hours=due_in_hours),
                **kw)
    session.add(task)
    session.commit()
    return task


def test_tasks_read_is_for_the_roles_that_get_tasks() -> None:
    allowed = {r for r in ROLES if role_allows(r, "tasks", "read")}
    assert allowed == {"admin", *TASK_ROLES}
    assert not role_allows("viewer", "tasks", "read")
    assert not role_allows("robot_operator", "tasks", "read")


def test_sla_ratio() -> None:
    task = Task(assigned_at=T0 - timedelta(hours=2), due_at=T0 + timedelta(hours=2))
    assert sla_ratio(task, T0) == 0.5
    assert sla_ratio(task, T0 + timedelta(hours=4)) == 1.5
    assert sla_ratio(Task(assigned_at=T0, due_at=None), T0) is None
    assert sla_ratio(Task(assigned_at=T0, due_at=T0), T0) is None


def test_sla_stage_comes_from_the_sla_limits() -> None:
    assert [sla_stage(r) for r in (None, 0.0, 0.49, 0.5, 0.99, 1.0, 1.49, 1.5, 9)] == [
        None, 0, 0, 1, 1, 2, 2, 3, 3]


@pytest.mark.usefixtures("renewal_v2")      # tasks of a case opened on v2
def test_my_tasks_are_mine_open_and_overdue_first(session: Session, api_world: dict,  # noqa: F811
                                                  grant) -> None:
    me = grant(ACCOUNTANT, "accountant").user_id
    other = uid(session, OFFICER)
    ryd, ryd2, jed = (case_of(session, c) for c in ("RYD-001", "RYD-002", "JED-014"))
    later = give(session, ryd, "pay_sadad", me, due_in_hours=48)
    overdue = give(session, ryd2, "pay_sadad", me, due_in_hours=-1)
    no_due = give(session, jed, "pay_sadad", me, due_in_hours=None)
    waiting = give(session, jed, "complete_documents", me, state="submitted", due_in_hours=-5)
    rejected = give(session, ryd, "complete_documents", me, state="rejected", due_in_hours=24,
                    check_result={"ok": False, "reason": "الإيصال غير واضح"}, attempts=1)
    give(session, ryd, "nafath_approval", me, state="done")           # finished
    give(session, ryd, "approve_fees", other)                         # someone else's
    give(session, ryd, "nafath_approval", None)                       # nobody's

    items, total = my_tasks(session, me, None, today=TODAY, now=T0)

    assert total == 5
    # `submitted` is past its due date but waits for the agent, not for me: not overdue.
    assert [t["id"] for t in items] == [overdue.id, waiting.id, rejected.id, later.id,
                                        no_due.id]
    first = items[0]
    assert (first["overdue"], first["sla_ratio"], first["state"]) == (True, 2.0, "assigned")
    assert first["sla_stage"] == 3
    assert (first["case_id"], first["case_ref"]) == (ryd2.id, f"BW-CASE-{ryd2.id:06d}")
    assert (first["branch_code"], first["branch_name"], first["asset_kind"]) == (
        "RYD-002", "فرع الملز", "balady")
    assert (first["step_name"], first["step_type"], first["requires_evidence"]) == (
        "السداد عبر سداد", "human", True)
    assert first["days_left"] == (ryd2.asset.expiry_date - TODAY).days
    assert (items[1]["overdue"], items[1]["state"]) == (False, "submitted")
    assert items[2]["return_reason"] == "الإيصال غير واضح"
    assert (items[4]["sla_ratio"], items[4]["due_at"], items[4]["sla_stage"]) == (
        None, None, None)
    page, total = my_tasks(session, me, None, limit=2, offset=4, today=TODAY, now=T0)
    assert ([t["id"] for t in page], total) == ([no_due.id], 5)


@pytest.mark.usefixtures("renewal_v2")      # tasks of a case opened on v2
def test_my_tasks_follow_the_branch_scope(session: Session, api_world: dict) -> None:  # noqa: F811
    """A task on a branch the user's grant no longer covers is not listed."""
    officer = uid(session, OFFICER)                       # branch_officer on RYD-001 only
    mine = give(session, case_of(session, "RYD-001"), "complete_documents", officer)
    give(session, case_of(session, "JED-014"), "complete_documents", officer)
    scope = {case_of(session, "RYD-001").asset.branch_id}
    items, total = my_tasks(session, officer, scope, today=TODAY, now=T0)
    assert ([t["id"] for t in items], total) == ([mine.id], 1)
    assert my_tasks(session, officer, frozenset(), today=TODAY, now=T0) == ([], 0)


@pytest.mark.usefixtures("renewal_v2")      # tasks of a case opened on v2
def test_my_tasks_api(api_client: TestClient, session: Session, api_world: dict) -> None:  # noqa: F811
    officer = uid(session, OFFICER)
    mine = give(session, case_of(session, "RYD-001"), "complete_documents", officer)
    give(session, case_of(session, "JED-014"), "complete_documents", officer)   # out of scope
    give(session, case_of(session, "RYD-002"), "pay_sadad", uid(session, ADMIN))

    r = api_client.get("/me/tasks", headers=auth(OFFICER))

    assert r.status_code == 200 and r.headers["X-Total-Count"] == "1"
    [task] = r.json()
    assert (task["id"], task["branch_code"], task["assignee"]["email"]) == (
        mine.id, "RYD-001", OFFICER)
    assert {"case_ref", "expiry_date", "days_left", "sla_ratio", "overdue", "robot",
            "can_run_robot", "return_reason", "evidence_file_id"} <= set(task)
    assert [t["branch_code"] for t in api_client.get("/me/tasks",
                                                     headers=auth(ADMIN)).json()] == ["RYD-002"]
    assert api_client.get("/me/tasks").status_code == 401
    assert api_client.get("/me/tasks", headers=auth(VIEWER)).status_code == 403
    assert api_client.get("/me/tasks", params={"limit": 0},
                          headers=auth(OFFICER)).status_code == 422


# --- Demo seed --------------------------------------------------------------------------


def test_the_demo_seed_gives_the_three_endpoints_something_to_show(
        api_client: TestClient, session: Session, grant) -> None:
    from app.services.seed import DEMO_PROGRESS, seed_demo
    from app.services.stream import read_events

    seed_demo(session, today=TODAY, now=T0)
    grant(ADMIN, "admin")
    cases = {c.asset.branch.code: c for c in session.query(Case) if c.asset.kind == "balady"}
    assert set(DEMO_PROGRESS) <= set(cases)

    ryd = cases["RYD-001"]
    steps = api_client.get(f"/cases/{ryd.id}/agent-steps", headers=auth(ADMIN)).json()
    assert [s["decision"] for s in reversed(steps)] == ["info", "approved", "approved", "info"]
    assert all(s["task_id"] == task_at(ryd, "submit_renewal").id and s["summary"] for s in steps)
    finance = "finance@deraah.test"                 # v3: the robot submitted, fees wait
    items, total = my_tasks(session, uid(session, finance), None, today=TODAY, now=T0)
    assert total == 1 and (items[0]["case_id"], items[0]["overdue"]) == (ryd.id, False)
    assert items[0]["step_name"] == "اعتماد الرسوم"
    [late] = my_tasks(session, uid(session, "licensing.manager@deraah.test"), None,
                      today=TODAY, now=T0)[0]
    assert (late["branch_code"], late["overdue"]) == ("JED-014", True)

    detail = api_client.get(f"/cases/{cases['BRD-006'].id}", headers=auth(ADMIN)).json()
    assert [t["state"] for t in detail["timeline"][:2]] == ["pending", "upcoming"]
    assert detail["current_step"]["type"] == "robot" and detail["timeline"][0]["robot"]
    assert detail["state"] == "in_progress"                   # under way at the robot
    assert api_client.get(f"/cases/{ryd.id}", headers=auth(ADMIN)).json()["state"] == (
        "waiting_human")

    admin = principal_of(session, ADMIN)
    kinds = [e.type for e in read_events(session, admin, ryd.id, now=T0).events]
    assert kinds == ["case", *["agent_step"] * 4, "task", "task", "case"]


def principal_of(session: Session, email: str) -> Principal:
    return load_principal(session, session.query(User).filter_by(email=email).one())
