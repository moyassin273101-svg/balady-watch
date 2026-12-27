"""The robot registry: robot definitions managed by admins (/admin/robot-definitions), the
defaults the Portal Adapters seed, and the CLI setup of the robot operator.

Rules (owner, 2026-12-08):
- Adapters seed a default definition only when it is missing; they never overwrite an
  admin's edit and never deactivate a robot an admin added.
- A definition serves a robot step of its account's portal template; its account exists;
  one process serves one action at most once per tenant; one active robot per step.
- No delete: a robot is deactivated. Every add or edit is in audit_log.
"""
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import ROBOT_ACTIONS, PortalAccount, RobotDefinition, Role, User, UserRole
from app.portals.registry import adapters as portal_adapters
from app.services import audit
from app.services.audit import Actor
from app.services.robot_definitions import adapter_for_account, is_robot_step, step_account
from app.services.robot_errors import RobotError
from app.services.robots import accounts_by_key, rpa_settings, set_account_people
from app.services.tenants import ensure_tenant
from app.services.users import create_user, ensure_roles, grant_role, normalize_email
from app.tenancy import current_tenant

KEY = re.compile(r"^[a-z][a-z0-9_]{1,62}$")
EDITABLE = ("display_name_ar", "process_name", "is_active")
OPERATOR_ROLE = "robot_operator"


def _view(d: RobotDefinition) -> dict[str, Any]:
    return {"key": d.key, "display_name_ar": d.display_name_ar,
            "process_name": d.uipath_process_name, "action": d.action, "step_key": d.step_key,
            "account_key": d.account_key, "mode": d.mode, "provider": d.provider,
            "is_active": d.is_active}


def get_definition(session: Session, tid: str, key: str) -> RobotDefinition:
    d = session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid, RobotDefinition.key == key)).first()
    if d is None:
        raise RobotError("هذا الروبوت غير موجود", 404)
    return d


def list_definitions(session: Session, tid: str) -> list[RobotDefinition]:
    return list(session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid).order_by(RobotDefinition.key)))


def _check_step(session: Session, tid: str, account_key: str, step_key: str,
                action: str | None) -> str:
    """The account exists and the step is a robot step of its portal's template. Returns
    the action (given, or the step's default)."""
    account = accounts_by_key(session, tid).get(account_key)
    if account is None:
        raise RobotError("حساب البوابة هذا غير موجود", 422)
    adapter = adapter_for_account(str(account.portal), str(account.key))
    step = next((s for t in adapter.all_templates for s in t.steps if s.key == step_key),
                None) if adapter else None
    # A step runs on one account of its adapter (a Masar step on masar_main, a Balady step
    # on balady_main): another account of the same adapter is refused too.
    if (adapter is None or step is None or not is_robot_step(step)
            or step_account(adapter, step_key) != account.key):
        raise RobotError("هذه الخطوة ليست خطوة روبوت في قالب بوابة هذا الحساب", 422)
    spec = next((r for r in adapter.robots if r.step_key == step_key), None)
    action = action or (spec.action if spec else
                        step_key if step_key in ROBOT_ACTIONS else None)
    if action is None:
        raise RobotError("يجب تحديد الإجراء (action) لهذه الخطوة", 422)
    return action


def _check_unique(session: Session, d: RobotDefinition) -> None:
    """One process per action, and one active robot per step of an account."""
    with session.no_autoflush:          # d may hold unflushed edits
        _check_unique_now(session, d)


def _check_unique_now(session: Session, d: RobotDefinition) -> None:
    others = select(RobotDefinition).where(RobotDefinition.tenant_id == d.tenant_id)
    if d.id is not None:
        others = others.where(RobotDefinition.id != d.id)
    same_process = session.scalars(others.where(
        RobotDefinition.uipath_process_name == d.uipath_process_name,
        RobotDefinition.action == d.action)).first()
    if same_process is not None:
        raise RobotError(f"هذا الـ process مسجّل بالفعل للإجراء نفسه في الروبوت "
                         f"{same_process.key}", 409)
    if d.is_active:
        busy = session.scalars(others.where(
            RobotDefinition.is_active.is_(True), RobotDefinition.account_key == d.account_key,
            RobotDefinition.step_key == d.step_key)).first()
        if busy is not None:
            raise RobotError(f"يوجد روبوت مفعّل بالفعل على هذه الخطوة ({busy.key})؛ أوقفه أولًا",
                             409)


def _flush(session: Session) -> None:
    try:
        with session.begin_nested():      # a parallel identical process/action loses here
            session.flush()
    except IntegrityError:
        raise RobotError("هذا الروبوت (أو الـ process للإجراء نفسه) مسجّل بالفعل", 409) from None


