"""The shape of the case workflow templates defined in code (DESIGN §2, §3). Each portal's
template lives in its Portal Adapter (app/portals/adapters/); app.portals.registry lists them.

Each template is a plain list of steps whose fields are exactly the `template_steps`
columns, so the list can move to admin-edited rows later without a rewrite. Until then
app.services.templates.ensure_templates() writes these lists into the tables (the cases
and the API read the rows, never these constants directly).
"""
from dataclasses import dataclass

DAY = 24 * 60  # minutes


@dataclass(frozen=True)
class StepDef:
    seq: int
    key: str
    name: str                      # Arabic label
    type: str                      # robot | human | approval | agent_check
    default_role: str | None = None
    sla_minutes: int | None = None
    requires_evidence: bool = False
    check_strategy: str | None = None


# The license situations that can open a case (owner, 2026-12-14). The list is code: an
# admin links each situation of a kind to a template and a robot (case_triggers), and cannot
# invent a situation.
EXPIRING, SUSPENDED, CANCELLED = "expiring", "suspended", "cancelled"
TRIGGERS: tuple[str, ...] = (EXPIRING, SUSPENDED, CANCELLED)
TRIGGER_LABELS_AR: dict[str, str] = {
    EXPIRING: "اقتراب الانتهاء (90 يومًا أو أقل)", SUSPENDED: "رخصة موقوفة",
    CANCELLED: "رخصة ملغاة",
}


@dataclass(frozen=True)
class TemplateDef:
    kind: str
    asset_kind: str
    name: str
    version: int
    steps: tuple[StepDef, ...]
    trigger: str = EXPIRING        # the situation this template handles (one of TRIGGERS)


# A case opens when an asset of a kind with a template has this many days left or fewer.
RENEWAL_WINDOW_DAYS = 90
