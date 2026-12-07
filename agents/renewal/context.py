"""What one check works on: the run's dependencies and the facts given to the model."""
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models import RobotRun, Task, case_ref
from app.services.agent_checks import task_runs


@dataclass
class CheckDeps:
    """Passed to every tool. The model never sees it and cannot change the task or the
    tenant: tools act on `task` only."""
    session: Session
    task: Task
    now: datetime
    today: date
    trace_id: str | None = None
    # What the tools did, read by the runner after the model answered.
    issues: list[str] | None = None            # check_dependencies result (None = not run)
    handoff_step_id: int | None = None         # create_human_task already handed it off
    notes: list[str] = field(default_factory=list)


def run_view(run: RobotRun | None) -> dict[str, Any] | None:
    if run is None:
        return None
    return {"id": run.id, "action": run.action, "status": run.status,
            "result": run.result_json, "error_code": run.error_code}


def task_context(deps: CheckDeps) -> str:
    """The user prompt: the step to verify and what is already known, as JSON."""
    task = deps.task
    asset = task.case.asset
    runs = task_runs(deps.session, task)
    facts = {
        "case": case_ref(task.case_id),
        "step": {"key": task.step.key, "name": task.step.name, "type": task.step.type,
                 "check_strategy": task.step.check_strategy,
                 "requires_evidence": bool(task.step.requires_evidence)},
        "task": {"attempts": task.attempts or 0, "note": task.note,
                 "evidence_file_id": task.evidence_file_id},
        "asset": {"kind": asset.kind, "days_left": asset.days_left(deps.today)},
        "latest_robot_run": run_view(runs[0] if runs else None),
        "robot_runs_so_far": len(runs),
    }
    return json.dumps(facts, ensure_ascii=False, default=str)
