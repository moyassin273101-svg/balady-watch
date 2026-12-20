"""run_check(): one agent check of one task, from the model run to the recorded decision.

Order of authority: the platform's rules, then the confidence threshold, then the model.
- a hand-off the model asked for (create_human_task) ends the check;
- an approval that the dependency rules contradict becomes a hand-off;
- a decision below AGENT_MIN_CONFIDENCE becomes a hand-off with the reason;
- `retry` is only valid while a robot run of the task is unfinished;
- a model that has been failing for AGENT_LLM_OUTAGE_HOURS becomes a hand-off to the
  licensing manager.
Every outcome, a model failure included, is one Agent Step (and so one event on the case's
live stream). One check per task at a time: a second call returns None and does nothing."""
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from pydantic_ai.exceptions import (
    AgentRunError,
    UnexpectedModelBehavior,
    UsageLimitExceeded,
    UserError,
)
from pydantic_ai.models import Model
from pydantic_ai.usage import UsageLimits
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.renewal import settings, tracing
from agents.renewal.agent import Verdict, build_agent
from agents.renewal.context import CheckDeps, task_context
from agents.renewal.llm import LLMConfigError, build_model
from app import rules
from app.models import ACTIVE_RUN_STATUSES, AgentStep
from app.services import agent_checks as checks
from app.services.agent_steps import record_agent_step
from app.services.handoff import REVIEW_ROLES
from app.tenancy import current_tenant
from app.timeutil import riyadh_today, utc_now

log = logging.getLogger(__name__)
VERDICT_TOOL = "verdict"
MODEL_FAILED_AR = "تعذّر تشغيل نموذج الذكاء الاصطناعي؛ سيُعاد التحقق"
LLM_OUTAGE_AR = "خدمة الـ LLM غير متاحة"
NO_DECISION_AR = "لم يتمكن الوكيل من الوصول إلى قرار (رد غير صالح أو تجاوز حد المحاولات)؛ يلزم قرار يدوي"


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


def _handoff(deps: CheckDeps, reason: str, confidence: float, verdict: Verdict | None,
             roles: tuple[str, ...] | None = None) -> CheckOutcome:
    checks.hand_to_human(deps.session, deps.task, reason, confidence, deps.now, roles)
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
        return _handed(deps)
    issues = _rule_issues(deps) if verdict.decision == "approved" else []
    if issues:
        return _handoff(deps, "وجدت القواعد نواقص تمنع الاعتماد: " + "؛ ".join(issues),
                        confidence, verdict)
    if verdict.decision == "retry":         # waiting for the robot is not a decision:
        waiting = any(r.status in ACTIVE_RUN_STATUSES for r in checks.task_runs(session, task))
        if waiting:                         # the confidence threshold does not apply to it
            return _step(deps, VERDICT_TOOL, "retry", summary, confidence)
        return _handoff(deps, f"لم يصل الوكيل إلى قرار ولا يوجد روبوت قيد التشغيل: {summary}",
                        confidence, verdict)
    if confidence < min_confidence:
        reason = (f"ثقة الوكيل ({confidence:.0%}) أقل من الحد ({min_confidence:.0%})، "
                  f"تلزم مراجعة: {summary}")
        return _handoff(deps, reason, confidence, verdict)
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


def _outage_started(deps: CheckDeps) -> datetime:
    """When the current run of model failures began: the oldest of the task's latest
    verdict steps that all recorded an error (this failure itself is not recorded yet)."""
    task = deps.task
    rows = deps.session.scalars(select(AgentStep).where(
        AgentStep.tenant_id == task.tenant_id, AgentStep.task_id == task.id,
        AgentStep.tool == VERDICT_TOOL).order_by(AgentStep.id.desc()).limit(500)).all()
    started = deps.now
    for row in rows:
        if "error" not in (row.output_json or {}) or row.decision == "handoff_human":
            break                      # a working check, or an earlier outage already handed off
        started = row.at
    return started


def _model_failed(deps: CheckDeps, error: Exception) -> CheckOutcome:
    """Record the failure (always one step, so one event). Within the outage window the
    task stays `checking` for a later try; past it the licensing manager gets the task."""
    session, task = deps.session, deps.task
    session.rollback()
    kind = type(error).__name__
    log.warning("agent check of task %s failed: %s", task.id, kind)
    if deps.handoff_step_id is not None:           # handed off before the failure
        return _handed(deps)
    if isinstance(error, (UsageLimitExceeded, UnexpectedModelBehavior)):
        # The service answered; the agent looped or answered badly. Retrying will not help.
        checks.hand_to_human(session, task, NO_DECISION_AR, 0.0, deps.now)
        return _step(deps, "create_human_task", "handoff_human", NO_DECISION_AR, 0.0,
                     {"failure": kind})
    limit = timedelta(hours=settings.llm_outage_hours())
    down = deps.now - _outage_started(deps)
    if down < limit:
        return _step(deps, VERDICT_TOOL, "retry", MODEL_FAILED_AR, 0.0, {"error": kind})
    hours = int(down.total_seconds() // 3600)
    reason = f"{LLM_OUTAGE_AR} من {hours} ساعة؛ المهمة تحتاج إلى قرار يدوي"
    checks.hand_to_human(session, task, reason, 0.0, deps.now, REVIEW_ROLES)
    return _step(deps, VERDICT_TOOL, "handoff_human", reason, 0.0,
                 {"error": kind, "outage_hours": hours})


def _handed(deps: CheckDeps) -> CheckOutcome:
    step = deps.session.scalars(select(AgentStep).where(
        AgentStep.tenant_id == deps.task.tenant_id,
        AgentStep.id == deps.handoff_step_id)).one()
    return CheckOutcome(deps.task.id, "handoff_human", step.summary_ar, step.confidence,
                        step.id)


def run_check(session: Session, task_id: int, *, model: Model | None = None,
              today: date | None = None, now: datetime | None = None,
              tenant_id: str | None = None) -> CheckOutcome | None:
    """Verify the task and record the decision. Commits. Raises CheckError when the task is
    not waiting for a check. Returns None, having changed nothing, when another check of the
    same task is running (the claim is one atomic UPDATE). `model` is for tests; by default
    it comes from LLM_PROVIDER. A model failure is recorded as `retry` and leaves the task
    in `checking`; after AGENT_LLM_OUTAGE_HOURS of failures it is handed to a person."""
    tid = current_tenant(tenant_id)
    at = now or utc_now()
    task = checks.checkable_task(session, tid, task_id)
    lease = timedelta(minutes=settings.check_lease_minutes())
    if not checks.claim_check(session, task, at, lease):
        log.info("agent check of task %s skipped: another check holds it", task_id)
        return None
    deps = CheckDeps(session=session, task=task, now=at, today=today or riyadh_today(at))
    meta = {"case_id": task.case_id, "task_id": task.id, "step": task.step.key}
    try:
        with tracing.trace("renewal_check", meta) as trace_id:
            deps.trace_id = trace_id
            try:
                verdict = _ask_model(deps, model)
            except (AgentRunError, UserError, LLMConfigError) as e:
                return _model_failed(deps, e)
            return _conclude(deps, verdict, settings.min_confidence())
    finally:
        checks.release_check(session, task, at)
