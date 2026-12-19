"""The `in_renewal` status («قيد التجديد», owner 2026-12-17; docs/features/renewal-submit-first.md).

Only the system sets it: when the `submit_renewal` step of a renewal case ends, by the robot
(its run finished `done`) or by a person who closed the step by hand. The status the
license had is kept in `status_before_renewal`:

- the renewal case is cancelled (today: a new license supersedes the old one) → the license
  takes that status back (restore_status; every place that cancels a case calls it);
- the new license is downloaded → renewal.apply_new_expiry gives the same license its new
  expiry and makes it `active` (no new version), through renewed_status;
- a suspension or cancellation by the authority wins: a suspended or cancelled license never
  becomes in_renewal, and set_status replaces in_renewal like any other status.

Both changes are audited as the system's, with the case (and the run) as reference, in the
caller's transaction.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IN_RENEWAL, Asset, Case, RobotRun, Task
from app.services import audit
from app.templates import EXPIRING
from app.timeutil import as_utc

SUBMIT_STEP = "submit_renewal"
# The authority's statuses win over the renewal (status_plan: a running case does not
# change them either).
AUTHORITY_STATUSES: tuple[str, ...] = ("suspended", "cancelled")


def _last_run_id(session: Session, task: Task) -> int | None:
    return session.scalars(select(RobotRun.id).where(
        RobotRun.tenant_id == task.tenant_id, RobotRun.task_id == task.id,
        RobotRun.status == "done").order_by(RobotRun.id.desc())).first()


def mark_submitted(session: Session, task: Task, at: datetime,
                   run_id: int | None = None) -> bool:
    """The renewal's submission step ended: the license becomes in_renewal (once). False
    when nothing changed: another step, not a renewal, already in_renewal, a suspended or
    cancelled license, or an archived one. Flushes nothing; the caller commits."""
    case = task.case
    asset = case.asset
    if (task.step.key != SUBMIT_STEP or case.trigger != EXPIRING
            or asset.status == IN_RENEWAL or asset.status in AUTHORITY_STATUSES
            or not asset.is_current):
        return False
    run = run_id if run_id is not None else _last_run_id(session, task)
    before = {"status": asset.status}
    asset.status_before_renewal, asset.status = asset.status or "active", IN_RENEWAL
    audit.record(session, asset.tenant_id, audit.SYSTEM, "asset.in_renewal", "asset",
                 asset.id, before=before,
                 after={"status": IN_RENEWAL, "case_id": case.id, "run_id": run,
                        "task_id": task.id, "at": as_utc(at).isoformat()})
    return True


def restore_status(session: Session, case: Case, at: datetime) -> bool:
    """The renewal case ended without a new license (cancelled): the license takes back the
    status it had before in_renewal. False when it is not in_renewal (a suspension that won
    since, or a renewal that never reached the portal). The caller commits."""
    asset = case.asset
    if asset.status != IN_RENEWAL:
        return False
    back = asset.status_before_renewal or "active"
    asset.status, asset.status_before_renewal = back, None
    audit.record(session, asset.tenant_id, audit.SYSTEM, "asset.renewal_ended", "asset",
                 asset.id, before={"status": IN_RENEWAL},
                 after={"status": back, "case_id": case.id, "case_state": case.state,
                        "at": as_utc(at).isoformat()})
    return True


def renewed_status(asset: Asset) -> str:
    """The status a license takes when its renewal ends with a new expiry: `active`, unless
    the authority suspended or cancelled it meanwhile (the authority wins; the new date is
    still kept by the caller). The one place this rule lives. Clears the kept status."""
    asset.status_before_renewal = None
    return asset.status if asset.status in AUTHORITY_STATUSES else "active"


def leave_renewal(asset: Asset) -> None:
    """The license left in_renewal another way (a new expiry, the authority's status): the
    kept status is no longer needed."""
    asset.status_before_renewal = None
