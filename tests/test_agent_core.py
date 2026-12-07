"""P2.3 (B) Agent Core: run_check() with a scripted model (no network). Tools, the confidence
threshold, the rules' authority, hand-offs, and every decision on agent_steps/case_events."""
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.renewal import run_check, settings
from agents.renewal.llm import LLMConfigError, build_model
from app.models import AgentStep, Asset, Branch, CaseEvent, RobotRun, Task
from app.services import agent_checks as checks
from app.services import robots
from app.services.cases import open_due_cases
from app.services.stream import read_events
from app.tenancy import DEFAULT_TENANT_ID as T

from .conftest import TODAY
from .test_cases import _asset

NOW = datetime(2026, 1, 1, 9, 0)
OFFICER = "officer@deraah.test"
MANAGER = "licensing.manager@deraah.test"
Turn = dict[str, Any] | list[tuple[str, dict[str, Any]]]


def scripted(*turns: Turn) -> FunctionModel:
    """A model that answers turn by turn: a list of (tool, args) calls, or a verdict dict."""
    left = list(turns)

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        turn = left.pop(0)
        if isinstance(turn, dict):
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, turn)])
        return ModelResponse(parts=[ToolCallPart(name, args) for name, args in turn])
    return FunctionModel(answer)


def verdict(decision: str, confidence: float = 0.95, summary: str = "تم التحقق") -> dict:
    return {"decision": decision, "summary_ar": summary, "confidence": confidence}


@pytest.fixture
def case_task(session: Session, branch: Branch) -> Task:
    """A Balady license due in 30 days: its case, at step 1 (check_requirements, pending)."""
    _asset(session, branch.id, "balady", 30, number="LIC-1")
    [case] = open_due_cases(session, today=TODAY)
    return case.tasks[0]


@pytest.fixture
def step_task(session: Session, case_task: Task) -> Callable[..., Task]:
    """A task of the same case at another template step."""
    def _make(key: str, state: str = "pending", **fields: Any) -> Task:
        step = next(s for s in case_task.case.template.steps if s.key == key)
        task = Task(tenant_id=T, case_id=case_task.case_id, step_id=step.id, state=state,
                    **fields)
        session.add(task)
        session.commit()
        return task
    return _make


def check(session: Session, task: Task, *turns: Turn) -> Any:
    return run_check(session, task.id, model=scripted(*turns), today=TODAY, now=NOW)


def steps(session: Session) -> list[AgentStep]:
    return list(session.scalars(select(AgentStep).order_by(AgentStep.id)).all())


def civil_defense(session: Session, branch: Branch, days: int) -> Asset:
    return _asset(session, branch.id, "civil_defense", days)


# --- Verdicts ---------------------------------------------------------------------------


def test_approved_check_finishes_the_task_and_records_each_step(
        session: Session, branch: Branch, case_task: Task) -> None:
    civil_defense(session, branch, 200)
    out = check(session, case_task, [("read_asset", {})], [("check_dependencies", {})],
                verdict("approved", 0.93, "المتطلبات مكتملة"))
    assert (out.decision, out.confidence) == ("approved", 0.93)
    assert case_task.state == "done" and case_task.completed_at == NOW
    assert case_task.check_result == {"ok": True, "reason": "المتطلبات مكتملة"}
    assert case_task.case.state == "in_progress"
    rows = steps(session)
    assert [(s.tool, s.decision) for s in rows] == [
        ("read_asset", "info"), ("check_dependencies", "info"), ("verdict", "approved")]
    assert all(s.task_id == case_task.id and s.summary_ar for s in rows)
    assert rows[-1].id == out.agent_step_id


def test_every_decision_reaches_the_live_stream(
        session: Session, branch: Branch, case_task: Task, grant) -> None:
    from app.services.access import load_principal
    civil_defense(session, branch, 200)
    check(session, case_task, [("check_dependencies", {})], verdict("approved"))
    events = session.scalars(select(CaseEvent).where(
        CaseEvent.case_id == case_task.case_id).order_by(CaseEvent.id)).all()
    agent_events = [e for e in events if e.type == "agent_step"]
    assert [e.payload_json["agent_step_id"] for e in agent_events] == [
        s.id for s in steps(session)]
    assert {"task", "case"} <= {e.type for e in events}
    viewer = load_principal(session, grant("viewer@deraah.test", "viewer").user)
    batch = read_events(session, viewer, case_task.case_id, now=datetime.utcnow())
    shown = [e.data for e in batch.events if e.type == "agent_step"]
    assert [d["tool"] for d in shown] == ["فحص الاعتماديات", "قرار التحقق"]
    assert shown[-1]["decision"] == "approved" and shown[-1]["summary"] == "تم التحقق"


