"""Step outcomes: a finished step's outcome chooses the next step
(docs/features/renewal-v4-design.md §b).

A step with `outcomes` is finished with one of them (validate_outcome, by whoever finishes
it). When the case has no open task, the engine calls apply_branch() before it starts the
next step: the steps between the finished step and its outcome's target become `skipped`
(the existing next_step() then finds the target, since skipped tasks count as taken), and
the target END skips every step left and marks the case with the outcome, so close_case()
expects no renewed license.

Idempotent: once a step after the finished one has a task, the branch was taken. Steps
without outcomes (every template before v4) never branch.
"""
import logging
from datetime import datetime
from enum import Enum
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, Case, Task, TemplateStep
from app.services import audit
from app.services.agent_steps import record_agent_step
from app.services.events import emit
from app.services.handoff import HandoffError
from app.templates import END

log = logging.getLogger("balady_watch.outcomes")

BRANCH_TOOL = "workflow"
BRANCH_AR = "النتيجة «{outcome}» في خطوة «{step}»: الانتقال إلى «{target}»"
END_AR = "النتيجة «{outcome}» في خطوة «{step}»: تُغلق الحالة دون الخطوات الباقية"
END_TARGET_AR = "إغلاق الحالة"
STUCK_AR = ("انتهت خطوة «{step}» في الحالة {ref} دون نتيجة صالحة، فتوقفت الحالة. "
            "يلزم تصحيح البيانات")
OUTCOME_REQUIRED_AR = "اختر نتيجة هذه الخطوة"
OUTCOME_UNKNOWN_AR = "هذه النتيجة غير متاحة لهذه الخطوة"
OUTCOME_NOT_ALLOWED_AR = "هذه الخطوة لا تقبل نتيجة"


class Branch(Enum):
    NONE = "none"          # nothing to branch: go on as a linear template
    TAKEN = "taken"        # steps were skipped; next_step() finds the target
    END = "end"            # every step left is skipped; the case closes
    STUCK = "stuck"        # a finished branching step has no usable outcome: wait


def validate_outcome(step: TemplateStep, outcome: str | None) -> str | None:
    """The outcome to store for a step being finished. A branching step needs one of its
    outcomes, any other step refuses one (422, Arabic)."""
    value = (outcome or "").strip() or None
    if not step.outcomes:
        if value is not None:
            raise HandoffError(OUTCOME_NOT_ALLOWED_AR, 422)
        return None
    if value is None:
        raise HandoffError(OUTCOME_REQUIRED_AR, 422)
    if value not in step.outcomes:
        raise HandoffError(OUTCOME_UNKNOWN_AR, 422)
    return value


def _last_done(case: Case) -> Task | None:
    """The done task of the highest step that has a task, when no later step has one."""
    taken = [t for t in case.tasks if t.state != "cancelled"]
    if not taken:
        return None
    last = max(taken, key=lambda t: (t.step.seq, t.id))
    return last if last.state == "done" else None


def apply_branch(session: Session, case: Case, at: datetime) -> Branch:
    """Take the branch of the case's last finished step, if it has one. Flushes; the caller
    commits."""
    task = _last_done(case)
    if task is None or not task.step.next_by_outcome:
        return Branch.NONE
    target = task.step.next_by_outcome.get(task.outcome or "")
    if target is None:
        _stuck(session, case, task)
        return Branch.STUCK
    steps = sorted(case.template.steps, key=lambda s: s.seq)
    goal = None if target == END else next((s for s in steps if s.key == target), None)
    if target != END and goal is None:
        _stuck(session, case, task)
        return Branch.STUCK
    stop = goal.seq if goal is not None else None
    skipped = [s for s in steps if s.seq > task.step.seq and (stop is None or s.seq < stop)]
    for s in skipped:
        _skip(session, case, s, task, at)
    summary = (END_AR if goal is None else BRANCH_AR).format(
        outcome=task.outcome, step=task.step.name,
        target=goal.name if goal is not None else END_TARGET_AR)
    case_id, task_id = cast(int, case.id), cast(int, task.id)    # untyped Columns
    record_agent_step(session, case.tenant_id, case_id, tool=BRANCH_TOOL, task_id=task_id,
                      summary_ar=summary, decision="info", confidence=1.0, at=at,
                      output_json={"outcome": task.outcome, "target": target,
                                   "skipped": [s.key for s in skipped]}, commit=False)
    if goal is None:
        case.outcome = task.outcome
        session.flush()
        return Branch.END
    session.flush()
    return Branch.TAKEN


def _skip(session: Session, case: Case, step: TemplateStep, by: Task, at: datetime) -> None:
    task = Task(tenant_id=case.tenant_id, case_id=case.id, step_id=step.id, state="skipped",
                completed_at=at, note=f"branch:{by.outcome}")
    session.add(task)
    case.tasks.append(task)
    session.flush()
    audit.record(session, case.tenant_id, audit.SYSTEM, "task.skip", "task", task.id,
                 before=None,
                 after={"state": "skipped", "reason": "branch", "outcome": by.outcome,
                        "case_id": case.id, "step": step.key, "from": by.step.key})
    emit(session, case.tenant_id, cast(int, case.id), "task", {"task_id": task.id})


def _stuck(session: Session, case: Case, task: Task) -> None:
    """Never guess a path: log it, and alert the licensing manager once (on the asset)."""
    log.error("case %s: step %s is done without a usable outcome (%r); the case waits",
              case.id, task.step.key, task.outcome)
    message = STUCK_AR.format(step=task.step.name, ref=case.ref)
    known = session.scalars(select(Alert.id).where(
        Alert.tenant_id == case.tenant_id, Alert.asset_id == case.asset_id,
        Alert.kind == "license", Alert.message == message)).first()
    if known is None:
        session.add(Alert(tenant_id=case.tenant_id, asset_id=case.asset_id,
                          level="critical", message=message))
        session.flush()
