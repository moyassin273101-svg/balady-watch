"""Opening renewal cases for assets inside the renewal window (DESIGN §2). Each opened case
is written to audit_log (`case.open`) under whoever ran the check."""
from datetime import date, datetime, timedelta

from sqlalchemy import exists
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Case, Task, WorkflowTemplate
from app.services import audit
from app.services.audit import Actor
from app.services.events import emit
from app.services.templates import ensure_templates
from app.templates import RENEWAL_WINDOW_DAYS
from app.tenancy import current_tenant
from app.timeutil import riyadh_today


def has_running_case(session: Session, tenant_id: str, asset_id: int) -> bool:
    return session.query(Case.id).filter(
        Case.tenant_id == tenant_id, Case.asset_id == asset_id,
        Case.state.in_(ACTIVE_CASE_STATES)).first() is not None


def open_case(session: Session, tenant_id: str, template: WorkflowTemplate,
              asset: Asset, now: datetime | None = None,
              actor: Actor = audit.SYSTEM) -> Case | None:
    """Open a case for the asset at the template's first step (task `pending`, opened at
    `now` or the clock), or None when the asset already has a running case (a parallel check
    opened it first and won on the partial unique index). Other integrity errors re-raise."""
    first = min(template.steps, key=lambda s: s.seq)
    new = Case(tenant_id=tenant_id, asset_id=asset.id, template_id=template.id, state="open",
               opened_at=now or datetime.utcnow())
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
                                "expiry_date": asset.expiry_date.isoformat()})
    except IntegrityError:
        if has_running_case(session, tenant_id, asset.id):
            return None
        raise
    return new


def open_due_cases(session: Session, today: date | None = None,
                   tenant_id: str | None = None, commit: bool = True,
                   now: datetime | None = None, actor: Actor = audit.SYSTEM) -> list[Case]:
    """Open a case for every current asset (not archived, not cancelled by the authority)
    that has a template, has RENEWAL_WINDOW_DAYS or fewer left (expired included) and no
    running case. Safe to re-run and to run in parallel.
    Commits unless commit=False (the caller commits)."""
    tid = current_tenant(tenant_id)
    day = today or riyadh_today()
    opened: list[Case] = []
    for tpl in ensure_templates(session, tid):
        running = exists().where(Case.tenant_id == tid, Case.asset_id == Asset.id,
                                 Case.state.in_(ACTIVE_CASE_STATES))
        due = (session.query(Asset)
               .filter(Asset.tenant_id == tid, Asset.kind == tpl.asset_kind,
                       Asset.superseded_at.is_(None), Asset.status != "cancelled",
                       Asset.expiry_date <= day + timedelta(days=RENEWAL_WINDOW_DAYS),
                       ~running)
               .order_by(Asset.expiry_date, Asset.id).all())
        for asset in due:
            new = open_case(session, tid, tpl, asset, now, actor)
            if new is not None:
                opened.append(new)
    if commit:
        session.commit()
    else:
        session.flush()
    return opened