def test_rejected_agent_step_keeps_the_reason(session: Session, case_task: Task) -> None:
    out = check(session, case_task, [("check_dependencies", {})],
                verdict("rejected", 0.97, "مفيش شهادة دفاع مدني للفرع"))
    assert out.decision == "rejected"
    assert case_task.state == "rejected" and case_task.attempts == 1
    assert case_task.check_result == {"ok": False, "reason": "مفيش شهادة دفاع مدني للفرع"}
    assert "لا توجد شهادة دفاع مدني" in steps(session)[0].summary_ar


def test_human_submission_is_returned_then_escalated(
        session: Session, step_task: Callable[..., Task]) -> None:
    task = step_task("complete_documents", "submitted")
    check(session, task, [("read_documents", {})], verdict("rejected", 0.9, "المستند ناقص"))
    assert (task.state, task.attempts, task.case.state) == ("rejected", 1, "waiting_human")
    task.state = "submitted"
    session.commit()
    check(session, task, verdict("rejected", 0.9, "المستند لسه ناقص"))
    assert (task.state, task.attempts) == ("escalated", checks.MAX_REJECTIONS)


# --- Confidence threshold and hand-off --------------------------------------------------


def test_low_confidence_creates_a_human_task_with_the_reason(
        session: Session, branch: Branch, case_task: Task, grant) -> None:
    civil_defense(session, branch, 200)
    officer = grant(OFFICER, "branch_officer", "branch", branch.code).user_id
    grant(MANAGER, "licensing_manager")
    out = check(session, case_task, verdict("approved", 0.5, "غالبًا المتطلبات مكتملة"))
    assert out.decision == "handoff_human" and out.confidence == 0.5
    assert "50%" in out.summary_ar and "80%" in out.summary_ar
    assert "غالبًا المتطلبات مكتملة" in out.summary_ar
    assert (case_task.state, case_task.assignee_id) == ("assigned", officer)
    assert case_task.assigned_at == NOW and case_task.due_at > NOW
    assert case_task.check_result["handoff"] is True
    assert case_task.check_result["reason"] == out.summary_ar
    assert case_task.case.state == "waiting_human"
    [step] = steps(session)
    assert (step.tool, step.decision, step.confidence) == (
        "create_human_task", "handoff_human", 0.5)


@pytest.mark.parametrize("raw, confidence, decision", [
    ("0.6", 0.7, "approved"), ("0.6", 0.59, "handoff_human"),
    ("0.95", 0.9, "handoff_human"), ("", 0.8, "approved"), ("", 0.79, "handoff_human"),
    ("high", 0.79, "handoff_human"), ("7", 0.79, "handoff_human")])
def test_threshold_comes_from_agent_min_confidence(
        session: Session, branch: Branch, case_task: Task, monkeypatch: pytest.MonkeyPatch,
        raw: str, confidence: float, decision: str) -> None:
    monkeypatch.setenv("AGENT_MIN_CONFIDENCE", raw)
    civil_defense(session, branch, 200)
    assert check(session, case_task, verdict("approved", confidence)).decision == decision


def test_low_confidence_rejection_is_handed_off_too(session: Session, case_task: Task) -> None:
    out = check(session, case_task, verdict("rejected", 0.3, "مش متأكد"))
    assert out.decision == "handoff_human"
    assert case_task.state == "escalated" and case_task.assignee_id is None   # nobody to assign


def test_handoff_falls_back_to_the_licensing_manager(
        session: Session, case_task: Task, grant) -> None:
    grant("other.officer@deraah.test", "branch_officer", "global").user.is_active = False
    manager = grant(MANAGER, "licensing_manager").user_id
    session.commit()
    check(session, case_task, verdict("approved", 0.1))
    assert (case_task.state, case_task.assignee_id) == ("assigned", manager)