def create_definition(session: Session, tid: str, actor: Actor, *, key: str,
                      display_name_ar: str, process_name: str, step_key: str,
                      account_key: str, action: str | None = None, mode: str = "attended",
                      provider: str = "uipath", is_active: bool = True) -> RobotDefinition:
    """Admin: add a robot (audited). Flushes; the caller commits."""
    if not KEY.match(key):
        raise RobotError("يجب أن يبدأ مفتاح الروبوت بحرف إنجليزي صغير ولا يحتوي إلا حروفًا "
                         "صغيرة وأرقامًا و _", 422)
    if session.scalars(select(RobotDefinition.id).where(
            RobotDefinition.tenant_id == tid, RobotDefinition.key == key)).first():
        raise RobotError("يوجد روبوت بالمفتاح نفسه", 409)
    d = RobotDefinition(tenant_id=tid, key=key, display_name_ar=display_name_ar.strip(),
                        uipath_process_name=process_name.strip(), step_key=step_key,
                        account_key=account_key, mode=mode, provider=provider,
                        is_active=is_active,
                        action=_check_step(session, tid, account_key, step_key, action))
    _check_unique(session, d)
    session.add(d)
    _flush(session)
    audit.record(session, tid, actor, "robot_definition.create", "robot_definition", key,
                 after=_view(d))
    return d


def update_definition(session: Session, tid: str, key: str, actor: Actor,
                      changes: dict[str, Any]) -> RobotDefinition:
    """Admin: rename, change the process, activate or deactivate (audited). Flushes."""
    d = get_definition(session, tid, key)
    before = _view(d)
    for name, value in changes.items():
        if name not in EDITABLE or value is None:
            raise RobotError(f"لا يمكن تعديل الحقل {name} أو تركه فارغًا", 422)
        if name == "process_name":
            d.uipath_process_name = value.strip()
        elif name == "display_name_ar":
            d.display_name_ar = value.strip()
        else:
            d.is_active = bool(value)
    after = _view(d)
    if after == before:
        return d
    if d.is_active:      # an active robot serves a step of its own account's portal
        with session.no_autoflush:          # d holds unflushed edits
            _check_step(session, tid, str(d.account_key), str(d.step_key), str(d.action))
    _check_unique(session, d)
    _flush(session)
    changed = [k for k in after if after[k] != before[k]]
    audit.record(session, tid, actor, "robot_definition.update", "robot_definition", key,
                 before={k: before[k] for k in changed}, after={k: after[k] for k in changed})
    return d


def ensure_robot_setup(session: Session, tenant_id: str | None = None) -> list[PortalAccount]:
    """Each Portal Adapter's account (its names follow the adapter) and its default robots,
    added only when missing: an admin's edits and additions are kept. An extra account
    (e.g. Masar) is never created here, and its robots only once the tenant has it. Each
    robot goes on its own account and mode. Flushes."""
    tid = current_tenant(tenant_id)
    accounts = accounts_by_key(session, tid)
    existing = list_definitions(session, tid)
    provider = rpa_settings().provider_default
    out = []
    for adapter in portal_adapters():
        spec = adapter.account
        account = accounts.get(spec.key)
        if account is None:
            account = PortalAccount(tenant_id=tid, key=spec.key, portal=adapter.key)
            session.add(account)
        account.display_name_ar, account.credential_asset = spec.name_ar, spec.credential_asset
        out.append(account)
        for r in adapter.robots:
            key = adapter.account_of(r)
            if key != spec.key and key not in accounts:
                continue                    # an extra account the tenant does not have
            if any(d.key == r.key or (d.uipath_process_name, d.action) == (r.process_name,
                                                                          r.action)
                   for d in existing):
                continue
            busy = any(d.is_active and (d.account_key, d.step_key) == (key, r.step_key)
                       for d in existing)
            d = RobotDefinition(tenant_id=tid, key=r.key, display_name_ar=r.name_ar,
                                uipath_process_name=r.process_name, action=r.action,
                                step_key=r.step_key, account_key=key, mode=r.mode,
                                provider=provider if provider in ("mock", "uipath") else "mock",
                                is_active=not busy and r.seed_active)
            session.add(d)
            existing.append(d)
    session.flush()
    return out


def set_robot_operator(session: Session, email: str, account_key: str, *,
                       nafath_owner: bool, tenant_id: str | None = None) -> PortalAccount:
    """CLI: give `email` the robot_operator role (tenant-wide) and make them the account's
    robot operator (and its Nafath owner if asked). Creates the user if needed. Every change
    is audited as the CLI. Commits."""
    tid = ensure_tenant(session, tenant_id).id
    ensure_robot_setup(session, tid)
    if accounts_by_key(session, tid).get(account_key) is None:     # before any user change
        raise RobotError("حساب البوابة هذا غير موجود", 404)
    ensure_roles(session, tid)
    email = normalize_email(email)
    user = session.scalars(select(User).where(User.tenant_id == tid, User.email == email)).first()
    if user is None:
        user = create_user(session, tid, email, None, audit.CLI)
    has_role = session.scalars(select(UserRole.id).join(Role, UserRole.role_id == Role.id).where(
        UserRole.tenant_id == tid, UserRole.user_id == user.id, Role.key == OPERATOR_ROLE,
        UserRole.scope_type == "global")).first()
    if not has_role:
        grant_role(session, tid, user.id, OPERATOR_ROLE, "global", None, audit.CLI)
    account = accounts_by_key(session, tid)[account_key]
    owner = user.id if nafath_owner else account.nafath_owner_user_id
    return set_account_people(session, tid, account_key, audit.CLI,
                              nafath_owner_user_id=owner, robot_operator_user_id=user.id)
