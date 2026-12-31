"""Case triggers: the admin's link between a license situation and the case that opens
for it (docs/features/case-triggers.md). The situations and the templates are code; a row
says which template of the allow-list runs for a kind and situation, with which robot, and
whether it runs at all. A change reaches new cases only.

Rows are created on first use (like the templates): "expiring" enabled with the kind's
renewal template; suspended and cancelled present but disabled, so a deploy changes nothing;
a violation's situations enabled, because only a person's button opens their case.
"""
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import CaseTrigger, RobotDefinition
from app.portals.registry import adapter_for_kind, template_def, templates, templates_for
from app.services import audit, renewal_version
from app.services.audit import Actor
from app.templates import EXPIRING, TRIGGERS, VIOLATION_TRIGGERS, TemplateDef
from app.timeutil import utc_now

ENABLED_BY_DEFAULT: tuple[str, ...] = (EXPIRING, *VIOLATION_TRIGGERS)
UNSET: Any = object()        # "the field was not sent" (None is a value: no robot)


class TriggerError(Exception):
    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.message, self.status = message, status


def robot_step_key(definition: TemplateDef) -> str | None:
    """The one robot step an admin may link a robot to (suspended, cancelled). None for the
    renewal template (several, each with its own robot) and for a violation's (no robot)."""
    if definition.trigger == EXPIRING:
        return None
    return next(s.key for s in sorted(definition.steps, key=lambda s: s.seq)
                if s.type == "robot") if definition.trigger not in VIOLATION_TRIGGERS else None


def ensure_defaults(session: Session, tid: str) -> list[CaseTrigger]:
    """Every row of the tenant, the missing ones created with their defaults. Flushes."""
    rows = {(r.asset_kind, r.trigger): r for r in session.scalars(
        select(CaseTrigger).where(CaseTrigger.tenant_id == tid))}
    wanted = {(t.asset_kind, t.trigger): t
              for trigger in TRIGGERS for t in reversed(_allowed_all(trigger))}
    for (kind, trigger), first in sorted(wanted.items()):
        if (kind, trigger) in rows:
            continue
        row = CaseTrigger(tenant_id=tid, asset_kind=kind, trigger=trigger,
                          template_key=first.kind, enabled=trigger in ENABLED_BY_DEFAULT)
        try:
            with session.begin_nested():
                session.add(row)
                session.flush()
        except IntegrityError:           # a parallel request created it first
            row = session.scalars(select(CaseTrigger).where(
                CaseTrigger.tenant_id == tid, CaseTrigger.asset_kind == kind,
                CaseTrigger.trigger == trigger)).one()
        rows[(kind, trigger)] = row
    return [rows[k] for k in sorted(rows, key=lambda k: (k[0], TRIGGERS.index(k[1])))]


def _allowed_all(trigger: str) -> list[TemplateDef]:
    return [t for t in templates() if t.trigger == trigger]


def active_link(session: Session, tid: str, asset_kind: str, trigger: str, *,
                create: bool = True) -> tuple[TemplateDef, int | None] | None:
    """The template and the linked robot id for a new case of this kind and situation, or
    None when no case opens (no row, disabled, or a template that is no longer offered).
    With create=False nothing is written: a missing row reads as its default
    (ENABLED_BY_DEFAULT, with the kind's first template)."""
    if create:
        row = next((r for r in ensure_defaults(session, tid)
                    if (r.asset_kind, r.trigger) == (asset_kind, trigger)), None)
    else:
        row = session.scalars(select(CaseTrigger).where(
            CaseTrigger.tenant_id == tid, CaseTrigger.asset_kind == asset_kind,
            CaseTrigger.trigger == trigger)).first()
        offered = templates_for(asset_kind, trigger)
        if row is None:
            return ((renewal_version.resolve(session, tid, offered[0]), None)
                    if trigger in ENABLED_BY_DEFAULT and offered else None)
    if row is None or not row.enabled:
        return None
    definition = template_def(row.template_key)
    if definition not in templates_for(asset_kind, trigger):
        return None
    # a renewal kind with several versions: the tenant's choice (case_settings, §a)
    return renewal_version.resolve(session, tid, definition), row.robot_definition_id


