"""Cases about a municipal violation (owner, 2026-12-31; docs/features/violations.md).

A PERSON opens one from the violation or its alert: `unpaid_fine` (the accountant pays and
attaches the receipt) or `objection` (the licensing manager objects before the violation's
deadline and attaches the proof). Nothing here runs by itself. The case opens on the
violation's license, which gives it its branch, so an unlinked violation gets none.

A violation repeated REPEAT_FROM times or more is escalated: its case's task turns red, so
the licensing manager may finish it too, and they are told by email, when the case opens or
when a later snapshot raises the count.

Rows are typed Any: the models' columns are untyped for mypy (scripts/mypy_baseline.json).
"""
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import ACTIVE_CASE_STATES, Alert, Asset, Case, Task, Violation, case_ref
from app.portals.registry import templates_for
from app.services import audit, case_triggers, engine, notify
from app.services.access import Principal
from app.services.agent_steps import record_agent_step
from app.services.events import emit
from app.services.handoff import set_case_state, touch
from app.services.templates import ensure_template
from app.templates import OBJECTION, TRIGGER_LABELS_AR, UNPAID_FINE, VIOLATION_TRIGGERS
from app.timeutil import riyadh_date, riyadh_day_bounds, utc_now
from app.violation_rules import objection_open, repeated, unpaid_fine

NOT_FOUND = "هذه المخالفة غير موجودة"
NOT_LINKED = "المخالفة غير مربوطة برخصة حالية؛ لا يمكن فتح حالة لها"
NOT_NOW = {UNPAID_FINE: "لا توجد غرامة غير مسددة على هذه المخالفة",
           OBJECTION: "لا يمكن الاعتراض على هذه المخالفة: ليست مفتوحة، أو لا يوجد موعد "
                      "للاعتراض، أو انتهى موعده"}
DISABLED = "فتح هذا النوع من الحالات غير مفعَّل"
RUNNING = "توجد حالة جارية من هذا النوع لهذه المخالفة"
RUNNING_CODE = "violation_case_running"
REPEAT_AR = "صُعِّدت المهمة إلى مدير التراخيص: المخالفة مكررة (عدد مرات التكرار: {count})"
# The cases an alert's button offers, by the alert's topic.
TOPIC_TRIGGERS: dict[str, tuple[str, ...]] = {
    "unpaid_fine": (UNPAID_FINE,), "deadline": (OBJECTION,), "repeat": VIOLATION_TRIGGERS}


