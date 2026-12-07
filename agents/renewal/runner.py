"""run_check(): one agent check of one task, from the model run to the recorded decision.

Order of authority: the platform's rules, then the confidence threshold, then the model.
- a hand-off the model asked for (create_human_task) ends the check;
- an approval that the dependency rules contradict becomes a hand-off;
- a decision below AGENT_MIN_CONFIDENCE becomes a hand-off with the reason;
- `retry` is only valid while a robot run of the task is unfinished.
Every outcome is one Agent Step (and so one event on the case's live stream)."""
import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.models import Model
from pydantic_ai.usage import UsageLimits
from sqlalchemy.orm import Session

from agents.renewal import settings, tracing
from agents.renewal.agent import Verdict, build_agent
from agents.renewal.context import CheckDeps, task_context
from agents.renewal.llm import LLMConfigError, build_model
from app import rules
from app.models import ACTIVE_RUN_STATUSES, AgentStep
from app.services import agent_checks as checks
from app.services.agent_steps import record_agent_step
from app.tenancy import current_tenant

log = logging.getLogger(__name__)
VERDICT_TOOL = "verdict"
MODEL_FAILED_AR = "تعذّر تشغيل نموذج الذكاء الاصطناعي؛ التحقق هيتعاد"


@dataclass(frozen=True)
class CheckOutcome:
    task_id: int
    decision: str               # one of AGENT_DECISIONS
    summary_ar: str
    confidence: float
    agent_step_id: int


def _step(deps: CheckDeps, tool: str, decision: str, summary_ar: str, confidence: float,
          output: dict[str, Any] | None = None) -> CheckOutcome:
    """Record the final decision (commits everything the check changed)."""
    task = deps.task
    step = record_agent_step(
        deps.session, task.tenant_id, task.case_id, tool=tool, summary_ar=summary_ar,
        decision=decision, confidence=confidence, task_id=task.id, output_json=output,
        trace_id=deps.trace_id, at=deps.now)
    return CheckOutcome(task.id, decision, step.summary_ar, confidence, step.id)


def _handoff(deps: CheckDeps, reason: str, confidence: float,
             verdict: Verdict | None) -> CheckOutcome:
    checks.hand_to_human(deps.session, deps.task, reason, confidence, deps.now)
    return _step(deps, "create_human_task", "handoff_human", reason, confidence,
                 verdict.model_dump() if verdict else None)


def _rule_issues(deps: CheckDeps) -> list[str]:
    """Dependency issues that forbid an approval of a `dependencies` check, whether or not
    the model called the tool."""
    if deps.task.step.check_strategy != "dependencies":
        return []
    if deps.issues is None:
        deps.issues = rules.check_dependencies(deps.task.case.asset)
    return deps.issues


def _conclude(deps: CheckDeps, verdict: Verdict, min_confidence: float) -> CheckOutcome:
    session, task = deps.session, deps.task
    summary, confidence = verdict.summary_ar.strip(), verdict.confidence
    if deps.handoff_step_id is not None:        # the model already handed it to a person
        step = session.get(AgentStep, deps.handoff_step_id)
        return CheckOutcome(task.id, "handoff_human", step.summary_ar, step.confidence, step.id)
    issues = _rule_issues(deps) if verdict.decision == "approved" else []
    if issues:
        return _handoff(deps, "القواعد لقت نواقص تمنع الاعتماد: " + "؛ ".join(issues),
                        confidence, verdict)
    if confidence < min_confidence:
        reason = (f"ثقة الـ Agent ({confidence:.0%}) أقل من الحد ({min_confidence:.0%})، "
                  f"محتاجة مراجعة: {summary}")
        return _handoff(deps, reason, confidence, verdict)
    if verdict.decision == "retry":
        waiting = any(r.status in ACTIVE_RUN_STATUSES for r in checks.task_runs(session, task))
        if not waiting:
            return _handoff(deps, f"الـ Agent ماوصلش لقرار ومفيش روبوت شغال: {summary}",
                            confidence, verdict)
        return _step(deps, VERDICT_TOOL, "retry", summary, confidence)
    if verdict.decision == "approved":
        checks.pass_check(session, task, summary, deps.now)
    else:
        checks.fail_check(session, task, summary)
    return _step(deps, VERDICT_TOOL, verdict.decision, summary, confidence)


def _ask_model(deps: CheckDeps, model: Model | None) -> Verdict:
    result = build_agent().run_sync(
        task_context(deps), deps=deps, model=model or build_model(),
        usage_limits=UsageLimits(request_limit=settings.max_requests()))
    return result.output


def run_check(session: Session, task_id: int, *, model: Model | None = None,
              today: date | None = None, now: datetime | None = None,
              tenant_id: str | None = None) -> CheckOutcome:
    """Verify the task and record the decision. Commits. Raises CheckError when the task is
    not waiting for a check. `model` is for tests; by default it comes from LLM_PROVIDER.
    A model failure is recorded as `retry` and leaves the task in `checking`: the caller
    (the Temporal activity, P2.4) decides how often to try again."""
    tid = current_tenant(tenant_id)
    at = now or datetime.utcnow()
    task = checks.checkable_task(session, tid, task_id)
    checks.start_check(session, task)
    session.commit()
    deps = CheckDeps(session=session, task=task, now=at, today=today or date.today())
    meta = {"case_id": task.case_id, "task_id": task.id, "step": task.step.key}
    with tracing.trace("renewal_check", meta) as trace_id:
        deps.trace_id = trace_id
        try:
            verdict = _ask_model(deps, model)
        except (AgentRunError, UserError, LLMConfigError) as e:
            session.rollback()
            log.warning("agent check of task %s failed: %s", task.id, type(e).__name__)
            if deps.handoff_step_id is not None:       # handed off before the failure
                step = session.get(AgentStep, deps.handoff_step_id)
                return CheckOutcome(task.id, "handoff_human", step.summary_ar,
                                    step.confidence, step.id)
            return _step(deps, VERDICT_TOOL, "retry", MODEL_FAILED_AR, 0.0,
                         {"error": type(e).__name__})
        return _conclude(deps, verdict, settings.min_confidence())
