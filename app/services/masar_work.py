"""Batch robots' work call (renewal v4 design §c, §j.2): a daily Masar robot claims the
open tasks of its action for a lease and gets one item per task, with the agreed fields
only. The tenant is always the robot client's.

- `masar_open_request`: pending tasks of the step its robot serves, with no Masar request.
- `masar_read_reply`: pending tasks of the reply step whose case has an `opened` request.
- A lease (`RPA_BATCH_CLAIM_HOURS`, default 4) hides an item from other calls. The same
  `request_key` from the same client and action, within the lease, returns the same claim
  and counts no attempt. On Postgres the candidate rows are locked (FOR UPDATE SKIP
  LOCKED), so two work calls at the same moment never claim the same task.
- `masar_open_request` only: a lease that ended without a result counts one attempt; at
  MAX_ATTEMPTS the task goes to the licensing manager.
"""
import os
import secrets
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_CASE_STATES,
    Asset,
    Case,
    MasarRequest,
    PortalAccount,
    RobotClient,
    RobotDefinition,
    Task,
    TemplateStep,
)
from app.services.handoff import hand_to_human
from app.timeutil import utc_now

OPEN, READ = "masar_open_request", "masar_read_reply"
MASAR_CONTRACT_VERSION = "1"
MAX_ATTEMPTS = 3
MAX_LIMIT = 200
WAITING = ("pending",)
CIVIL_DEFENSE = "civil_defense"
GAVE_UP_AR = ("لم يُبلّغ روبوت مسار عن نتيجة هذه المهمة بعد {n} محاولات؛ "
              "المهمة تحتاج إلى متابعة يدوية")


def set_fields(row: object, **values: object) -> None:
    """Write ORM columns (the models' Columns are untyped for mypy: scripts/typecheck.py)."""
    for name, value in values.items():
        setattr(row, name, value)


def claim_hours() -> float:
    return float(os.getenv("RPA_BATCH_CLAIM_HOURS") or 4)


def step_keys(session: Session, tenant_id: str, action: str) -> set[str]:
    """The steps a batch robot of this action serves, active or not: a step stays a Masar
    step while an admin has its robot off (its task still waits, or waits for a person)."""
    return set(session.scalars(select(RobotDefinition.step_key).where(
        RobotDefinition.tenant_id == tenant_id, RobotDefinition.action == action,
        RobotDefinition.mode == "batch")))


def definitions(session: Session, tenant_id: str, action: str) -> dict[str, RobotDefinition]:
    """{step key: the active batch robot of this action}, only where its account exists."""
    accounts: set[str] = set(session.scalars(select(PortalAccount.key).where(
        PortalAccount.tenant_id == tenant_id)))
    rows = session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tenant_id, RobotDefinition.action == action,
        RobotDefinition.mode == "batch", RobotDefinition.is_active.is_(True)))
    return {d.step_key: d for d in rows if d.account_key in accounts}


def _candidates(session: Session, tid: str, action: str, step_keys: list[str],
                at: datetime, limit: int) -> list[Task]:
    q = (select(Task).join(TemplateStep, Task.step_id == TemplateStep.id)
         .join(Case, Task.case_id == Case.id)
         .where(Task.tenant_id == tid, Task.state.in_(WAITING),
                TemplateStep.key.in_(step_keys), Case.state.in_(ACTIVE_CASE_STATES),
                or_(Task.batch_claimed_until.is_(None), cast(Any, Task.batch_claimed_until) <= at)))
    opened = select(MasarRequest.case_id).where(MasarRequest.tenant_id == tid,
                                                MasarRequest.state == "opened")
    if action == OPEN:
        q = q.where(Task.case_id.not_in(select(MasarRequest.case_id).where(
            MasarRequest.tenant_id == tid)))
    else:
        q = q.where(Task.case_id.in_(opened))
    # SQLite ignores FOR UPDATE; Postgres skips the rows another work call has locked.
    q = q.order_by(Task.id).limit(limit).with_for_update(skip_locked=True, of=Task)
    return list(session.scalars(q))


