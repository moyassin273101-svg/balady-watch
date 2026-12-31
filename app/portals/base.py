"""The Portal Adapter: everything the platform needs to know about one government portal
(Balady, Salama, the Commercial Register, ...), in one place. The core reads adapters from
app.portals.registry and never names a portal. See docs/ADDING_A_PORTAL.md.
"""
import re
from dataclasses import dataclass, field

from app.templates import (
    EXPIRING,
    TRIGGERS,
    VIOLATION_TRIGGERS,
    TemplateDef,
    outcome_problems,
    stage_problems,
)

ROBOT_ACTIONS: tuple[str, ...] = (       # same list as app.models.robots (DB constraint)
    "submit_renewal", "check_status", "verify_payment", "download_license",
    "lift_suspension", "reissue_license",   # in the contract, no robot implements them yet
    "masar_open_request", "masar_read_reply",   # batch robots (MASAR_ROBOT_CONTRACT.md)
    "read_nafath_status", "attach_documents",   # renewal v5; no robot implements them yet
)
ROBOT_MODES: tuple[str, ...] = ("attended", "batch")   # within app.models.robots' list
_KEY = re.compile(r"^[a-z][a-z0-9_]{1,62}$")


@dataclass(frozen=True)
class AccountSpec:
    """A portal login the robots use (credentials stay in Orchestrator). The adapter's
    `account` is created for every tenant; an extra account (e.g. Masar) only by an admin."""
    key: str                         # portal_accounts.key, e.g. "balady_main"
    name_ar: str
    credential_asset: str            # Orchestrator credential asset name
    portal: str | None = None        # portal_accounts.portal; None = the adapter's key


