"""The engine's side of "no stage done without proof" (renewal stages design §2.2).

Before the step engine starts a step of a later stage, or closes the case, hold() looks at
every finished stage before it. A stage whose proof is missing is not left behind: the
stage's last task goes back to a person (the licensing manager) with what is missing, and
the engine waits. The entry points already refuse a finish without proof
(stage_proof.require, result_problems); this is the net under them.

When every stage is proven and no step is left, archive() writes the archive record
(`case.archive` in audit_log: the proofs of every stage, ids only), which is stage 12's
own proof. Cases of v3/v4 (no stages) and cases an outcome ended pass through untouched.
"""
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import Case, Task, TemplateStep
from app.services import audit, stage_proof
from app.services.agent_steps import record_agent_step
from app.services.handoff import REVIEW_ROLES, hand_to_human
from app.timeutil import as_utc

GATE_TOOL = "stage_gate"
FINISHED: tuple[str, ...] = ("done", "skipped")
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


def archive(session: Session, case: Case, at: datetime) -> bool:
    """The archive record of a staged case whose stages are all proven (hold() passed).
    Written once; False for v3/v4 cases and cases an outcome ended. Flushes."""
    if not stage_proof.is_staged(case) or case.outcome is not None:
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