def test_review_of_a_persons_submission_goes_to_the_manager(
        session: Session, branch: Branch, step_task: Callable[..., Task], grant) -> None:
    officer = grant(OFFICER, "branch_officer", "branch", branch.code).user_id
    manager = grant(MANAGER, "licensing_manager").user_id
    task = step_task("complete_documents", "submitted", assignee_id=officer)
    check(session, task, verdict("approved", 0.4))
    assert (task.state, task.assignee_id) == ("escalated", manager)


def test_model_can_hand_off_with_the_tool(session: Session, case_task: Task, grant) -> None:
    manager = grant(MANAGER, "licensing_manager").user_id
    reason = "عقد الإيجار مش واضح، محتاج مراجعة يدوية"
    out = check(session, case_task, [("create_human_task", {"reason_ar": reason})],
                [("create_human_task", {"reason_ar": "تاني"})], verdict("approved", 0.99))
    assert (out.decision, out.summary_ar) == ("handoff_human", reason)
    assert (case_task.state, case_task.assignee_id) == ("assigned", manager)
    assert case_task.check_result["reason"] == reason
    assert [s.decision for s in steps(session)] == ["handoff_human"]   # one hand-off, no verdict


def test_rules_overrule_a_confident_approval(session: Session, case_task: Task) -> None:
    """No Civil Defense certificate: the rules refuse, even if the model never asked them."""
    out = check(session, case_task, verdict("approved", 0.99, "كله تمام"))
    assert out.decision == "handoff_human"
    assert "لا توجد شهادة دفاع مدني" in out.summary_ar
    assert case_task.state != "done"


# --- Robot runs -------------------------------------------------------------------------


def test_agent_requests_the_steps_robot_and_waits(
        session: Session, step_task: Callable[..., Task]) -> None:
    robots.ensure_robot_setup(session, T)
    task = step_task("verify_payment")
    out = check(session, task, [("request_robot_run", {})],
                verdict("retry", 0.9, "مستني نتيجة روبوت التحقق من السداد"))
    assert out.decision == "retry" and task.state == "checking"
    [run] = session.scalars(select(RobotRun)).all()
    assert (run.task_id, run.action, run.status, run.requested_by) == (
        task.id, "verify_payment", "ready", None)
    assert [(s.tool, s.decision) for s in steps(session)] == [
        ("request_robot_run", "info"), ("verdict", "retry")]
    types = [e.type for e in session.scalars(select(CaseEvent).order_by(CaseEvent.id))]
    assert "robot_run" in types
    # A second check while the run is unfinished does not queue another one.
    check(session, task, [("request_robot_run", {})], verdict("retry", 0.9))
    assert len(session.scalars(select(RobotRun)).all()) == 1


def test_finished_run_is_judged_not_requested_again(
        session: Session, step_task: Callable[..., Task]) -> None:
    robots.ensure_robot_setup(session, T)
    task = step_task("verify_payment")
    check(session, task, [("request_robot_run", {})], verdict("retry", 0.9))
    run = session.scalars(select(RobotRun)).one()
    run.status, run.result_json = "done", {"payment_status": "paid"}
    session.commit()
    out = check(session, task, [("request_robot_run", {})],
                verdict("approved", 0.96, "السداد ظاهر على البوابة"))
    assert out.decision == "approved" and task.state == "done"
    assert len(session.scalars(select(RobotRun)).all()) == 1


def test_retry_without_a_running_robot_is_handed_off(session: Session, case_task: Task) -> None:
    out = check(session, case_task, verdict("retry", 0.9, "هحاول تاني"))
    assert out.decision == "handoff_human" and "هحاول تاني" in out.summary_ar


def test_robot_tool_is_refused_on_a_step_without_a_robot(
        session: Session, branch: Branch, case_task: Task) -> None:
    civil_defense(session, branch, 200)
    robots.ensure_robot_setup(session, T)
    out = check(session, case_task, [("request_robot_run", {})], verdict("approved"))
    assert out.decision == "approved"
    assert session.scalars(select(RobotRun)).all() == []


