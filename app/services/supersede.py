"""License versions (docs/features/license-intake.md): a new license of the same branch and
kind archives the old one. Nothing is deleted: the old row keeps its data and its files and
points at the row that replaced it (`superseded_by_id`, `superseded_at`).

The old license's running renewal case (at most one) is never left on an archived asset:
- the new license expires LATER than the old one: the renewal happened outside the
  platform, so the case is closed (`case.close`, reason `superseded`);
- otherwise (a correction, or an older certificate) the platform cannot know what the case
  should become, so the caller must say: `transfer` (the case continues on the new
  license) or `cancel`. Without an answer nothing is saved (SupersedeError, 409).
A running case about a violation (pay the fine, object) goes on: it moves to the new
license with the violation, whatever the expiry.
A robot working on the case right now blocks all three: wait for it to finish. Who may do
this is the caller's concern: app/services/intake.py asks for assets:update on the branch.
"""
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    ACTIVE_CASE_STATES,
    ACTIVE_RUN_STATUSES,
    OPEN_TASK_STATES,
    VERSIONED_EXCEPT,
    Asset,
    Branch,
    Case,
    RobotRun,
    Violation,
)
from app.services import audit, expiry_missing, renewal_status
from app.services.events import emit
from app.templates import EXPIRING

CASE_ACTIONS: tuple[str, ...] = ("transfer", "cancel")
DECISION_NEEDED = "case_decision_required"


class SupersedeError(Exception):
    """The new license cannot replace the old one as asked. Arabic message; `code` is
    DECISION_NEEDED when the caller must choose what happens to the running case."""

    def __init__(self, message: str, code: str | None = None, status: int = 409) -> None:
        super().__init__(message)
        self.message, self.code, self.status = message, code, status


@dataclass(frozen=True)
class Plan:
    """What saving a license of this branch, kind and expiry would archive."""
    assets: list[Asset]              # current versions that would be superseded
    case: Case | None                # the running case among them, if any
    case_rule: str | None            # "close" (new expiry is later) or "ask"

    @property
    def asset(self) -> Asset | None:
        return self.assets[-1] if self.assets else None


def lock_branch(session: Session, tenant_id: str, branch_id: int) -> None:
    """Serialize intake per branch (two saves at once must not leave two current rows)."""
    session.execute(select(Branch.id).where(Branch.tenant_id == tenant_id,
                                            Branch.id == branch_id).with_for_update())


def current_versions(session: Session, tenant_id: str, branch_id: int, kind: str,
                     exclude_id: int | None = None, picked_id: int | None = None) -> list[Asset]:
    """The branch's current (not archived) licenses of the kind that a new one replaces,
    oldest expiry first. More than one only in data that predates versions. For a kind in
    VERSIONED_EXCEPT ("other"): only the document the user picked (`picked_id`, which must
    be a current one of this tenant, branch and kind), or none."""
    q = select(Asset).where(Asset.tenant_id == tenant_id, Asset.branch_id == branch_id,
                            Asset.kind == kind, Asset.superseded_at.is_(None))
    if kind in VERSIONED_EXCEPT:
        if picked_id is None:
            return []
        q = q.where(Asset.id == picked_id)
    if exclude_id is not None:
        q = q.where(Asset.id != exclude_id)
    return list(session.scalars(q.order_by(Asset.expiry_date, Asset.id)))


def running_case(session: Session, tenant_id: str, asset_ids: list[int]) -> Case | None:
    if not asset_ids:
        return None
    return session.scalars(select(Case).where(
        Case.tenant_id == tenant_id, Case.asset_id.in_(asset_ids),
        Case.trigger == EXPIRING, Case.state.in_(ACTIVE_CASE_STATES))
        .order_by(Case.id)).first()


def plan(session: Session, tenant_id: str, branch_id: int, kind: str, expiry: date | None,
         exclude_id: int | None = None, picked_id: int | None = None) -> Plan:
    olds = current_versions(session, tenant_id, branch_id, kind, exclude_id, picked_id)
    case = running_case(session, tenant_id, [a.id for a in olds])
    rule = None
    if case is not None:
        old = next(a for a in olds if a.id == case.asset_id)
        rule = "close" if expiry is not None and expiry > old.expiry_date else "ask"
    return Plan(olds, case, rule)


def _robot_busy(session: Session, case: Case) -> bool:
    return session.scalars(select(RobotRun.id).where(
        RobotRun.tenant_id == case.tenant_id, RobotRun.case_id == case.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES))).first() is not None


def _end_case(session: Session, case: Case, state: str, new: Asset, actor: audit.Actor,
              at: datetime) -> None:
    before = {"state": case.state}
    for task in case.tasks:
        if task.state in OPEN_TASK_STATES:
            task.state, task.completed_at = "cancelled", at
            session.flush()
            emit(session, case.tenant_id, case.id, "task", {"task_id": task.id})
    case.state, case.closed_at = state, at
    # The renewal ends without renewing this license: it leaves in_renewal for the status it
    # had (it is archived by the new one right after).
    renewal_status.restore_status(session, case, at)
    audit.record(session, case.tenant_id, actor,
                 "case.close" if state == "closed" else "case.cancel", "case", case.id,
                 before=before, after={"state": state, "reason": "superseded",
                                       "asset_id": case.asset_id, "superseded_by": new.id})
    emit(session, case.tenant_id, case.id, "case")


