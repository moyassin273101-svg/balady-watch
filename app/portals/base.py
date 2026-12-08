"""The Portal Adapter: everything the platform needs to know about one government portal
(Balady, Salama, the Commercial Register, ...), in one place. The core reads adapters from
app.portals.registry and never names a portal. See docs/ADDING_A_PORTAL.md.
"""
import re
from dataclasses import dataclass, field

from app.templates import TemplateDef

ROBOT_ACTIONS: tuple[str, ...] = (       # same list as app.models.robots (DB constraint)
    "submit_renewal", "check_status", "verify_payment", "download_license",
)
_KEY = re.compile(r"^[a-z][a-z0-9_]{1,62}$")


@dataclass(frozen=True)
class AccountSpec:
    """The portal login the robots use (one per adapter; credentials stay in Orchestrator)."""
    key: str                         # portal_accounts.key, e.g. "balady_main"
    name_ar: str
    credential_asset: str            # Orchestrator credential asset name


@dataclass(frozen=True)
class RobotSpec:
    """One robot definition: the UiPath process behind a template step."""
    key: str                         # robot_definitions.key, e.g. "balady_submit_renewal"
    name_ar: str
    action: str                      # one of ROBOT_ACTIONS (the robot contract's actions)
    step_key: str                    # the template step it serves (robot or agent_check)
    process_name: str                # UiPath process (attended: started by Robot JS)


@dataclass(frozen=True)
class ExtractionSpec:
    """How to recognise and read this portal's certificate (vision LLM) and how people name
    it in Excel imports."""
    document_name_ar: str            # e.g. "رخصة بلدية"
    hints_ar: tuple[str, ...] = ()   # reading hints added to the extraction prompt
    import_aliases: tuple[str, ...] = ()   # Arabic names in the import sheet's type column


@dataclass(frozen=True)
class PortalAdapter:
    key: str                         # portal id, e.g. "balady" (portal_accounts.portal)
    name_ar: str
    asset_kind: str                  # assets.kind it renews
    asset_label_ar: str              # label of that kind in the UI
    template: TemplateDef            # the renewal workflow (template.asset_kind == asset_kind)
    account: AccountSpec
    robots: tuple[RobotSpec, ...] = field(default=())
    extraction: ExtractionSpec = field(default_factory=lambda: ExtractionSpec(""))
    # The human step "approve Nafath" (optional): opened for the account's Nafath owner as
    # soon as a robot reports login_nafath_requested (app/services/nafath.py).
    nafath_step: str | None = None

    def problems(self) -> list[str]:
        """What is wrong with this adapter on its own (empty = valid)."""
        out: list[str] = []
        for name in ("key", "asset_kind"):
            if not _KEY.match(getattr(self, name)):
                out.append(f"{name} {getattr(self, name)!r} must be snake_case")
        if self.template.asset_kind != self.asset_kind:
            out.append(f"template {self.template.kind} renews {self.template.asset_kind!r}, "
                       f"not {self.asset_kind!r}")
        steps = {s.key: s for s in self.template.steps}
        seqs = [s.seq for s in self.template.steps]
        if len(steps) != len(self.template.steps) or len(set(seqs)) != len(seqs):
            out.append(f"template {self.template.kind} repeats a step key or seq")
        for r in self.robots:
            step = steps.get(r.step_key)
            if r.action not in ROBOT_ACTIONS:
                out.append(f"robot {r.key}: unknown action {r.action!r} "
                           f"(one of {', '.join(ROBOT_ACTIONS)})")
            if step is None:
                out.append(f"robot {r.key}: no step {r.step_key!r} in the template")
            elif step.type not in ("robot", "agent_check"):
                out.append(f"robot {r.key}: step {r.step_key!r} is a {step.type} step")
        for step in self.template.steps:
            if step.type == "robot" and not any(r.step_key == step.key for r in self.robots):
                out.append(f"robot step {step.key!r} has no robot definition")
        if len({r.key for r in self.robots}) != len(self.robots):
            out.append("robot keys repeat")
        nafath = steps.get(self.nafath_step) if self.nafath_step else None
        if self.nafath_step and (nafath is None or nafath.type != "human"):
            out.append(f"nafath_step {self.nafath_step!r} is not a human step of the template")
        if not self.extraction.document_name_ar:
            out.append("extraction.document_name_ar is empty")
        return out
