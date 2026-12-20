"""Follow-ups to the Agent Core (docs/DECISIONS.md 2026-12-08): a person closing a hand-off,
no blind re-submission, escalation after failed robot runs, the LLM outage limit, one check
per task at a time, and the stream's events in openapi.json."""
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.renewal import run_check
from app.models import EVENT_TYPES, AuditLog, Branch, CaseEvent, Document, RobotRun, Task
from app.services import agent_checks as checks
from app.services import handoff, robot_guards, robots
from app.services.access import Principal, load_principal
from app.services.robot_registry import ensure_robot_setup
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY
from .steps import task_at
from .test_agent_core import MANAGER, NOW, OFFICER, check, scripted, steps, verdict

# Cases opened on the v2 template (tests/renewal_v2.py): the engine keeps running them.
pytestmark = pytest.mark.usefixtures("renewal_v2")

OPERATOR = "robot.operator@deraah.test"


@pytest.fixture
def case_task(session: Session, branch: Branch) -> Task:
    from app.services.cases import open_due_cases

    from .test_cases import _asset
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    _asset(session, branch.id, "civil_defense", 200)
    [case] = open_due_cases(session, today=TODAY)
    return task_at(case, "check_requirements")


@pytest.fixture
def step_task(session: Session, case_task: Task) -> Callable[..., Task]:
    def _make(key: str, state: str = "pending", **fields: Any) -> Task:
        step = next(s for s in case_task.case.template.steps if s.key == key)
        task = Task(tenant_id=T, case_id=case_task.case_id, step_id=step.id, state=state,
                    **fields)
        session.add(task)
        session.commit()
        return task
    return _make


@pytest.fixture
def who(session: Session, grant) -> Callable[..., Principal]:
    def _who(email: str, role: str, *scope: str) -> Principal:
        return load_principal(session, grant(email, role, *scope).user)
    return _who