def _settle_case(session: Session, case: Case, rule: str, new: Asset,
                 case_action: str | None, actor: audit.Actor, at: datetime) -> str:
    """Apply the rule of the module docstring to the running case. Returns what was done."""
    if _robot_busy(session, case):
        raise SupersedeError("يعمل الروبوت الآن على حالة تجديد هذا الترخيص؛ أعد المحاولة بعد "
                             "انتهائه.",
                             "case_robot_busy")
    if rule == "close":
        _end_case(session, case, "closed", new, actor, at)
        return "closed"
    if case_action not in CASE_ACTIONS:
        raise SupersedeError(
            "لهذا الترخيص حالة تجديد مفتوحة، وتاريخ انتهاء الترخيص الجديد ليس أحدث من "
            "الحالي؛ حدِّد ما يحدث للحالة: نقلها إلى الترخيص الجديد أو إلغاؤها.",
            DECISION_NEEDED)
    if case_action == "cancel":
        _end_case(session, case, "cancelled", new, actor, at)
        return "cancelled"
    before = {"asset_id": case.asset_id}
    renewal_status.restore_status(session, case, at)      # the old license leaves the case
    case.asset_id = new.id
    audit.record(session, case.tenant_id, actor, "case.transfer", "case", case.id,
                 before=before, after={"asset_id": new.id, "reason": "superseded"})
    emit(session, case.tenant_id, case.id, "case")
    return "transferred"


NOT_ALLOWED = ("للترخيص الحالي حالة تجديد مفتوحة، وحفظ ترخيص جديد يغلقها أو ينقلها؛ "
               "هذا الإجراء لمدير التراخيص.")


OTHER_CASE = ("للترخيص الحالي حالة رفع إيقاف أو إعادة إصدار مفتوحة؛ أنهِ هذه الحالة أولًا ثم "
              "احفظ الترخيص الجديد.")


def _check_cases(session: Session, tenant_id: str, found: Plan, may_settle: bool) -> None:
    """Decided on the plan that is applied, not on an earlier read: the caller may end a
    case only with `may_settle`, and several running cases (data that predates versions)
    are never settled by guessing. A running case of another situation (lifting a
    suspension, reissuing) is never settled here: it is finished first."""
    other = session.scalars(select(Case.id).where(
        Case.tenant_id == tenant_id, Case.asset_id.in_([a.id for a in found.assets]),
        Case.trigger != EXPIRING, Case.violation_id.is_(None), Case.state.in_(ACTIVE_CASE_STATES))).first() \
        if found.assets else None
    if other is not None:
        raise SupersedeError(OTHER_CASE, "other_case_running")
    if found.case is None:
        return
    if not may_settle:
        raise SupersedeError(NOT_ALLOWED, status=403)
    running = session.scalars(select(Case.id).where(
        Case.tenant_id == found.case.tenant_id, Case.asset_id.in_([a.id for a in found.assets]),
        Case.trigger == EXPIRING, Case.state.in_(ACTIVE_CASE_STATES))).all()
    if len(running) > 1:
        raise SupersedeError("للتراخيص الحالية من هذا النوع أكثر من حالة تجديد مفتوحة؛ أغلق "
                             "الحالات الزائدة أولًا.",
                             "several_running_cases")


def _move_violations(session: Session, olds: list[Asset], new: Asset, actor: audit.Actor
                     ) -> None:
    """The violations of the archived licenses, and their running cases, follow the new one."""
    ids = [a.id for a in olds]
    # Locked first: a case being opened on one of them commits before its cases are read.
    session.scalars(select(Violation.id).where(
        Violation.tenant_id == new.tenant_id, Violation.asset_id.in_(ids))
        .order_by(Violation.id).with_for_update()).all()
    for case in session.scalars(select(Case).where(
            Case.tenant_id == new.tenant_id, Case.asset_id.in_(ids),
            Case.violation_id.is_not(None), Case.state.in_(ACTIVE_CASE_STATES))).all():
        before = {"asset_id": case.asset_id}
        case.asset_id = new.id
        audit.record(session, case.tenant_id, actor, "case.transfer", "case", case.id,
                     before=before, after={"asset_id": new.id, "reason": "superseded"})
        emit(session, case.tenant_id, case.id, "case")
    session.execute(update(Violation).where(
        Violation.tenant_id == new.tenant_id, Violation.asset_id.in_(ids)).values(
        asset_id=new.id))


def supersede(session: Session, new: Asset, actor: audit.Actor, at: datetime,
              case_action: str | None = None, may_settle: bool = True,
              picked_id: int | None = None) -> list[Asset]:
    """Archive the branch's other current licenses of `new`'s kind, in the caller's
    transaction (flushes; the caller commits). `new` must already be flushed. Returns the
    archived rows. Audited: `asset.supersede` per archived row, and the case's row."""
    found = plan(session, new.tenant_id, new.branch_id, new.kind, new.expiry_date, new.id,
                 picked_id)
    _check_cases(session, new.tenant_id, found, may_settle)
    done, case_asset = None, found.case.asset_id if found.case is not None else None
    if found.case is not None:
        done = _settle_case(session, found.case, found.case_rule or "ask", new, case_action,
                            actor, at)
    if found.assets:
        _move_violations(session, found.assets, new, actor)
    for old in found.assets:
        old.superseded_by_id, old.superseded_at = new.id, at
        expiry_missing.clear(session, old, at, "superseded")   # the new license has its date
        case_note = ({"case_id": found.case.id, "case": done}
                     if found.case is not None and old.id == case_asset else {})
        audit.record(session, new.tenant_id, actor, "asset.supersede", "asset", old.id,
                     before={"superseded_by_id": None, "status": old.status,
                             "expiry_date": old.expiry_date.isoformat()},
                     after={"superseded_by_id": new.id,
                            "new_expiry_date": new.expiry_date.isoformat(), **case_note})
    session.flush()
    return found.assets
