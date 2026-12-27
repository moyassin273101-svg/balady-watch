"""The engine's side of "no stage done without proof" (renewal stages design §2.2).

Before the step engine starts a step of a later stage, or closes the case, hold() looks at
every finished stage before it. A stage whose proof is missing is not left behind: the
stage's last task goes back to a person (the licensing manager) with what is missing, and
the engine waits. The entry points already refuse a finish without proof
(require() here for a person, stage_proof.result_problems for a robot); this is the net
under them.

When every stage is proven and no step is left, archive() writes the archive record
(`case.archive` in audit_log: the proofs of every stage, ids only), which is stage 12's
own proof. Cases of v3/v4 (no stages) and cases an outcome ended pass through untouched.
"""
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Case, Task, TemplateStep
from app.services import audit, stage_proof
from app.services.agent_steps import record_agent_step
from app.services.handoff import REVIEW_ROLES, HandoffError, hand_to_human, is_handoff
from app.timeutil import as_utc, riyadh_today, utc_now

GATE_TOOL = "stage_gate"
FINISHED: tuple[str, ...] = ("done", "skipped")
EXPIRY_AR = "تاريخ الانتهاء الجديد يُسجَّل عند إغلاق خطوة تنزيل الرخصة يدويًا فقط"
ENDED_AR = "هذه الحالة مغلقة"
EXPIRY_PAST_AR = "تاريخ الانتهاء الجديد يجب أن يكون بعد تاريخ اليوم"
HOLD_AR = "المرحلة {no} لم تكتمل بإثباتها. الناقص: {items}. تلزم مراجعة الخطوة وإرفاق الإثبات"


def stage_steps(case: Case) -> dict[int, list[TemplateStep]]:
    """{stage number: its steps in seq order}, stages in order."""
    out: dict[int, list[TemplateStep]] = {}
    for s in sorted(case.template.steps, key=lambda s: s.seq):
        if s.stage is not None:
            out.setdefault(int(s.stage), []).append(s)
    return dict(sorted(out.items()))


def _lacking(ev: stage_proof.Evidence, steps: list[TemplateStep],
             closing: bool) -> list[str] | None:
    """The proof kinds a finished stage lacks; None when the stage is not finished (a step
    without a task, or still open)."""
    tasks = [ev.latest.get(int(s.id)) for s in steps]
    if any(t is None or t.state not in FINISHED for t in tasks):
        return None
    kinds = [k for s in steps for k in stage_proof.missing(stage_proof.step_items(ev, s))]
    # the archive record is written by archive() right after this check
    return [k for k in kinds if not (closing and k == "archive_record")]


def hold(session: Session, case: Case, step: TemplateStep | None, at: datetime) -> Task | None:
    """Before `step` starts (None = the case is about to close): the task handed back to a
    person because an earlier stage has no proof, or None to go on. Flushes."""
    if not stage_proof.is_staged(case) or case.outcome is not None:
        return None
    if step is not None and step.stage is None:
        return None                      # a step outside the stages (the closure decision)
    ev = stage_proof.load(session, case)
    for no, steps in stage_steps(case).items():
        if step is not None and no >= int(step.stage):
            break
        lacking = _lacking(ev, steps, closing=step is None)
        if lacking:
            return _hand_back(session, case, no, steps, lacking, ev, at)
    return None


def _hand_back(session: Session, case: Case, no: int, steps: list[TemplateStep],
               lacking: list[str], ev: stage_proof.Evidence, at: datetime) -> Task:
    owner = next(s for s in reversed(steps) if any(     # the last step that itself lacks one
        k in lacking for k in stage_proof.missing(stage_proof.step_items(ev, s))))
    task = ev.latest[int(owner.id)]
    case_id, task_id = int(case.id), int(task.id)
    before = {"state": task.state}
    reason = HOLD_AR.format(no=no, items="، ".join(stage_proof.LABELS_AR[k] for k in lacking))
    task.completed_at = task.completed_by = None  # type: ignore[assignment]
    hand_to_human(session, task, reason, 1.0, at, roles=REVIEW_ROLES)
    record_agent_step(session, case.tenant_id, case_id, tool=GATE_TOOL, summary_ar=reason,
                      decision="handoff_human", confidence=1.0, task_id=task_id, at=at,
                      output_json={"stage": no, "missing": lacking}, commit=False)
    audit.record(session, case.tenant_id, audit.SYSTEM, "task.proof_missing", "task", task.id,
                 before=before, after={"state": task.state, "case_id": case.id, "stage": no,
                                       "step": owner.key, "missing": lacking})
    session.flush()
    return task


