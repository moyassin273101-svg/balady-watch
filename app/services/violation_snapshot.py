"""The snapshot robot's daily list of Balady violations (docs/rpa/SNAPSHOT_CONTRACT.md).

Each item is its own transaction. Faults are kept for review and never overwrite a trusted
value; a national ID in the license field or in a text is dropped (never stored or logged).
The tenant is the robot client's; nothing in the body names one.
"""
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Asset, RobotClient, Tenant, Violation, ViolationRun
from app.services import audit, violation_alerts, violation_cases
from app.services.masar_work import set_fields
from app.timeutil import riyadh_today, utc_now
from app.violation_rules import (
    FIELDS,
    FREE_TEXT,
    Checked,
    Invalid,
    check_item,
    dates_agree,
    has_national_id,
)

log = logging.getLogger(__name__)
ACTION = "balady_violations"
CONTRACT_VERSION = "1"
NOT_OBJECT_AR = "كل عنصر يجب أن يكون كائن JSON"
FAILED_AR = "تعذّر تسجيل هذه المخالفة؛ تُعاد في التشغيل التالي"


def _verdict(number: object, name: str, detail: str | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"violation_no": number if isinstance(number, str) else None,
                           "verdict": name}
    return {**out, "detail": detail} if detail else out


def _run(session: Session, tid: str, run_key: str, at: datetime) -> ViolationRun:
    """This run's row; created once (unique key), first_import when no run came before."""
    run = session.scalars(select(ViolationRun).where(ViolationRun.tenant_id == tid,
                                                     ViolationRun.run_key == run_key)).first()
    if run is not None:
        return run
    # The tenant row is locked: two first runs at once are taken in turn, so only one of
    # them is the first import.
    session.execute(select(Tenant.id).where(Tenant.id == tid).with_for_update())
    run = session.scalars(select(ViolationRun).where(ViolationRun.tenant_id == tid,
                                                     ViolationRun.run_key == run_key)).first()
    if run is not None:
        return run
    earlier = session.scalars(select(ViolationRun.id).where(
        ViolationRun.tenant_id == tid)).first()
    run = ViolationRun(tenant_id=tid, run_key=run_key, first_import=earlier is None,
                       created_at=at)
    try:
        with session.begin_nested():
            session.add(run)
    except IntegrityError:          # another page of the same run got there first
        return session.scalars(select(ViolationRun).where(
            ViolationRun.tenant_id == tid, ViolationRun.run_key == run_key)).one()
    session.commit()
    return run


def _replacement(session: Session, tid: str, number: str) -> Asset | None:
    """The current license that replaced the archived one with this number (a renewal may
    change the number while the portal still lists the old one); None when unclear."""
    ends: dict[Any, Any] = {}
    old: Any
    for old in session.scalars(select(Asset).where(
            Asset.tenant_id == tid, Asset.number == number, Asset.superseded_at.is_not(None))):
        seen: set[Any] = set()
        while old is not None and old.superseded_at is not None and old.id not in seen:
            seen.add(old.id)
            old = session.scalars(select(Asset).where(
                Asset.tenant_id == tid, Asset.id == old.superseded_by_id)).first()
        if old is not None and old.superseded_at is None:
            ends[old.id] = old
    return next(iter(ends.values())) if len(ends) == 1 else None


def _link(session: Session, tid: str, row: Violation) -> bool:
    """Link to the current license with the stored number, or to the one that replaced it
    (else unlink). True if changed."""
    asset = None
    if row.license_no:
        found = session.scalars(select(Asset).where(
            Asset.tenant_id == tid, Asset.number == row.license_no,
            Asset.superseded_at.is_(None)).limit(2)).all()
        asset = found[0] if len(found) == 1 else None    # several matches: no guess
        if not found:
            asset = _replacement(session, tid, str(row.license_no))
    new = (asset.id, asset.branch_id) if asset is not None else (None, None)
    if (row.asset_id, row.branch_id) == new:
        return False
    set_fields(row, asset_id=new[0], branch_id=new[1])
    return True


