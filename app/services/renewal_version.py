"""Which version of a renewal template a tenant's NEW cases use (renewal v4 design §a).

A kind with several versions in its Portal Adapter (`template_versions`, e.g. the Balady
renewal: 3 and 4) has a per-tenant choice in `case_settings`; no row = the adapter's
default (`template`, v3). Only the admin changes it (route or CLI), audited
(`case_settings.renewal_version`). A case keeps the template row it opened with, so a
switch never moves an open case, and switching back affects new cases only.

A version whose robots run on an account the adapter does not create (Masar) can be chosen
only when the tenant has that account and an active robot on each of its steps (409 with
what is missing). A staged version (v5) also needs the robots of the default steps it names
(`switch_robot_steps`: the Balady submission).
"""
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CaseSetting, PortalAccount, RobotDefinition
from app.portals.base import PortalAdapter
from app.portals.registry import adapters, template_def
from app.services import audit
from app.templates import EXPIRING, TemplateDef
from app.timeutil import utc_now

UNKNOWN_KIND_AR = "لا يوجد قالب تجديد بعدة إصدارات بهذا الاسم"
UNKNOWN_VERSION_AR = "إصدار القالب غير متاح؛ الإصدارات المتاحة: {versions}"
MISSING_AR = "لا يمكن تفعيل الإصدار {version} قبل إعداد: {items}"
ACCOUNT_AR = "حساب «{name}» ({key})"
ROBOT_AR = "روبوت نشط ({mode}) لخطوة «{step}» على الحساب {key}"


class VersionError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message, self.status = message, status


@dataclass(frozen=True)
class Choice:
    template_kind: str
    version: int
    versions: tuple[int, ...]
    default: int


def _adapter(kind: str) -> PortalAdapter | None:
    return next((a for a in adapters()
                 if a.template_versions and a.template.kind == kind), None)


def _row(session: Session, tid: str, kind: str) -> CaseSetting | None:
    return session.scalars(select(CaseSetting).where(
        CaseSetting.tenant_id == tid, CaseSetting.template_kind == kind)).first()


def choices(session: Session, tid: str) -> list[Choice]:
    """Every renewal kind with several versions and the tenant's choice."""
    out = []
    for a in adapters():
        if a.template_versions:
            row = _row(session, tid, a.template.kind)
            versions = tuple(sorted(t.version for t in a.renewal_versions))
            out.append(Choice(a.template.kind, int(row.version) if row else a.template.version,
                              versions, a.template.version))
    return out


def resolve(session: Session, tid: str, definition: TemplateDef) -> TemplateDef:
    """The version of this renewal template the tenant's new cases use."""
    if definition.trigger != EXPIRING or _adapter(definition.kind) is None:
        return definition
    row = _row(session, tid, definition.kind)
    chosen = template_def(definition.kind, int(row.version)) if row else None
    return chosen or definition


def missing(session: Session, tid: str, adapter: PortalAdapter, version: int) -> list[str]:
    """What the tenant lacks to run this version: an extra account, an active robot."""
    template = template_def(adapter.template.kind, version)
    default_steps = {s.key for s in adapter.template.steps}
    accounts: set[str] = set(session.scalars(select(PortalAccount.key).where(
        PortalAccount.tenant_id == tid)))
    names = {a.key: a.name_ar for a in adapter.accounts}
    out: list[str] = []
    for r in adapter.robots:
        step = next((s for s in (template.steps if template else ()) if s.key == r.step_key),
                    None)
        if step is None or template is None or (step.key in default_steps
                            and step.key not in template.switch_robot_steps):
            continue
        key = adapter.account_of(r)
        if key not in accounts:
            item = ACCOUNT_AR.format(name=names[key], key=key)
            if item not in out:
                out.append(item)
        robot = session.scalars(select(RobotDefinition.id).where(
            RobotDefinition.tenant_id == tid, RobotDefinition.is_active.is_(True),
            RobotDefinition.step_key == step.key, RobotDefinition.account_key == key,
            RobotDefinition.mode == r.mode, RobotDefinition.action == r.action)).first()
        if robot is None:
            out.append(ROBOT_AR.format(mode=r.mode, step=step.name, key=key))
    return out


def set_version(session: Session, tid: str, kind: str, version: int,
                actor: audit.Actor) -> Choice:
    """Choose the version of `kind` for the tenant's new cases. Audited. Commits."""
    adapter = _adapter(kind)
    if adapter is None:
        raise VersionError(UNKNOWN_KIND_AR, 404)
    versions = sorted(t.version for t in adapter.renewal_versions)
    if version not in versions:
        raise VersionError(UNKNOWN_VERSION_AR.format(
            versions="، ".join(map(str, versions))), 422)
    lacking = missing(session, tid, adapter, version)
    if lacking:                     # a refused switch is in the audit log too
        audit.record(session, tid, actor, "case_settings.renewal_version", "case_setting",
                     None, after={"template_kind": kind, "version": version,
                                  "missing": lacking}, outcome="failed")
        session.commit()
        raise VersionError(MISSING_AR.format(version=version, items="؛ ".join(lacking)), 409)
    row = _row(session, tid, kind)
    before = int(row.version) if row else adapter.template.version
    if row is None:
        row = CaseSetting(tenant_id=tid, template_kind=kind, version=version)
        session.add(row)
    for name, value in {"version": version, "updated_by": actor.user_id,
                        "updated_at": utc_now()}.items():
        setattr(row, name, value)
    session.flush()
    audit.record(session, tid, actor, "case_settings.renewal_version", "case_setting", row.id,
                 before={"template_kind": kind, "version": before},
                 after={"template_kind": kind, "version": version})
    session.commit()
    return next(c for c in choices(session, tid) if c.template_kind == kind)