def test_agent_runs_per_task_are_capped(session: Session, step_task: Callable[..., Task]) -> None:
    robots.ensure_robot_setup(session, T)
    task = step_task("verify_payment", "checking")
    for _ in range(checks.MAX_AGENT_RUNS):
        run = checks.request_agent_run(session, task, NOW)
        run.status = "failed"
        session.commit()
    with pytest.raises(checks.CheckError):
        checks.request_agent_run(session, task, NOW)


# --- Failures and guards ----------------------------------------------------------------


def test_model_failure_is_recorded_as_retry(session: Session, case_task: Task) -> None:
    def broken(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        from pydantic_ai.exceptions import ModelHTTPError
        raise ModelHTTPError(503, "test-model", "secret-key-123")
    out = run_check(session, case_task.id, model=FunctionModel(broken), today=TODAY, now=NOW)
    assert (out.decision, out.confidence) == ("retry", 0.0)
    assert case_task.state == "checking"
    [step] = steps(session)
    assert step.output_json == {"error": "ModelHTTPError"}
    assert "secret" not in step.summary_ar


def test_missing_key_is_a_retry_not_a_crash(
        session: Session, case_task: Task, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMConfigError):
        build_model()
    assert run_check(session, case_task.id, today=TODAY, now=NOW).decision == "retry"


def test_real_model_requests_are_blocked_in_tests(
        session: Session, case_task: Task, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    with pytest.raises(RuntimeError, match="ALLOW_MODEL_REQUESTS"):
        run_check(session, case_task.id, today=TODAY, now=NOW)


@pytest.mark.parametrize("provider, key_var, cls", [
    ("gemini", "GEMINI_API_KEY", "GoogleModel"), ("anthropic", "ANTHROPIC_API_KEY",
                                                  "AnthropicModel"),
    ("ollama", None, "OpenAIChatModel")])
def test_model_follows_llm_provider(monkeypatch: pytest.MonkeyPatch, provider: str,
                                    key_var: str | None, cls: str) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    if key_var:
        monkeypatch.setenv(key_var, "test-key")
    assert type(build_model()).__name__ == cls


def test_only_waiting_checks_can_run(session: Session, case_task: Task,
                                     step_task: Callable[..., Task]) -> None:
    for task in (step_task("submit_renewal"), step_task("approve_fees", "assigned"),
                 step_task("pay_sadad", "submitted"),            # no check strategy
                 step_task("complete_documents", "assigned")):   # not submitted yet
        with pytest.raises(checks.CheckError):
            run_check(session, task.id, model=scripted(), today=TODAY, now=NOW)
    with pytest.raises(checks.CheckError):
        run_check(session, case_task.id, model=scripted(), tenant_id="other")
    case_task.case.state = "closed"
    session.commit()
    with pytest.raises(checks.CheckError):
        run_check(session, case_task.id, model=scripted())
    assert steps(session) == []


def test_agent_works_without_langfuse(session: Session, branch: Branch, case_task: Task,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """Keys set but the client unavailable: the check still runs, with no trace id."""
    import builtins
    real_import = builtins.__import__

    def no_langfuse(name: str, *args: Any, **kwargs: Any) -> Any:
        if name.startswith("langfuse"):
            raise ImportError("langfuse is not installed")
        return real_import(name, *args, **kwargs)
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    monkeypatch.setattr("agents.renewal.tracing._client", None)
    monkeypatch.setattr(builtins, "__import__", no_langfuse)
    civil_defense(session, branch, 200)
    out = check(session, case_task, verdict("approved"))
    assert out.decision == "approved" and steps(session)[0].trace_id is None


def test_trace_id_is_stored_on_the_steps(session: Session, branch: Branch, case_task: Task,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    class Span:
        def __enter__(self) -> "Span":
            return self

        def __exit__(self, *exc: Any) -> None:
            return None

    class Client:
        def start_as_current_observation(self, **kwargs: Any) -> Span:
            return Span()

        def get_current_trace_id(self) -> str:
            return "trace-abc"
    monkeypatch.setattr("agents.renewal.tracing._langfuse", lambda: Client())
    civil_defense(session, branch, 200)
    check(session, case_task, [("check_dependencies", {})], verdict("approved"))
    assert {s.trace_id for s in steps(session)} == {"trace-abc"}


def test_min_confidence_default() -> None:
    assert settings.min_confidence() == settings.DEFAULT_MIN_CONFIDENCE == 0.8