def compatible_robots(session: Session, tid: str, definition: TemplateDef
                      ) -> list[RobotDefinition]:
    """The tenant's active robots that can serve the template's robot step: same step and
    action, on one of the kind's portal accounts."""
    key, adapter = robot_step_key(definition), adapter_for_kind(definition.asset_kind)
    if key is None or adapter is None:
        return []
    return list(session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid, RobotDefinition.is_active.is_(True),
        RobotDefinition.step_key == key, RobotDefinition.action == key,
        RobotDefinition.account_key.in_([x.key for x in adapter.accounts])
    ).order_by(RobotDefinition.id)))


def _snapshot(row: CaseTrigger) -> dict[str, Any]:
    return {"asset_kind": row.asset_kind, "trigger": row.trigger,
            "template_key": row.template_key,
            "robot_definition_id": row.robot_definition_id, "enabled": row.enabled}


def _check_robot(session: Session, tid: str, definition: TemplateDef,
                 robot_id: int | None) -> None:
    if robot_id is None:
        return
    robot = session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid, RobotDefinition.id == robot_id)).first()
    if robot is None:
        raise TriggerError("هذا الروبوت غير موجود", 404)
    if definition.trigger in VIOLATION_TRIGGERS:
        raise TriggerError("ينفّذ أحد الموظفين خطوات هذا القالب، ولا يُربط به روبوت")
    if robot_step_key(definition) is None:
        raise TriggerError("قالب التجديد يستخدم روبوت كل خطوة من سجل الروبوتات، ولا يُربط به "
                           "روبوت واحد")
    if not robot.is_active:
        raise TriggerError("هذا الروبوت معطَّل؛ فعِّله أولًا أو اختر روبوتًا آخر")
    if robot not in compatible_robots(session, tid, definition):
        raise TriggerError("هذا الروبوت لا يناسب خطوة الروبوت في القالب المختار")


def update(session: Session, tid: str, actor: Actor, trigger_id: int, *,
           template_key: Any = UNSET, robot_definition_id: Any = UNSET,
           enabled: Any = UNSET, now: datetime | None = None) -> CaseTrigger:
    """Change a link. Every reference is checked here: the template comes from the
    allow-list of the row's kind and situation, the robot is the tenant's, active and
    compatible. Audited (`case_trigger.update`, before/after). Commits."""
    ensure_defaults(session, tid)
    row = session.scalars(select(CaseTrigger).where(
        CaseTrigger.tenant_id == tid, CaseTrigger.id == trigger_id).with_for_update()).first()
    if row is None:
        raise TriggerError("هذا الربط غير موجود", 404)
    before = _snapshot(row)
    key = row.template_key if template_key is UNSET else template_key
    definition = template_def(key)
    if definition not in templates_for(row.asset_kind, row.trigger):
        raise TriggerError("هذا القالب غير متاح لهذا النوع من التراخيص وهذه الحالة")
    robot_id = row.robot_definition_id if robot_definition_id is UNSET else robot_definition_id
    if template_key is not UNSET and robot_definition_id is UNSET and key != row.template_key:
        robot_id = None            # the old robot belongs to the old template's step
    if robot_id != row.robot_definition_id or key != row.template_key:
        _check_robot(session, tid, definition, robot_id)
    row.template_key, row.robot_definition_id = key, robot_id
    if enabled is not UNSET:
        row.enabled = bool(enabled)
    if _snapshot(row) != before:
        row.updated_by, row.updated_at = actor.user_id, now or utc_now()
        audit.record(session, tid, actor, "case_trigger.update", "case_trigger", row.id,
                     before=before, after=_snapshot(row))
    session.commit()
    return row
