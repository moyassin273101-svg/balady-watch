"""Opening cases for the license situations (app.templates.TRIGGERS): a license inside
the renewal window (DESIGN §2), or one the authority suspended or cancelled. Which template
and robot run, and whether a case opens at all, is the admin's link (case_triggers). Each
opened case is written to audit_log (`case.open`) under whoever caused it. A case about a
violation is never opened here: a person opens it (violation_cases)."""
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Branch, Case, Task, WorkflowTemplate
from app.services import audit, case_triggers
from app.services.audit import Actor
from app.services.events import emit
from app.services.status_plan import STATUS_TRIGGERS, plan_for_status
from app.services.templates import ensure_template
from app.templates import EXPIRING, RENEWAL_WINDOW_DAYS, VIOLATION_TRIGGERS
from app.tenancy import current_tenant
from app.timeutil import riyadh_today, utc_now


def has_running_case(session: Session, tenant_id: str, asset_id: int,
                     trigger: str | None = None) -> bool:
    """A running case of the asset (of one situation, or of any)."""
    q = session.query(Case.id).filter(
        Case.tenant_id == tenant_id, Case.asset_id == asset_id,
        Case.state.in_(ACTIVE_CASE_STATES))
    if trigger is not None:
        q = q.filter(Case.trigger == trigger)
    return q.first() is not None


def open_case(session: Session, tenant_id: str, template: WorkflowTemplate,
              asset: Asset, now: datetime | None = None, actor: Actor = audit.SYSTEM,
              trigger: str = EXPIRING, robot_definition_id: int | None = None) -> Case | None:
    """Open a case for the asset at the template's first step (task `pending`, opened at
    `now` or the clock), or None when the asset already has a running case of this situation
    (a parallel check opened it first and won on the partial unique index). The case keeps
    its situation and the linked robot. Other integrity errors re-raise."""
    first = min(template.steps, key=lambda s: s.seq)
    new = Case(tenant_id=tenant_id, asset_id=asset.id, template_id=template.id, state="open",
               opened_at=now or utc_now(), trigger=trigger,
               robot_definition_id=robot_definition_id)
    try:
        with session.begin_nested():
            session.add(new)
            session.flush()
            session.add(Task(tenant_id=tenant_id, case_id=new.id, step_id=first.id,
                             state="pending"))
            session.flush()
            emit(session, tenant_id, new.id, "case")
            audit.record(session, tenant_id, actor, "case.open", "case", new.id,
                         after={"asset_id": asset.id, "asset_kind": asset.kind,
                                "template": template.kind, "state": new.state,
                                "trigger": trigger,
                                "robot_definition_id": robot_definition_id,
                                "expiry_date": asset.expiry_date.isoformat()})
    except IntegrityError:
        if has_running_case(session, tenant_id, asset.id, trigger):
            return None
        raise
    return new


def _situation(trigger: str, day: date) -> tuple[Any, ...]:
    """The filter of the current assets that are in this situation on `day`."""
    if trigger == EXPIRING:
        return (Asset.status != "cancelled",
                Asset.expiry_date <= day + timedelta(days=RENEWAL_WINDOW_DAYS))
    return (Asset.status == next(s for s, t in STATUS_TRIGGERS.items() if t == trigger),)


def open_for_status(session: Session, asset: Asset, now: datetime | None = None,
                    actor: Actor = audit.SYSTEM) -> Case | None:
    """The case of a license that has just become suspended or cancelled, when the admin's
    link for its kind is enabled; otherwise None (the alert alone). It carries out
    status_plan.plan_for_status, the plan the status preview shows. Flushes."""
    plan = plan_for_status(session, asset, asset.status)
    if not plan.opens_case or plan.definition is None or plan.trigger is None:
        return None
    template = ensure_template(session, plan.definition, asset.tenant_id)
    return open_case(session, asset.tenant_id, template, asset, now, actor, plan.trigger,
                     plan.robot_definition_id)


def open_due_cases(session: Session, today: date | None = None,
                   tenant_id: str | None = None, commit: bool = True,
                   now: datetime | None = None, actor: Actor = audit.SYSTEM) -> list[Case]:
    """Open a case for every current (not archived) asset that is in a situation whose link
    is enabled: RENEWAL_WINDOW_DAYS or fewer left (expired included, not cancelled by the
    authority) with no running renewal, or suspended / cancelled with no case of that
    situation yet. Safe to re-run and to run in parallel. Commits unless commit=False (the caller commits)."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    opened: list[Case] = []
    for row in case_triggers.ensure_defaults(session, tid):
        if row.trigger in VIOLATION_TRIGGERS:
            continue
        link = case_triggers.active_link(session, tid, row.asset_kind, row.trigger)
        if link is None:
            continue
        tpl = ensure_template(session, link[0], tid)
        # A renewal reopens while the license stays inside the window. A suspended or
        # cancelled license gets its case once here: after that case ended, only a new
        # status change (open_for_status) opens another, not every daily check.
        handled = exists().where(Case.tenant_id == tid, Case.asset_id == Asset.id,
                                 Case.trigger == row.trigger)
        blocked = []
        if row.trigger == EXPIRING:
            handled = handled.where(Case.state.in_(ACTIVE_CASE_STATES))
            # renewed but the expiry was not updated: no second submission (expiry_missing)
            blocked = [Asset.expiry_update_due_at.is_(None)]
        due = (session.query(Asset)
               .join(Branch, Asset.branch_id == Branch.id)
               .filter(Asset.tenant_id == tid, Branch.tenant_id == tid,
                       Branch.is_active.is_(True), Asset.kind == row.asset_kind,
                       Asset.superseded_at.is_(None), *_situation(row.trigger, day),
                       ~handled, *blocked)
               .order_by(Asset.expiry_date, Asset.id).all())
        for asset in due:
            new = open_case(session, tid, tpl, asset, now, actor, row.trigger, link[1])
            if new is not None:
                opened.append(new)
    if commit:
        session.commit()
    else:
        session.flush()
    return opened
