"""Stages as the API shows them (docs/features/renewal-stages-design.md §2.1, §3).

A stage is a view over the steps of a staged template (v5), never a second engine: its
status comes from the states of its steps' tasks and from the stored proof
(app.services.stage_proof). Cases of v3/v4 have no stages: every function answers None.

| status            | from the steps                                                        |
| not_started       | no step of the stage has a task                                       |
| running           | a robot or the system works on it (or it is between two of its steps) |
| needs_human       | a task waits for a person                                             |
| blocked           | handed to a person who cannot give its proof (a robot-only reading),  |
|                   | or finished without proof (the engine hands it back on its next pass) |
| done_with_proof   | every step done and every proof stored                                |
| not_applicable    | display only: the case ended before the stage (closure decision)      |

People are shown by display name only, never by email address.
"""
from typing import Any

from sqlalchemy.orm import Session

from app.models import ACTIONABLE_TASK_STATES, ACTIVE_CASE_STATES, OPEN_TASK_STATES, Case, Task
from app.portals.registry import template_def
from app.services import stage_proof
from app.services.handoff import is_handoff
from app.services.stage_gate import FINISHED, stage_steps
from app.services.stage_proof import ROBOT_AR, SYSTEM_AR, Evidence, display_name
from app.templates import StageDef

PERSON_STEPS: tuple[str, ...] = ("human", "approval")


def _defs(case: Case) -> dict[int, StageDef]:
    """The stage names of the case's template version (code); a version the code no longer
    has falls back to numbered names."""
    definition = template_def(case.template.kind, int(case.template.version))
    known = {g.no: g for g in (definition.stages if definition else ())}
    return {no: known.get(no) or StageDef(no, f"stage_{no}", f"المرحلة {no}")
            for no in stage_steps(case)}


def stage_total(case: Case) -> int | None:
    """How many stages the case's template has (12; fewer for a template without Masar)."""
    return len(stage_steps(case)) or None


def _dead_end(task: Task, lacking: list[str] | None) -> bool:
    """Handed to a person, but its proof is a reading only the robot can give and it is
    not stored. `lacking`: the stage's missing proof kinds; None = not read (lists)."""
    kinds = [k for k in list(task.step.proof or ()) if k in stage_proof.ROBOT_ONLY_KINDS]
    return is_handoff(task) and any(lacking is None or k in lacking for k in kinds)


def _open_status(open_: list[Task], lacking: list[str] | None = None) -> str:
    if any(_dead_end(t, lacking) for t in open_):
        return "blocked"
    if any(t.state in ACTIONABLE_TASK_STATES for t in open_):
        return "needs_human"
    return "running"


def _status(case: Case, tasks: list[Task | None], lacking: list[str]) -> str:
    live = [t for t in tasks if t is not None]
    ended = case.outcome is not None                # a step's outcome ended the case
    if not live or all(t.state == "skipped" for t in live):
        return "not_applicable" if ended else "not_started"
    open_ = [t for t in live if t.state in OPEN_TASK_STATES]
    if open_:
        return _open_status(open_, lacking)
    if len(live) < len(tasks) or any(t.state not in FINISHED for t in live):
        return "running"                            # between two steps of the stage
    if not lacking:
        return "done_with_proof"
    waiting_archive = lacking == ["archive_record"] and case.state in ACTIVE_CASE_STATES
    return "running" if waiting_archive else "blocked"


def _done_by(task: Task | None, ev: Evidence) -> dict[str, Any] | None:
    """Who finished the stage's last step: a person, a robot or the system."""
    if task is None or task.state != "done":
        return None
    result: dict[str, Any] = dict(task.check_result or {})
    if task.step.type in PERSON_STEPS or result.get("decided_by") == "human":
        name = display_name(task.completer) or result.get("decided_by_name")
        return {"kind": "person", "name": name or SYSTEM_AR}
    run = next((r for r in ev.runs if r.task_id == task.id), None)
    if run is not None:
        name = run.definition.display_name_ar if run.definition else ROBOT_AR
        return {"kind": "robot", "name": name}
    return {"kind": "system", "name": SYSTEM_AR}


def _view(case: Case, definition: StageDef, display_no: int, tasks: list[Task | None],
          proof: list[dict[str, Any]], ev: Evidence) -> dict[str, Any]:
    live = [t for t in tasks if t is not None]
    status = _status(case, tasks, stage_proof.missing(proof))
    open_ = min((t for t in live if t.state in OPEN_TASK_STATES),
                key=lambda t: (t.step.seq, t.id), default=None)
    done = status == "done_with_proof"
    started = [t.assigned_at or t.created_at for t in live if t.state != "skipped"]
    finished = [t.completed_at for t in live if t.completed_at is not None]
    return {
        "no": definition.no, "display_no": display_no, "key": definition.key,
        "name_ar": definition.name, "status": status,
        "proof": [] if status == "not_applicable" else proof,
        "deadline_at": None,                         # the 5-day portal deadline: a later PR
        "started_at": min(started, default=None),
        "finished_at": max(finished, default=None) if done else None,
        "due_at": open_.due_at if open_ is not None else None,
        "assignee": display_name(open_.assignee) if open_ is not None else None,
        "done_by": _done_by(live[-1] if live else None, ev) if done else None,
    }


def stage_views(session: Session, case: Case, tasks: list[Task]) -> list[dict[str, Any]] | None:
    """CaseDetail.stages: every stage of a staged case in order, or None (v3/v4)."""
    by_stage = stage_steps(case)
    if not by_stage:
        return None
    ev, defs = stage_proof.load(session, case, tasks), _defs(case)
    out = []
    for display_no, (no, steps) in enumerate(by_stage.items(), start=1):
        proof = [i for s in steps for i in stage_proof.step_items(ev, s)]
        out.append(_view(case, defs[no], display_no, [ev.latest.get(int(s.id)) for s in steps],
                         proof, ev))
    return out


def current_stage(case: Case, open_tasks: list[Task]) -> dict[str, Any] | None:
    """The stage of the case's first open step, from its open tasks alone (lists and the
    case header: no proof is read). None for v3/v4, a closed case, or an open step outside
    the stages (the closure decision)."""
    by_stage = stage_steps(case)
    live = [t for t in open_tasks if t.state in OPEN_TASK_STATES]
    if not by_stage or not live or case.state not in ACTIVE_CASE_STATES:
        return None
    first = min(live, key=lambda t: (t.step.seq, t.id))
    if first.step.stage is None:
        return None
    no = int(first.step.stage)
    definition = _defs(case)[no]
    mine = [t for t in live if t.step.stage == no]
    return {"no": no, "display_no": list(by_stage).index(no) + 1, "key": definition.key,
            "name_ar": definition.name, "status": _open_status(mine)}


def detail_brief(brief: dict[str, Any] | None,
                 views: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """The case header's stage with the status of the full view (which read the proof)."""
    view = next((v for v in views or () if brief and v["no"] == brief["no"]), None)
    return {**brief, "status": view["status"]} if brief and view else brief