def _summary(item: dict[str, Any]) -> dict[str, Any]:
    """A proof in the archive record: what and where (ids only, no values or names)."""
    return {"kind": item["kind"], "document_id": item["document_id"],
            "robot_run_id": item["robot_run_id"]}


def archive_on_close(session: Session, task: Task, at: datetime) -> bool:
    """A person closes the stage-12 step: with every other stage finished and proven, the
    archive record is written now, in the same transaction, so the step's own proof exists
    when it is checked. True when the record exists afterwards; 409 when the case ended
    (a cancellation that committed first) while this close waited for its row. Flushes."""
    case = task.case
    if not stage_proof.is_staged(case) or case.outcome is not None:
        return False
    ev = stage_proof.load(session, case)
    for no, steps in stage_steps(case).items():
        if no != int(task.step.stage) and _lacking(ev, steps, closing=True) != []:
            return False
    archive(session, case, at)
    if case.state not in ACTIVE_CASE_STATES:
        raise HandoffError(ENDED_AR)
    return stage_proof.load(session, case).archive is not None


def archive(session: Session, case: Case, at: datetime) -> bool:
    """The archive record of a staged case whose stages are all proven (hold() passed).
    Written once: the case row is locked and the record looked up again, so a second
    caller (a retried engine pass, a person's close) finds it. False when it exists, for
    v3/v4 cases and for cases an outcome ended. The locked row is read again: a case that
    was cancelled or closed while this call waited is not archived. Flushes."""
    if not stage_proof.is_staged(case) or case.outcome is not None:
        return False
    session.scalars(select(Case).where(Case.tenant_id == case.tenant_id, Case.id == case.id)
                    .with_for_update().execution_options(populate_existing=True)).one()
    if case.outcome is not None or case.state not in ACTIVE_CASE_STATES:
        return False
    ev = stage_proof.load(session, case)
    if ev.archive is not None:
        return False
    stages = [{"no": no, "proof": [_summary(i) for s in steps
                                   for i in stage_proof.step_items(ev, s)
                                   if i["state"] == "present"]}
              for no, steps in stage_steps(case).items()]
    audit.record(session, case.tenant_id, audit.SYSTEM, stage_proof.ARCHIVE_ACTION, "case",
                 case.id, after={"asset_id": case.asset_id, "stages": stages,
                                 "archived_at": as_utc(at).isoformat()})
    session.flush()
    return True


def _given_expiry(task: Task, new_expiry: date | None, at: datetime) -> str | None:
    """The expiry date a person gives with a by-hand close (422 where it has no place)."""
    if new_expiry is None:
        return None
    if not is_handoff(task) or "new_expiry" not in (task.step.proof or ()):
        raise HandoffError(EXPIRY_AR, 422)
    if new_expiry <= riyadh_today(at):
        raise HandoffError(EXPIRY_PAST_AR, 422)
    return new_expiry.isoformat()


def require(session: Session, task: Task, evidence_file_id: int | None,
            at: datetime | None = None, new_expiry: date | None = None) -> str | None:
    """Refuse (409, code proof_missing) a person finishing a staged step without its proof.
    Steps of v3/v4 (no stage) are never refused here. Returns the new expiry date the
    person gave (ISO), for the caller to store with the decision. The stage-12 step is the
    one whose proof the platform writes: with everything else proven, the archive record
    is written here, in the caller's transaction (archive(), once per case)."""
    step, when = task.step, at or utc_now()
    given = _given_expiry(task, new_expiry, when)
    if step.stage is None or not step.proof:
        return given
    ev = stage_proof.load(session, task.case)
    ev.latest[int(step.id)] = task
    ev.expiry = given or ev.expiry
    closing = is_handoff(task)
    lacking = [k for k in stage_proof.missing(
        stage_proof.step_items(ev, step, evidence_file_id, closing=closing))
               if not (closing and k in stage_proof.DECISION_KINDS)]
    if lacking == [stage_proof.ARCHIVE_KIND] and archive_on_close(session, task, when):
        lacking = []
    if not lacking:
        return given
    names = "، ".join(stage_proof.LABELS_AR[k] for k in lacking)
    robot_only = all(k in stage_proof.ROBOT_ONLY_KINDS for k in lacking)
    text = stage_proof.ROBOT_ONLY_AR if robot_only else stage_proof.MISSING_AR
    raise HandoffError(text.format(step=step.name, items=names), 409,
                       stage_proof.PROOF_MISSING)
