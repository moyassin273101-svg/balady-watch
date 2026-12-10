"""Robot runs as the API serves them (docs/API_CONTRACT_P2.md): the run item and its steps,
the case's runs, the account queue, diagnostics, the case's documents, and the `robot` /
`can_run_robot` fields of a task. Read models only; the run lifecycle (request, launch,
callbacks, sweep) is app.services.robots.
"""
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    ACTIVE_RUN_STATUSES,
    LOCK_STATUSES,
    OPEN_TASK_STATES,
    Asset,
    Case,
    Document,
    PortalAccount,
    RobotDefinition,
    RobotRun,
    RobotRunStep,
    Task,
    case_ref,
)
from app.services.access import Principal
from app.services.cases import person
from app.services.robot_definitions import version_info
from app.services.robot_guards import button
from app.services.robots import (
    account_by_key,
    accounts_by_key,
    definitions_by_step,
    insecure_urls,
    may_run,
    rpa_settings,
    sweep,
)
from app.services.storage import get_storage
from orchestrator.contract import ROBOT_CONTRACT_VERSION, STEP_NAMES_AR


def annotate_robot_tasks(session: Session, principal: Principal,
                         detail: dict[str, Any]) -> dict[str, Any]:
    """Fill `robot` / `can_run_robot` on a case detail's robot steps (API contract Task)."""
    tid = principal.tenant_id
    template = session.scalars(
        select(Case).where(Case.tenant_id == tid, Case.id == detail["id"])).one().template
    defs = definitions_by_step(session, tid, template.kind)
    accounts = accounts_by_key(session, tid)
    steps = {s.id: s.key for s in template.steps}
    for t in detail["timeline"]:
        d, allowed = defs.get(steps.get(t["step_id"], "")), True
        if t["step_type"] != "robot" or d is None:
            continue
        open_ = t["id"] is not None and t["state"] in OPEN_TASK_STATES
        if open_:      # the next run's robot (a status check may be due), and the guards
            d, allowed = button(session, _task(session, tid, t["id"]), defs)
        t["robot"] = {"key": d.key, "display_name_ar": d.display_name_ar}
        t["can_run_robot"] = (open_ and allowed and may_run(
            principal, accounts.get(d.account_key), detail["branch_id"]))
    return detail


def _task(session: Session, tid: str, task_id: int) -> Task:
    return session.scalars(select(Task).where(Task.tenant_id == tid, Task.id == task_id)).one()


def queue_position(session: Session, run: RobotRun) -> int | None:
    if run.status != "queued":
        return None
    ahead = session.scalar(select(func.count()).select_from(RobotRun).where(
        RobotRun.tenant_id == run.tenant_id,
        RobotRun.portal_account_id == run.portal_account_id, RobotRun.status == "queued",
        RobotRun.id < run.id))
    return (ahead or 0) + 1


CANCELLABLE = ("queued", "ready")      # a running run cannot be cancelled from the platform

# What run_item() reads from a run: loaded with the list instead of one query per run.
_RUN_LOAD = (joinedload(RobotRun.definition), joinedload(RobotRun.account),
             joinedload(RobotRun.requester),
             joinedload(RobotRun.case).joinedload(Case.asset).joinedload(Asset.branch))


def may_cancel(principal: Principal, run: RobotRun) -> bool:
    """The account's robot operator, or a holder of robots:cancel_any on the run's branch.
    cancel() refuses on this; `can_cancel` shows the button from it."""
    branch_id = run.case.asset.branch_id
    return (principal.can("robots", "cancel_any", branch_id)
            or may_run(principal, run.account, branch_id))


def run_item(session: Session, principal: Principal, run: RobotRun,
             with_steps: bool = False, position: int | None | bool = False
             ) -> dict[str, Any]:
    """RobotRunItem (API contract) for this caller. Out of the caller's scope: no
    case/task/branch."""
    in_scope = principal.can("robots", "read", run.case.asset.branch_id)
    item: dict[str, Any] = {
        "id": run.id, "task_id": run.task_id if in_scope else None,
        "case_id": run.case_id if in_scope else None,
        "case_ref": case_ref(run.case_id) if in_scope else None,
        "branch_code": run.case.asset.branch.code if in_scope else None,
        "robot": {"key": run.definition.key, "display_name_ar": run.definition.display_name_ar},
        "action": run.action, "mode": run.mode, "provider": run.provider,
        "portal_account": run.account.key,
        "requested_by": person(run.requester) if in_scope else None,
        "status": run.status,
        "queue_position": queue_position(session, run) if position is False else position,
        "ready_at": run.ready_at, "started_at": run.started_at,
        "finished_at": run.finished_at, "error_code": run.error_code, "error": run.error,
        "can_cancel": run.status in CANCELLABLE and may_cancel(principal, run),
    }
    if with_steps:
        item["steps"] = [step_item(s) for s in run.steps]
    return item


def step_item(step: RobotRunStep) -> dict[str, Any]:
    """A robot step as the API serves it; the screenshot is a fresh pre-signed URL."""
    return {"seq": step.seq, "name": step.name,
            "name_ar": STEP_NAMES_AR.get(step.name, step.name), "status": step.status,
            "message": step.message, "at": step.at,
            "screenshot_url": get_storage().url(step.screenshot_key)
            if step.screenshot_key else None}


def annotate_task(session: Session, principal: Principal, case: Case,
                  view: dict[str, Any]) -> dict[str, Any]:
    """Fill `robot` / `can_run_robot` on one task view of the case, for this caller."""
    annotate_robot_tasks(session, principal, {"id": case.id, "timeline": [view],
                                              "branch_id": case.asset.branch_id})
    return view


