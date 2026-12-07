"""P2.3 read API for the web: agent steps, my tasks, and the case event stream (SSE)."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AgentStep, Case, CaseEvent
from app.services.agent_steps import list_agent_steps, record_agent_step
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import auth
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
    [step] = decide(session, case, task_id=case.tasks[0].id, input_json={"asset_id": 1},
                    trace_id="trace-1")
    assert (step.tenant_id, step.case_id, step.task_id) == (T, case.id, case.tasks[0].id)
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
    assert first == {"id": last.id, "at": "2026-01-01T12:00:00", "task_id": None,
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
    assert hidden.status_code == 404 and hidden.json()["detail"] == "الحالة دي مش موجودة"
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