def _apply(row: Violation, checked: Checked) -> bool:
    """Write the trusted values; with a fault only empty fields are filled. True if changed."""
    def stored(name: str) -> Any:               # what the merge below would leave
        new, old = checked.values.get(name), getattr(row, name)
        return new if new is not None and (not checked.faults or old is None) else old
    if not dates_agree(stored("detected_on"), stored("objection_deadline")):
        checked.values.pop("detected_on", None)
        checked.values.pop("objection_deadline", None)
        checked.fault("dates_inconsistent")
    if checked.faults:          # shifted columns could put any number in the CR's place
        checked.values.pop("cr_number", None)
    before = {name: getattr(row, name) for name in FIELDS}
    for name in FREE_TEXT:      # stored before the platform looked for an ID in it
        if has_national_id(before[name]):
            setattr(row, name, None)
    flags = (row.needs_review, row.review_reason)
    for name, value in checked.values.items():
        if not checked.faults or getattr(row, name) is None:
            setattr(row, name, value)
    set_fields(row, needs_review=bool(checked.faults),
               review_reason=",".join(checked.faults)[:200] or None)
    return before != {name: getattr(row, name) for name in FIELDS} or flags != (
        row.needs_review, row.review_reason)


def _one(session: Session, tid: str, run: ViolationRun, item: dict[str, Any],
         today: date, at: datetime, actor: audit.Actor) -> dict[str, Any]:
    checked = check_item(item, today)
    row = session.scalars(select(Violation).where(
        Violation.tenant_id == tid, Violation.violation_no == checked.number)
        .with_for_update()).first()
    created = row is None
    if row is None:
        row = Violation(tenant_id=tid, violation_no=checked.number, first_seen_at=at)
        session.add(row)
    set_fields(row, last_seen_at=at)
    before = violation_alerts.money_state(row)
    changed = _apply(row, checked)
    changed = _link(session, tid, row) or changed
    session.flush()
    violation_alerts.after_item(session, row, created, bool(run.first_import), today, at,
                                before)
    if violation_alerts.money_state(row)[1] and not before[1]:      # it has become a repeat
        violation_cases.escalate_running(session, row, at)
    if checked.faults:
        out = _verdict(checked.number, "needs_review", ",".join(checked.faults))
    else:
        out = _verdict(checked.number, "created" if created else
                       "updated" if changed else "unchanged")
    if created or changed or checked.faults:       # the audit row commits with the change
        audit.record(session, tid, actor, "violation.snapshot", "violation", row.id,
                     after={"run_key": run.run_key, "verdict": out["verdict"]})
    return out


def ingest(session: Session, client: RobotClient, body: dict[str, Any],
           today: date | None = None, now: datetime | None = None) -> list[dict[str, Any]]:
    """One page of the day's list: one verdict per item, in order."""
    tid, at, day = str(client.tenant_id), now or utc_now(), today or riyadh_today()
    run = _run(session, tid, body["run_key"], at)
    actor = audit.Actor(f"robot_client:{client.key}")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in body["items"]:
        if not isinstance(item, dict):
            out.append(_verdict(None, "invalid", NOT_OBJECT_AR))
            continue
        number = item.get("violation_no")
        if isinstance(number, str) and number in seen:
            out.append(_verdict(number, "duplicate"))
            continue
        if isinstance(number, str):
            seen.add(number)
        try:
            result = _one(session, tid, run, item, day, at, actor)
            session.commit()        # the verdict is given only once it is stored
            out.append(result)
        except Invalid as e:
            session.rollback()
            out.append(_verdict(number, "invalid", str(e)))
        except Exception as e:      # one item's bug must not lose the page
            session.rollback()      # no traceback: DB errors can quote the item's values
            log.error("violation item failed (robot client %s): %s", client.key,
                      type(e).__name__)
            out.append(_verdict(number, "invalid", FAILED_AR))
    if run.first_import:
        violation_alerts.summary(session, run, at)
        session.commit()
    return out