class ViolationCaseError(Exception):
    def __init__(self, message: str, status: int = 409, code: str | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def applies(row: Any, trigger: str, today: date) -> bool:
    """The violation is in this situation, by the values stored (only trusted ones are). A
    row that needs review may still get its case: a person decides, not the platform."""
    if trigger == UNPAID_FINE:
        return unpaid_fine(row.invoice_status, row.fine_amount)
    return objection_open(row.status, row.objection_deadline, today)


def _may_open(principal: Principal, branch_id: int | None) -> bool:
    return (principal.can("assets", "read", branch_id)
            and principal.can("violation_cases", "open", branch_id))


def _running(session: Session, tid: str, ids: Sequence[int]) -> dict[Any, Any]:
    return {(c.violation_id, c.trigger): c for c in session.scalars(select(Case).where(
        Case.tenant_id == tid, Case.violation_id.in_(ids),
        Case.state.in_(ACTIVE_CASE_STATES)).options(joinedload(Case.asset)))} if ids else {}


def open_case(session: Session, principal: Principal, violation_id: int, trigger: str,
              today: date | None = None, now: datetime | None = None) -> Any:
    """Open the case of this situation for the violation and give its first task to the
    template's role on the branch. 404 outside the branches the caller may open cases on, 409
    when the case does not apply or already runs. Audited (`case.open`). Commits."""
    at, tid = now or utc_now(), principal.tenant_id
    row: Any = session.scalars(select(Violation).where(
        Violation.tenant_id == tid, Violation.id == violation_id).with_for_update()).first()
    if row is None or not _may_open(principal, row.branch_id):
        raise ViolationCaseError(NOT_FOUND, 404)
    asset: Any = session.scalars(select(Asset).where(
        Asset.tenant_id == tid, Asset.id == row.asset_id,
        Asset.superseded_at.is_(None))).first() if row.asset_id is not None else None
    if asset is None:
        raise ViolationCaseError(NOT_LINKED)
    if asset.branch_id != row.branch_id:    # the license moved since the last snapshot
        if not _may_open(principal, asset.branch_id):
            raise ViolationCaseError(NOT_FOUND, 404)
        row.branch_id = asset.branch_id
    if not applies(row, trigger, today or riyadh_date(at)):
        raise ViolationCaseError(NOT_NOW[trigger])
    link = case_triggers.active_link(session, tid, asset.kind, trigger)
    if link is None:
        raise ViolationCaseError(DISABLED)
    if (row.id, trigger) in _running(session, tid, [row.id]):
        raise ViolationCaseError(RUNNING, code=RUNNING_CODE)
    template = ensure_template(session, link[0], tid)
    case: Any = Case(tenant_id=tid, asset_id=asset.id, violation_id=row.id, template_id=template.id,
                trigger=trigger, state="open", opened_at=at)
    try:
        with session.begin_nested():
            session.add(case)
            session.flush()
    except IntegrityError:      # a parallel click opened it first (partial unique index)
        if (row.id, trigger) in _running(session, tid, [row.id]):
            raise ViolationCaseError(RUNNING, code=RUNNING_CODE) from None
        raise
    emit(session, tid, case.id, "case")
    audit.record(session, tid, audit.Actor(principal.email, principal.user_id), "case.open",
                 "case", case.id,
                 after={"asset_id": asset.id, "asset_kind": asset.kind, "template": template.kind,
                        "state": "open", "trigger": trigger, "violation_id": row.id,
                        "repeat_count": row.repeat_count})
    _start(session, case, row, at)
    session.commit()
    return case


def _start(session: Session, case: Any, row: Any, at: datetime) -> None:
    task: Any = engine.start_task(session, case, min(case.template.steps, key=lambda s: s.seq), at)
    if case.trigger == OBJECTION:       # never due after the authority's own deadline
        _start_of_day, end = riyadh_day_bounds(row.objection_deadline)
        last = end - timedelta(seconds=1)
        task.due_at = min(task.due_at, last) if task.due_at is not None else last
        session.flush()
    if repeated(row.repeat_count):
        _escalate(session, task, row, at)


def _escalate(session: Session, task: Any, row: Any, at: datetime) -> None:
    """The task turns red but stays with its assignee; the licensing manager is told, and may
    finish it (tasks:complete_escalated). Flushes."""
    task.state = "escalated"
    set_case_state(session, task.case, "escalated")
    touch(session, task)
    manager = notify.escalation_target(session, task)
    if manager is not None and manager.id != task.assignee_id:
        notify.queue(session, task, "escalated", [manager], at)
    record_agent_step(session, task.tenant_id, task.case_id, tool=engine.ENGINE_TOOL,
                      summary_ar=REPEAT_AR.format(count=row.repeat_count), decision="info",
                      confidence=1.0, task_id=task.id, at=at, commit=False)


def escalate_running(session: Session, row: Any, at: datetime) -> None:
    """A snapshot says the violation is a repeat now: its running cases are escalated once."""
    fresh = {"populate_existing": True}
    for found in _running(session, str(row.tenant_id), [row.id]).values():
        # Locked and read again: a task a person is finishing right now is not reopened.
        case = session.scalars(select(Case).where(Case.id == found.id).with_for_update()
                               .execution_options(**fresh)).one()
        session.scalars(select(Task).where(Task.case_id == case.id).with_for_update()
                        .execution_options(**fresh)).all()
        if case.state not in ACTIVE_CASE_STATES:
            continue
        task: Any = engine.current_task(session, case)
        if task is not None and task.state in ("assigned", "rejected"):
            _escalate(session, task, row, at)


def actions(session: Session, principal: Principal, rows: Sequence[Any],
            today: date | None = None) -> dict[Any, list[dict[str, Any]]]:
    """{violation id: the case buttons to show}: a situation the violation is in and the
    caller may open, or whose case already runs (then `running_case_id`, no button). The
    opening itself checks everything again."""
    tid, day = principal.tenant_id, today or riyadh_date(utc_now())
    running = _running(session, tid, [r.id for r in rows])
    linked: Sequence[Any] = session.scalars(select(Asset).where(
        Asset.tenant_id == tid, Asset.superseded_at.is_(None),
        Asset.id.in_({r.asset_id for r in rows if r.asset_id is not None}))).all()
    assets = {asset.id: asset for asset in linked}
    enabled = {(kind, t): bool(templates_for(kind, t)) and case_triggers.active_link(
        session, tid, kind, t, create=False) is not None
        for kind in {asset.kind for asset in linked} for t in VIOLATION_TRIGGERS}
    out: dict[Any, list[dict[str, Any]]] = {}
    for r in rows:
        out[r.id], asset = [], assets.get(r.asset_id)
        for t in VIOLATION_TRIGGERS:
            case = running.get((r.id, t))
            if case is not None and not principal.can("cases", "read",
                                                      case.asset.branch_id):
                continue
            can_open = (case is None and asset is not None and enabled[(asset.kind, t)]
                        and applies(r, t, day) and _may_open(principal, r.branch_id)
                        and _may_open(principal, asset.branch_id))
            if case is not None or can_open:
                out[r.id].append({"trigger": t, "label_ar": TRIGGER_LABELS_AR[t],
                                  "can_open": can_open,
                                  "running_case_id": case.id if case is not None else None,
                                  "running_case_ref": case_ref(case.id) if case else None})
    return out


def list_alerts(session: Session, principal: Principal, topic: str | None, limit: int,
                offset: int, today: date | None = None) -> tuple[list[dict[str, Any]], int]:
    """(page, total) of the violation alerts in the caller's scope, newest first, each with
    the case buttons of its topic. An unlinked violation's alerts: global scope only."""
    tid, scope = principal.tenant_id, principal.branch_scope("assets", "read")
    q = (select(Alert, Violation).join(Violation, Alert.violation_id == Violation.id)
         .where(Alert.tenant_id == tid, Violation.tenant_id == tid, Alert.kind == "violation"))
    if scope is not None:
        q = q.where(Violation.branch_id.in_(scope))
    if topic is not None:
        q = q.where(Alert.topic == topic)
    total = session.scalar(select(func.count()).select_from(
        q.with_only_columns(Alert.id).subquery())) or 0
    page = session.execute(q.order_by(Alert.created_at.desc(), Alert.id.desc())
                           .limit(limit).offset(offset)).all()
    offered = actions(session, principal, list({v.id: v for _a, v in page}.values()), today)
    return [{"id": a.id, "topic": a.topic, "level": a.level, "message": a.message,
             "created_at": a.created_at, "violation_id": v.id, "violation_no": v.violation_no,
             "asset_id": v.asset_id, "branch_id": v.branch_id,
             "case_actions": [x for x in offered[v.id]
                              if x["trigger"] in TOPIC_TRIGGERS.get(str(a.topic), ())]}
            for a, v in page], total
