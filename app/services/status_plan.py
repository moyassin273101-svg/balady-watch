"""What a license status change will do (docs/features/license-intake.md "Status preview"):
the case that opens, its steps and who serves each, and what happens to a running case.

plan_for_status() writes nothing. The status preview shows its plan, and
case_opening.open_for_status() opens the case from the same plan, so the two cannot differ.
"""
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ACTIVE_CASE_STATES, Asset, Case
from app.services import case_triggers
from app.services.robot_definitions import planned_definitions
from app.templates import CANCELLED, SUSPENDED, TemplateDef

# The asset status that is a situation of its own.
STATUS_TRIGGERS: dict[str, str] = {"suspended": SUSPENDED, "cancelled": CANCELLED}

ALERT_ONLY_AR = "لن تُفتح حالة؛ يصدر تنبيه حرج فقط"
OPENS_AR = "يصدر تنبيه حرج وتُفتح حالة «{label}»"
ACTIVE_AR = "لن تُفتح حالة ولن يصدر تنبيه؛ يعود الترخيص نشطًا"
UNCHANGED_AR = "الترخيص على هذه الحالة الآن؛ لن يتغير شيء"
BRANCH_OFF_AR = "الفرع غير نشط؛ لن تُفتح حالة، ويصدر تنبيه حرج فقط"
SAME_RUNNING_AR = "حالة «{label}» جارية لهذا الترخيص؛ لن تُفتح حالة أخرى، ويصدر تنبيه حرج فقط"
KEEPS_AR = "تستمر هذه الحالة كما هي، ولا يغلقها تغيير الحالة"
BESIDE_AR = "تستمر هذه الحالة كما هي، وتُفتح حالة «{label}» بجانبها"
STAYS_AR = "تبقى هذه الحالة كما هي، ولا تُفتح حالة أخرى للوضع نفسه"


@dataclass(frozen=True)
class PlannedStep:
    seq: int
    type: str                      # robot | human | approval | agent_check
    label: str                     # Arabic
    robot_name: str | None         # the active robot that serves the step, if any
    human_fallback: bool           # a robot step no active robot serves: a person does it


@dataclass(frozen=True)
class RunningCase:
    id: int
    template_label: str
    what_happens: str


@dataclass(frozen=True)
class StatusPlan:
    opens_case: bool
    note: str
    template_key: str | None = None
    template_label: str | None = None
    steps: tuple[PlannedStep, ...] = ()
    running_case: RunningCase | None = None
    # Internal: what open_for_status needs. Never part of the API answer (public()).
    trigger: str | None = field(default=None, repr=False)
    definition: TemplateDef | None = field(default=None, repr=False)
    robot_definition_id: int | None = field(default=None, repr=False)

    def public(self) -> dict[str, Any]:
        """The plan as the API answers it: no robot ids, no account keys."""
        return {"opens_case": self.opens_case, "note": self.note,
                "template_key": self.template_key, "template_label": self.template_label,
                "steps": [asdict(s) for s in self.steps],
                "running_case": asdict(self.running_case) if self.running_case else None}


def _running(session: Session, asset: Asset, trigger: str | None) -> Case | None:
    """The asset's running case of this situation, else its first running case (by id). A
    case about a violation is not touched by the license's status: left out."""
    cases = list(session.scalars(select(Case).where(
        Case.tenant_id == asset.tenant_id, Case.asset_id == asset.id,
        Case.violation_id.is_(None), Case.state.in_(ACTIVE_CASE_STATES)).order_by(Case.id)))
    return next((c for c in cases if c.trigger == trigger), cases[0] if cases else None)


def _steps(session: Session, asset: Asset, definition: TemplateDef, trigger: str,
           robot_id: int | None) -> tuple[PlannedStep, ...]:
    robots = planned_definitions(session, asset.tenant_id, definition.kind, trigger, robot_id,
                                 definition.version)
    out = []
    for step in sorted(definition.steps, key=lambda s: s.seq):
        robot = robots.get(step.key)
        out.append(PlannedStep(seq=step.seq, type=step.type, label=step.name,
                               robot_name=robot.display_name_ar if robot else None,
                               human_fallback=step.type == "robot" and robot is None))
    return tuple(out)


def _about_running(case: Case | None, trigger: str | None,
                   opens: TemplateDef | None) -> RunningCase | None:
    if case is None:
        return None
    if case.trigger == trigger:
        what = STAYS_AR
    elif opens is not None:
        what = BESIDE_AR.format(label=opens.name)
    else:
        what = KEEPS_AR
    return RunningCase(id=case.id, template_label=case.template.name, what_happens=what)


def _closed_note(asset: Asset, running: Case | None, trigger: str | None) -> str:
    """Why no case opens."""
    if trigger is None:
        return ACTIVE_AR
    if not asset.branch.is_active:
        return BRANCH_OFF_AR
    if running is not None and running.trigger == trigger:
        return SAME_RUNNING_AR.format(label=running.template.name)
    return ALERT_ONLY_AR


def plan_for_status(session: Session, asset: Asset, new_status: str) -> StatusPlan:
    """What happens when the (current) license takes `new_status`: whether the admin's
    link for its kind opens a case, with which template, robots and person fallbacks, and
    what becomes of a running case. Writes nothing."""
    trigger = STATUS_TRIGGERS.get(new_status)
    # the case of the new situation first; back to active, the case of the one it leaves
    running = _running(session, asset, trigger or STATUS_TRIGGERS.get(asset.status))
    link = None
    if trigger is not None and asset.is_current and asset.branch.is_active:
        link = case_triggers.active_link(session, asset.tenant_id, asset.kind, trigger,
                                         create=False)
    if link is None or (running is not None and running.trigger == trigger):
        return StatusPlan(opens_case=False,
                          note=_closed_note(asset, running, trigger),
                          running_case=_about_running(running, trigger, None))
    definition, robot_id = link
    return StatusPlan(
        opens_case=True, note=OPENS_AR.format(label=definition.name),
        template_key=definition.kind, template_label=definition.name,
        steps=_steps(session, asset, definition, trigger, robot_id),
        running_case=_about_running(running, trigger, definition),
        trigger=trigger, definition=definition, robot_definition_id=robot_id)


def unchanged_plan(session: Session, asset: Asset) -> StatusPlan:
    """The license already has this status: set_status changes nothing."""
    running = _running(session, asset, STATUS_TRIGGERS.get(asset.status))
    return StatusPlan(opens_case=False, note=UNCHANGED_AR,
                      running_case=None if running is None else RunningCase(
                          id=running.id, template_label=running.template.name,
                          what_happens=KEEPS_AR))