def _lapsed(session: Session, task: Task, at: datetime) -> bool:
    """A lease that ended without a result: one attempt. True when the task gave up."""
    if task.batch_claim_id is None:
        return False
    attempts = cast(int, task.batch_attempts or 0) + 1
    set_fields(task, batch_attempts=attempts, batch_claim_id=None, batch_claimed_until=None,
               batch_request_key=None, batch_client_id=None)
    if attempts < MAX_ATTEMPTS:
        return False
    hand_to_human(session, task, GAVE_UP_AR.format(n=attempts), 1.0, at)
    return True


def _held(session: Session, client: RobotClient, key: str, step_keys: list[str],
          at: datetime) -> list[Task]:
    """This client's live claim for this key on this action's steps (never another's)."""
    return list(session.scalars(select(Task).join(TemplateStep, Task.step_id == TemplateStep.id)
                                .where(Task.tenant_id == client.tenant_id,
                                       Task.batch_client_id == client.id,
                                       Task.batch_request_key == key,
                                       TemplateStep.key.in_(step_keys),
                                       cast(Any, Task.batch_claimed_until) > at)
                                .order_by(Task.id)))


def claim(session: Session, client: RobotClient, action: str, limit: int,
          request_key: str | None, now: datetime | None = None) -> dict[str, Any]:
    """Claim up to `limit` items for the lease. Commits."""
    at, tid = now or utc_now(), str(client.tenant_id)
    defs = definitions(session, tid, action)
    if request_key and defs:
        held = _held(session, client, request_key, list(defs), at)
        if held:
            return _answer(session, held, action)
    tasks: list[Task] = []
    claim_id = "c_" + secrets.token_urlsafe(18)
    until = at + timedelta(hours=claim_hours())
    while defs and len(tasks) < limit:
        batch = _candidates(session, tid, action, list(defs), at, limit - len(tasks))
        if not batch:
            break
        tasks += _take(session, batch, action, claim_id, until, request_key, client, at)
    session.commit()
    return _answer(session, tasks, action)


def _take(session: Session, batch: list[Task], action: str, claim_id: str, until: datetime,
          request_key: str | None, client: RobotClient, at: datetime) -> list[Task]:
    """Lease the batch; a task that gave up (escalated, so never fetched again) is left."""
    taken = []
    for task in batch:
        if action == OPEN and _lapsed(session, task, at):
            continue
        set_fields(task, batch_claim_id=claim_id, batch_claimed_until=until,
                   batch_request_key=request_key, batch_client_id=client.id)
        taken.append(task)
    session.flush()
    return taken


def _answer(session: Session, tasks: list[Task], action: str) -> dict[str, Any]:
    first = tasks[0] if tasks else None
    return {"claim_id": first.batch_claim_id if first else None,
            "claimed_until": first.batch_claimed_until if first else None,
            "contract_version": MASAR_CONTRACT_VERSION,
            "items": [item(session, t) for t in tasks]}


def _civil_defense_no(session: Session, task: Task) -> str | None:
    asset = session.scalars(select(Asset).where(
        Asset.tenant_id == task.tenant_id, Asset.branch_id == task.case.asset.branch_id,
        Asset.kind == CIVIL_DEFENSE, Asset.superseded_by_id.is_(None))
        .order_by(Asset.expiry_date.desc())).first()
    return asset.number if asset is not None else None


def item(session: Session, task: Task) -> dict[str, Any]:
    """The agreed fields (§j.2) and the protocol fields, nothing else."""
    asset = task.case.asset
    branch = asset.branch
    request = session.scalars(select(MasarRequest).where(
        MasarRequest.tenant_id == task.tenant_id, MasarRequest.case_id == task.case_id)).first()
    return {"work_id": task.id, "branch_name": branch.name, "branch_code": branch.code,
            "license_number": asset.number,
            "civil_defense_permit_no": _civil_defense_no(session, task),
            "expiry_date": asset.expiry_date, "masar_branch_name": branch.masar_branch_name,
            "masar_request_no": request.request_no if request is not None else None,
            "attempt": (task.batch_attempts or 0) + 1}