@dataclass(frozen=True)
class RobotSpec:
    """One robot definition: the UiPath process behind a template step."""
    key: str                         # robot_definitions.key, e.g. "balady_submit_renewal"
    name_ar: str
    action: str                      # one of ROBOT_ACTIONS (the robot contract's actions)
    step_key: str                    # the template step it serves (robot or agent_check)
    process_name: str                # UiPath process (attended: started by Robot JS)
    account_key: str | None = None   # one of the adapter's accounts; None = its `account`
    mode: str = "attended"           # one of ROBOT_MODES (batch: pulls its work, §c)
    # False: seeded inactive (no UiPath process implements the action yet); an admin
    # activates it when the robot is delivered.
    seed_active: bool = True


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
    # Other versions of the renewal template (same kind): a tenant runs one of them (PR 4's
    # per-tenant switch); `template` is the default. Robots may serve a step of any version.
    template_versions: tuple[TemplateDef, ...] = field(default=())
    extra_accounts: tuple[AccountSpec, ...] = field(default=())
    robots: tuple[RobotSpec, ...] = field(default=())
    extraction: ExtractionSpec = field(default_factory=lambda: ExtractionSpec(""))
    # The human step "approve Nafath" (optional): opened for the account's Nafath owner as
    # soon as a robot reports login_nafath_requested (app/services/nafath.py).
    nafath_step: str | None = None
    # Templates of the other situations of this kind (suspended, cancelled): one robot step,
    # then a person's step that also carries the work when no robot is linked. Which one
    # runs, and with which robot, is the admin's link (case_triggers), not this file. A
    # violation's situations (unpaid fine, objection) have persons' steps only.
    situation_templates: tuple[TemplateDef, ...] = field(default=())

    @property
    def templates(self) -> tuple[TemplateDef, ...]:
        """The default renewal version and the situation templates."""
        return (self.template, *self.situation_templates)

    @property
    def renewal_versions(self) -> tuple[TemplateDef, ...]:
        return (self.template, *self.template_versions)

    @property
    def all_templates(self) -> tuple[TemplateDef, ...]:
        """Every template of every version."""
        return (*self.renewal_versions, *self.situation_templates)

    @property
    def accounts(self) -> tuple[AccountSpec, ...]:
        return (self.account, *self.extra_accounts)

    def account_of(self, robot: RobotSpec) -> str:
        """The portal account key a robot runs on."""
        return robot.account_key or self.account.key

    def account_portal(self, account: AccountSpec) -> str:
        return account.portal or self.key

    def _version_problems(self) -> list[str]:
        out: list[str] = []
        versions = [t.version for t in self.renewal_versions]
        if len(set(versions)) != len(versions):
            out.append(f"template {self.template.kind} repeats a version")
        for t in self.template_versions:
            if (t.kind, t.asset_kind, t.trigger) != (self.template.kind, self.asset_kind,
                                                     EXPIRING):
                out.append(f"template version {t.kind} v{t.version} must be another version "
                           f"of {self.template.kind}")
            keys, seqs = [s.key for s in t.steps], [s.seq for s in t.steps]
            if len(set(keys)) != len(keys) or len(set(seqs)) != len(seqs):
                out.append(f"template {t.kind} v{t.version} repeats a step key or seq")
            out += [f"template {t.kind} v{t.version}: {p}"
                    for p in outcome_problems(t.steps) + stage_problems(t.steps, t.stages)]
            unknown = [k for k in t.switch_robot_steps if k not in keys]
            if unknown:
                out.append(f"template {t.kind} v{t.version}: switch_robot_steps names "
                           f"{', '.join(unknown)}")
        keys = [a.key for a in self.accounts]
        if len(set(keys)) != len(keys):
            out.append("account keys repeat")
        return out

    def _robot_problems(self) -> list[str]:
        out: list[str] = []
        steps = {s.key: s for t in self.renewal_versions for s in t.steps}
        accounts = {a.key for a in self.accounts}
        for r in self.robots:
            step = steps.get(r.step_key)
            if r.action not in ROBOT_ACTIONS:
                out.append(f"robot {r.key}: unknown action {r.action!r} "
                           f"(one of {', '.join(ROBOT_ACTIONS)})")
            if r.mode not in ROBOT_MODES:
                out.append(f"robot {r.key}: unknown mode {r.mode!r}")
            if self.account_of(r) not in accounts:
                out.append(f"robot {r.key}: account {self.account_of(r)!r} is not the "
                           "adapter's")
            if step is None:
                out.append(f"robot {r.key}: no step {r.step_key!r} in the template")
            elif step.type not in ("robot", "agent_check"):
                out.append(f"robot {r.key}: step {r.step_key!r} is a {step.type} step")
        for step in steps.values():
            if step.type == "robot" and not any(r.step_key == step.key for r in self.robots):
                out.append(f"robot step {step.key!r} has no robot definition")
        if len({r.key for r in self.robots}) != len(self.robots):
            out.append("robot keys repeat")
        return out

    def _situation_problems(self) -> list[str]:
        out: list[str] = []
        if self.template.trigger != EXPIRING:
            out.append(f"template {self.template.kind} must handle {EXPIRING!r}")
        for t in self.situation_templates:
            keys, seqs = [s.key for s in t.steps], [s.seq for s in t.steps]
            robots = [s for s in sorted(t.steps, key=lambda s: s.seq) if s.type == "robot"]
            if t.asset_kind != self.asset_kind:
                out.append(f"template {t.kind} is for {t.asset_kind!r}, not {self.asset_kind!r}")
            if t.trigger not in TRIGGERS or t.trigger == EXPIRING:
                out.append(f"template {t.kind}: situation {t.trigger!r} is not allowed here")
            if len(set(keys)) != len(keys) or len(set(seqs)) != len(seqs):
                out.append(f"template {t.kind} repeats a step key or seq")
            if t.trigger in VIOLATION_TRIGGERS:
                if any(s.type != "human" or not s.default_role or not s.requires_evidence
                       for s in t.steps) or not t.steps:
                    out.append(f"template {t.kind}: every step is a person's, with a role and "
                               "evidence")
            elif len(robots) != 1 or robots[0].key not in ROBOT_ACTIONS:
                out.append(f"template {t.kind} needs exactly one robot step, named after "
                           "its robot action")
            elif not any(s.type == "human" and s.seq > robots[0].seq for s in t.steps):
                out.append(f"template {t.kind} needs a person's step after its robot step")
        kinds = [t.kind for t in self.templates]
        if len(set(kinds)) != len(kinds):
            out.append("template kinds repeat")
        return out

    def problems(self) -> list[str]:
        """What is wrong with this adapter on its own (empty = valid)."""
        out: list[str] = (self._situation_problems() + self._version_problems()
                          + self._robot_problems())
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
        for t in self.templates:
            out += [f"template {t.kind}: {p}" for p in outcome_problems(t.steps)]
        nafath = steps.get(self.nafath_step) if self.nafath_step else None
        if self.nafath_step and (nafath is None or nafath.type != "human"):
            out.append(f"nafath_step {self.nafath_step!r} is not a human step of the template")
        if not self.extraction.document_name_ar:
            out.append("extraction.document_name_ar is empty")
        return out