def broken() -> FunctionModel:
    def fail(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(503, "test-model", "down")
    return FunctionModel(fail)


# --- 1. A person closes a handed-off task ----------------------------------------------


def test_person_closes_a_handoff_with_a_mandatory_note(
        session: Session, branch: Branch, case_task: Task, who) -> None:
    officer = who(OFFICER, "branch_officer", "branch", branch.code)
    check(session, case_task, verdict("approved", 0.4))
    assert case_task.assignee_id == officer.user_id and handoff.is_handoff(case_task)
    for empty in ("", "   "):
        with pytest.raises(handoff.HandoffError) as e:
            handoff.close_handoff(session, officer, case_task.id, empty, now=NOW)
        assert e.value.status == 422
    handoff.close_handoff(session, officer, case_task.id, "راجعت العقد والدفاع المدني يدويًا",
                          now=NOW)
    assert (case_task.state, case_task.completed_by) == ("done", officer.user_id)
    assert case_task.note == "راجعت العقد والدفاع المدني يدويًا"
    assert case_task.check_result["decided_by"] == "human"
    assert case_task.case.state == "in_progress"
    last = steps(session)[-1]
    assert (last.tool, last.decision, last.confidence) == ("human_decision", "approved", 1.0)
    assert "قرار بشري بدل الوكيل" in last.summary_ar
    assert OFFICER not in last.summary_ar and "@" not in last.summary_ar   # no email on the panel
    audit = session.scalars(select(AuditLog).where(
        AuditLog.action == "task.human_decision")).one()
    assert (audit.actor, audit.actor_user_id, audit.entity_id) == (
        OFFICER, officer.user_id, str(case_task.id))
    assert audit.after["instead_of"] == "agent" and audit.before["state"] == "assigned"
    event = session.scalars(select(CaseEvent).order_by(CaseEvent.id.desc())).first()
    assert event.payload_json == {"agent_step_id": last.id}
    with pytest.raises(handoff.HandoffError):                  # already closed
        handoff.close_handoff(session, officer, case_task.id, "تاني", now=NOW)


def test_only_the_assignee_or_a_manager_of_an_escalated_task_may_close(
        session: Session, branch: Branch, case_task: Task, who) -> None:
    who(OFFICER, "branch_officer", "branch", branch.code)
    other = who("other@deraah.test", "branch_officer", "branch", branch.code)
    manager = who(MANAGER, "licensing_manager")
    outsider = who("viewer@deraah.test", "viewer")
    check(session, case_task, verdict("approved", 0.4))
    assert not outsider.can("tasks", "complete") and manager.can("tasks", "complete_escalated")
    for person in (other, manager, outsider):        # assigned, not escalated: assignee only
        with pytest.raises(handoff.HandoffError) as e:
            handoff.close_handoff(session, person, case_task.id, "سبب", now=NOW)
        assert e.value.status == 403
    case_task.state = "escalated"
    session.commit()
    with pytest.raises(handoff.HandoffError):
        handoff.close_handoff(session, other, case_task.id, "سبب", now=NOW)
    assert handoff.close_handoff(session, manager, case_task.id, "سبب", now=NOW).state == "done"


def test_closing_needs_the_evidence_when_the_step_requires_it(
        session: Session, case_task: Task, step_task: Callable[..., Task], who) -> None:
    manager = who(MANAGER, "licensing_manager")
    task = step_task("complete_documents", "submitted")
    check(session, task, verdict("approved", 0.4))
    assert task.state == "escalated" and task.step.requires_evidence
    with pytest.raises(handoff.HandoffError) as e:
        handoff.close_handoff(session, manager, task.id, "المستند سليم", now=NOW)
    assert e.value.status == 422
    doc = Document(tenant_id=T, case_id=task.case_id, kind="license_pdf", s3_key="k",
                   filename="lease.pdf", content_type="application/pdf", size=10)
    session.add(doc)
    session.commit()
    with pytest.raises(handoff.HandoffError):                  # not a document of this case
        handoff.close_handoff(session, manager, task.id, "المستند سليم", doc.id + 99, now=NOW)
    handoff.close_handoff(session, manager, task.id, "المستند سليم", doc.id, now=NOW)
    assert (task.state, task.evidence_file_id) == ("done", doc.id)


def test_a_task_that_was_not_handed_off_cannot_be_closed_this_way(
        session: Session, case_task: Task, who) -> None:
    with pytest.raises(handoff.HandoffError) as e:
        handoff.close_handoff(session, who(MANAGER, "licensing_manager"), case_task.id, "سبب")
    assert e.value.status == 409


def test_handoff_without_anyone_to_assign_clears_the_old_assignee(
        session: Session, branch: Branch, step_task: Callable[..., Task], who) -> None:
    officer = who(OFFICER, "branch_officer", "branch", branch.code)
    task = step_task("complete_documents", "submitted", assignee_id=officer.user_id)
    check(session, task, verdict("approved", 0.3))               # no licensing manager exists
    assert (task.state, task.assignee_id) == ("escalated", None)


# --- 2. Robots: status check before a new submission, escalation after failures ---------


@pytest.fixture
def operator(session: Session, who) -> Principal:
    principal = who(OPERATOR, "robot_operator")
    [account] = ensure_robot_setup(session, T)
    account.robot_operator_user_id = principal.user_id
    session.commit()
    return principal


def _end(session: Session, run: RobotRun, status: str, code: str | None = None,
         result: dict | None = None) -> None:
    run.result_json = result
    robots.finish_run(session, run, status, code, None, NOW)
    session.commit()


def test_status_check_runs_before_a_new_submission_after_tab_closed(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("submit_renewal")
    run, body = robots.request_run(session, operator, task.id, NOW)
    assert run.action == "submit_renewal" and body is not None and run.launched_at
    _end(session, run, "failed", "TAB_CLOSED")
    assert robot_guards.needs_status_check(session, task)
    status, _ = robots.request_run(session, operator, task.id, NOW)
    assert status.action == "check_status" and status.task_id == task.id
    _end(session, status, "failed", "PORTAL_UNAVAILABLE")       # no answer yet
    status, _ = robots.request_run(session, operator, task.id, NOW)
    assert status.action == "check_status"
    _end(session, status, "failed", "REQUEST_NOT_FOUND")        # nothing was submitted
    assert task.state == "pending"
    again, _ = robots.request_run(session, operator, task.id, NOW)
    assert again.action == "submit_renewal"


def test_status_check_that_finds_the_request_never_resubmits(
        session: Session, step_task: Callable[..., Task], operator: Principal, who) -> None:
    manager = who(MANAGER, "licensing_manager")
    task = step_task("submit_renewal")
    run, _ = robots.request_run(session, operator, task.id, NOW)
    _end(session, run, "failed", "TAB_CLOSED")
    status, _ = robots.request_run(session, operator, task.id, NOW)
    _end(session, status, "done", result={"request_number": "REQ-1", "status": "submitted"})
    assert (task.state, task.assignee_id) == ("escalated", manager.user_id)
    assert "REQ-1" in task.check_result["reason"] and handoff.is_handoff(task)
    assert robot_guards.needs_status_check(session, task)      # still no submission allowed
    with pytest.raises(robots.RobotError):
        robots.request_run(session, operator, task.id, NOW)
    assert [r.action for r in session.scalars(select(RobotRun).order_by(RobotRun.id))] == [
        "submit_renewal", "check_status"]
    assert steps(session)[-1].tool == "robot_guard"


def test_agent_run_requests_pass_the_same_guards(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("verify_payment", "checking")
    checks.hand_to_human(session, task, "سبب", 1.0, NOW)
    session.commit()
    with pytest.raises(checks.CheckError):                      # handed off: no robot
        checks.request_agent_run(session, task, NOW)


def test_request_not_found_is_an_answer_and_an_unlaunched_run_needs_none(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("submit_renewal")
    run, _ = robots.request_run(session, operator, task.id, NOW)
    run.launched_at = None                                      # never reached the robot
    _end(session, run, "expired", "LOCK_TIMEOUT")
    run, _ = robots.request_run(session, operator, task.id, NOW)
    assert run.action == "submit_renewal"
    _end(session, run, "failed", "SYSTEM_ERROR")
    status, _ = robots.request_run(session, operator, task.id, NOW)
    assert status.action == "check_status"
    _end(session, status, "failed", "REQUEST_NOT_FOUND")
    assert not robot_guards.needs_status_check(session, task)


def test_done_submission_sends_the_task_to_the_agent_check(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("submit_renewal")
    run, _ = robots.request_run(session, operator, task.id, NOW)
    _end(session, run, "done", result={"request_number": "REQ-1"})
    assert task.state == "checking"
    out = check(session, task, verdict("approved", 0.95, "الطلب اتقدم برقم REQ-1"))
    assert out.decision == "approved" and task.state == "done"


def test_button_follows_the_guards(
        session: Session, step_task: Callable[..., Task], operator: Principal, who) -> None:
    from app.services.cases import get_case
    from app.services.robot_views import annotate_robot_tasks
    who(MANAGER, "licensing_manager")
    task = step_task("submit_renewal")

    def shown() -> tuple[str, bool]:
        detail = annotate_robot_tasks(session, operator, get_case(
            session, task.case_id, None, today=TODAY, now=NOW))
        row = next(t for t in detail["timeline"] if t["id"] == task.id)
        return row["robot"]["key"], row["can_run_robot"]
    assert shown() == ("balady_submit_renewal", True)
    run, _ = robots.request_run(session, operator, task.id, NOW)
    _end(session, run, "failed", "TAB_CLOSED")
    assert shown() == ("balady_check_status", True)            # the next run's own robot
    status, _ = robots.request_run(session, operator, task.id, NOW)
    _end(session, status, "done", result={"request_number": "REQ-1"})
    assert shown()[1] is False                                 # with a person: no button


def test_a_ready_run_that_never_started_needs_no_status_check(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    """launched_at is set when the launch block is issued. A queued run promoted to
    `ready` and expired before anyone launched it never reached the robot."""
    first, _ = robots.request_run(session, operator, step_task("download_license").id, NOW)
    task = step_task("submit_renewal")
    run, body = robots.request_run(session, operator, task.id, NOW)
    assert (run.status, body, run.launched_at) == ("queued", None, None)
    _end(session, first, "done", result={})                    # promotes the queued run
    assert (run.status, run.launched_at) == ("ready", None)
    robots.sweep(session, T, NOW + timedelta(hours=1))
    assert run.status == "expired" and not robot_guards.needs_status_check(session, task)
    again, _ = robots.request_run(session, operator, task.id, NOW + timedelta(hours=1))
    assert again.action == "submit_renewal"


def test_three_failed_runs_escalate_the_task_to_a_person(
        session: Session, step_task: Callable[..., Task], operator: Principal, who) -> None:
    manager = who(MANAGER, "licensing_manager")
    task = step_task("download_license")
    for n in range(robot_guards.MAX_FAILED_RUNS):
        assert task.state == "pending", n
        run, _ = robots.request_run(session, operator, task.id, NOW)
        _end(session, run, "failed", "PORTAL_CHANGED")
    assert (task.state, task.assignee_id) == ("escalated", manager.user_id)
    assert "فشل الروبوت 3 مرات" in task.check_result["reason"] and task.case.state == "waiting_human"
    [step] = steps(session)
    assert (step.tool, step.decision) == ("robot_guard", "handoff_human")
    with pytest.raises(robots.RobotError) as e:                 # no more runs until a person decides
        robots.request_run(session, operator, task.id, NOW)
    assert e.value.status == 409
    handoff.close_handoff(session, manager, task.id, "نزّلت الرخصة يدويًا", now=NOW)
    assert task.state == "done"


def test_agent_requested_runs_escalate_too(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("verify_payment", "checking")
    for _ in range(robot_guards.MAX_FAILED_RUNS):
        run = checks.request_agent_run(session, task, NOW)
        _end(session, run, "expired", "LOCK_TIMEOUT")
    assert handoff.is_handoff(task)
    with pytest.raises(checks.CheckError):
        checks.request_agent_run(session, task, NOW)


# --- 3. LLM outage ----------------------------------------------------------------------


def _fail_at(session: Session, task: Task, at: datetime) -> Any:
    return run_check(session, task.id, model=broken(), today=TODAY, now=at)


def test_every_model_failure_is_an_event_and_the_outage_limit_hands_off(
        session: Session, case_task: Task, who) -> None:
    who(OFFICER, "branch_officer")
    manager = who(MANAGER, "licensing_manager")
    assert _fail_at(session, case_task, NOW).decision == "retry"
    assert _fail_at(session, case_task, NOW + timedelta(hours=23)).decision == "retry"
    assert case_task.state == "checking" and case_task.assignee_id is None
    out = _fail_at(session, case_task, NOW + timedelta(hours=24))
    assert out.decision == "handoff_human" and "خدمة الـ LLM غير متاحة" in out.summary_ar
    assert case_task.assignee_id == manager.user_id          # not the branch officer
    assert case_task.check_result["reason"] == out.summary_ar
    rows = steps(session)
    assert [r.output_json["error"] for r in rows] == ["ModelHTTPError"] * 3
    events = session.scalars(select(CaseEvent).where(CaseEvent.type == "agent_step")).all()
    assert [e.payload_json["agent_step_id"] for e in events] == [r.id for r in rows]


def test_a_working_check_resets_the_outage_clock(
        session: Session, step_task: Callable[..., Task], operator: Principal,
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_LLM_OUTAGE_HOURS", "2")
    task = step_task("verify_payment")
    assert _fail_at(session, task, NOW).decision == "retry"
    out = run_check(session, task.id, today=TODAY, now=NOW + timedelta(hours=1),
                    model=scripted([("request_robot_run", {})], verdict("retry", 0.9)))
    assert out.decision == "retry"
    assert _fail_at(session, task, NOW + timedelta(hours=3)).decision == "retry"
    assert _fail_at(session, task, NOW + timedelta(hours=5)).decision == "handoff_human"


def test_a_new_outage_after_a_handoff_starts_its_own_clock(
        session: Session, case_task: Task, who, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_LLM_OUTAGE_HOURS", "2")
    who(MANAGER, "licensing_manager")
    _fail_at(session, case_task, NOW)
    assert _fail_at(session, case_task, NOW + timedelta(hours=2)).decision == "handoff_human"
    case_task.state = "pending"                    # returned to the agent later
    session.commit()
    later = NOW + timedelta(days=3)
    assert _fail_at(session, case_task, later).decision == "retry"
    assert _fail_at(session, case_task, later + timedelta(hours=2)).decision == "handoff_human"


def test_retry_while_the_robot_runs_ignores_the_confidence_threshold(
        session: Session, step_task: Callable[..., Task], operator: Principal) -> None:
    task = step_task("verify_payment")
    out = check(session, task, [("request_robot_run", {})], verdict("retry", 0.2, "مستني الروبوت"))
    assert out.decision == "retry" and task.state == "checking"
    assert not handoff.is_handoff(task)


def test_a_run_that_finishes_after_a_handoff_leaves_the_task_with_the_person(
        session: Session, step_task: Callable[..., Task], operator: Principal, who) -> None:
    manager = who(MANAGER, "licensing_manager")
    task = step_task("verify_payment")
    check(session, task, [("request_robot_run", {})], verdict("retry", 0.9))
    run = session.scalars(select(RobotRun)).one()
    checks.hand_to_human(session, task, "محتاجة مراجعة", 1.0, NOW)
    session.commit()
    _end(session, run, "done", result={"paid": "true"})
    assert (task.state, task.assignee_id) == ("assigned", manager.user_id)
    assert handoff.close_handoff(session, manager, task.id, "اتأكدت من السداد").state == "done"


# --- 4. One check per task at a time ----------------------------------------------------


def test_second_check_of_the_same_task_does_nothing(session: Session, case_task: Task) -> None:
    seen: list[Any] = []

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        # While the first check waits for the model, a second caller arrives.
        seen.append(run_check(session, case_task.id, model=scripted(), today=TODAY, now=NOW))
        seen.append(len(steps(session)))
        return scripted(verdict("approved")).function(messages, info)
    out = run_check(session, case_task.id, model=FunctionModel(answer), today=TODAY, now=NOW)
    assert seen == [None, 0]
    assert out.decision == "approved" and len(steps(session)) == 1
    assert case_task.check_claimed_at is None


def test_claim_is_atomic_and_expires_with_the_lease(session: Session, case_task: Task) -> None:
    lease = timedelta(minutes=15)
    assert checks.claim_check(session, case_task, NOW, lease) is True
    assert checks.claim_check(session, case_task, NOW + timedelta(minutes=14), lease) is False
    assert run_check(session, case_task.id, model=scripted(), today=TODAY,
                     now=NOW + timedelta(minutes=1)) is None
    assert steps(session) == []
    assert checks.claim_check(session, case_task, NOW + timedelta(minutes=15), lease) is True
    late = NOW + timedelta(minutes=15)
    checks.release_check(session, case_task, NOW)          # the dead check wakes up late:
    assert case_task.check_claimed_at == late              # it must not free the new claim
    checks.release_check(session, case_task, late)
    assert case_task.check_claimed_at is None
    assert checks.claim_check(session, case_task, NOW, lease) is True


def test_claim_is_released_after_a_failure_and_after_a_handoff(
        session: Session, case_task: Task) -> None:
    _fail_at(session, case_task, NOW)
    assert case_task.check_claimed_at is None
    check(session, case_task, verdict("approved", 0.1))
    assert case_task.check_claimed_at is None and handoff.is_handoff(case_task)
    with pytest.raises(checks.CheckError):                  # handed off: not checkable
        check(session, case_task, verdict("approved"))


def test_a_case_closed_meanwhile_is_not_claimed_or_reopened(
        session: Session, case_task: Task) -> None:
    task = checks.checkable_task(session, T, case_task.id)        # validated, then ...
    task.case.state = "cancelled"                                 # ... the case is cancelled
    session.commit()
    assert checks.claim_check(session, task, NOW, timedelta(minutes=15)) is False
    assert (task.case.state, task.state, task.check_claimed_at) == ("cancelled", "pending", None)


def test_an_agent_that_loops_is_handed_off_at_once_with_the_real_reason(
        session: Session, case_task: Task, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_MAX_REQUESTS", "2")
    out = check(session, case_task, [("read_asset", {})], [("read_asset", {})],
                [("read_asset", {})], verdict("approved"))
    assert out.decision == "handoff_human" and "خدمة الـ LLM" not in out.summary_ar
    assert steps(session)[-1].output_json == {"failure": "UsageLimitExceeded"}
    assert handoff.is_handoff(case_task)


# --- 5. The stream's events in openapi.json ---------------------------------------------


def test_every_stream_event_type_is_a_schema_in_the_contract() -> None:
    from api.main import app
    from api.stream import EVENT_MODELS
    spec = app.openapi()
    ok = spec["paths"]["/api/v1/cases/{case_id}/events/stream"]["get"]["responses"]["200"]
    schema = ok["content"]["text/event-stream"]["schema"]
    # One wire variant per event type: data is the event's JSON as a string (SSE is text).
    variants = {v["properties"]["event"]["const"]: v["properties"] for v in schema["oneOf"]}
    assert "type" not in schema and len(schema["oneOf"]) == len(EVENT_TYPES)
    assert set(variants) == set(EVENT_TYPES) == set(EVENT_MODELS)
    components = spec["components"]["schemas"]
    for event, wire in variants.items():
        assert wire["data"]["type"] == "string"
        assert wire["data"]["contentMediaType"] == "application/json"
        data = wire["data"]["contentSchema"]["$ref"].rsplit("/", 1)[1]
        assert data == EVENT_MODELS[event].__name__ and data in components
    # The typed envelopes stay in the components for code generators.
    typed = [c for name, c in components.items() if name.endswith("StreamEvent")
             or name == "CaseStreamStateEvent"]
    assert {c["properties"]["event"]["const"] for c in typed} == set(EVENT_TYPES)