def list_case_runs(session: Session, principal: Principal, case_id: int,
                   now: datetime | None = None) -> list[dict[str, Any]] | None:
    """Newest first; None when the case is not in the tenant or the caller's scope."""
    tid = principal.tenant_id
    sweep(session, tid, now)
    case = session.scalars(select(Case).where(Case.tenant_id == tid, Case.id == case_id)
                           ).first()
    if case is None or not principal.can("cases", "read", case.asset.branch_id):
        return None
    runs = session.scalars(select(RobotRun).options(joinedload(RobotRun.steps), *_RUN_LOAD)
                           .where(RobotRun.tenant_id == tid, RobotRun.case_id == case_id)
        .order_by(RobotRun.id.desc())).unique().all()
    return [run_item(session, principal, r, with_steps=True) for r in runs]


def account_queue(session: Session, principal: Principal, key: str,
                  now: datetime | None = None) -> dict[str, Any]:
    tid = principal.tenant_id
    sweep(session, tid, now)
    account = account_by_key(session, tid, key)
    runs = session.scalars(select(RobotRun).options(*_RUN_LOAD).where(
        RobotRun.tenant_id == tid, RobotRun.portal_account_id == account.id,
        RobotRun.status.in_(ACTIVE_RUN_STATUSES)).order_by(RobotRun.id)).all()

    def item(r: RobotRun, position: int | None) -> dict[str, Any]:
        return run_item(session, principal, r, position=position)
    active = next((r for r in runs if r.status in LOCK_STATUSES), None)
    queued = [r for r in runs if r.status == "queued"]       # id order = queue order
    return {"account": {"key": account.key, "display_name_ar": account.display_name_ar},
            "active": item(active, None) if active else None,
            "queued": [item(r, n) for n, r in enumerate(queued, start=1)]}


def _account_row(session: Session, principal: Principal, a: PortalAccount) -> dict[str, Any]:
    tid = principal.tenant_id

    def scoped(r: RobotRun | None) -> dict[str, Any] | None:
        return None if r is None else run_item(session, principal, r)

    base = select(RobotRun).options(*_RUN_LOAD).where(
        RobotRun.tenant_id == tid, RobotRun.portal_account_id == a.id)
    return {
        "key": a.key, "display_name_ar": a.display_name_ar,
        "nafath_owner": person(a.nafath_owner), "robot_operator": person(a.robot_operator),
        "active": scoped(session.scalars(base.where(
            RobotRun.status.in_(LOCK_STATUSES))).first()),
        "queued_count": session.scalar(select(func.count()).select_from(RobotRun).where(
            RobotRun.tenant_id == tid, RobotRun.portal_account_id == a.id,
            RobotRun.status == "queued")) or 0,
        "last_run": scoped(session.scalars(base.order_by(RobotRun.id.desc())).first()),
    }


def _robot_row(session: Session, tid: str, d: RobotDefinition) -> dict[str, Any]:
    last = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == tid, RobotRun.robot_definition_id == d.id)
        .order_by(RobotRun.id.desc())).first()
    return {"key": d.key, "display_name_ar": d.display_name_ar,
            "process_name": d.uipath_process_name, "action": d.action, "mode": d.mode,
            "provider": d.provider, "step_key": d.step_key, "account_key": d.account_key,
            "is_active": d.is_active, "last_status": last.status if last else None,
            "last_error_code": last.error_code if last else None,
            **version_info(session, tid, d)}


def diagnostics(session: Session, principal: Principal, web_origins: list[str],
                now: datetime | None = None) -> dict[str, Any]:
    """Server side of the robot diagnostics page."""
    tid = principal.tenant_id
    sweep(session, tid, now)
    s = rpa_settings()
    accounts = session.scalars(select(PortalAccount).where(PortalAccount.tenant_id == tid)
                               .order_by(PortalAccount.key)).all()
    definitions = session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid).order_by(RobotDefinition.key)).all()
    failures = session.scalars(select(RobotRun).options(*_RUN_LOAD).where(
        RobotRun.tenant_id == tid, RobotRun.status.in_(("failed", "expired")))
        .order_by(RobotRun.id.desc()).limit(10)).all()
    return {
        "accounts": [_account_row(session, principal, a) for a in accounts],
        "robots": [_robot_row(session, tid, d) for d in definitions],
        "config": {
            "https": not insecure_urls([*web_origins, s.callback_base_url]),
            "callback_base_url": s.callback_base_url,
            "start_timeout_minutes": int(s.start_timeout.total_seconds() // 60),
            "stale_minutes": int(s.stale.total_seconds() // 60),
            "heartbeat_seconds": s.heartbeat_seconds,
            "heartbeat_timeout_seconds": int(s.heartbeat_timeout.total_seconds()),
            "contract_version": ROBOT_CONTRACT_VERSION,
        },
        "recent_failures": [run_item(session, principal, r) for r in failures],
    }


def case_documents(session: Session, tenant_id: str, case_id: int) -> list[dict[str, Any]]:
    """CaseDetail.documents (API contract)."""
    docs = session.scalars(select(Document).options(joinedload(Document.uploader)).where(
        Document.tenant_id == tenant_id, Document.case_id == case_id)
        .order_by(Document.id)).all()
    return [{"id": d.id, "kind": d.kind, "filename": d.filename, "uploaded_at": d.uploaded_at,
             "uploaded_by": person(d.uploader)} for d in docs]
