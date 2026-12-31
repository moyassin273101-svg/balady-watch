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
    # Branching (docs/features/renewal-v4-design.md §b). `outcomes`: the closed list a
    # finished task of this step reports; `next_by_outcome`: outcome → the step key it
    # jumps to, or END to close the case. Both None = linear, as every step before v4.
    outcomes: tuple[str, ...] | None = None
    next_by_outcome: tuple[tuple[str, str], ...] | None = None
    # Stages (docs/features/renewal-stages-design.md §2). `stage`: the numbered milestone
    # this step belongs to (None = no stage: every template before v5, the closure decision).
    # `proof`: what must be stored before the step counts as finished (PROOF_KINDS); None =
    # the step needs none of its own.
    stage: int | None = None
    proof: tuple[str, ...] | None = None


# The target of next_by_outcome that closes the case (every step left is skipped).
END = "end"
# The step types a person or a robot finishes with an outcome (an approval decides
# approve/reject, an agent check has its own verdict).
OUTCOME_STEP_TYPES: tuple[str, ...] = ("human", "robot")
MAX_OUTCOME = 32


def outcome_problems(steps: tuple["StepDef", ...]) -> list[str]:
    """What is wrong with a template's branching: every outcome has a target, every target
    is END or a later step (no loops) that does not jump over an approval step, only
    human/robot steps branch."""
    problems: list[str] = []
    seq_of = {s.key: s.seq for s in steps}
    for s in steps:
        if s.outcomes is None and s.next_by_outcome is None:
            continue
        where = f"step {s.key}"
        if s.type not in OUTCOME_STEP_TYPES:
            problems.append(f"{where}: a {s.type} step cannot have outcomes")
        outcomes, targets = s.outcomes or (), dict(s.next_by_outcome or ())
        if not outcomes or len(set(outcomes)) != len(outcomes):
            problems.append(f"{where}: outcomes must be a non-empty list without repeats")
        if any(not o or len(o) > MAX_OUTCOME for o in outcomes):
            problems.append(f"{where}: an outcome is empty or longer than {MAX_OUTCOME}")
        if set(targets) != set(outcomes):
            problems.append(f"{where}: next_by_outcome must name every outcome once")
        for outcome, target in targets.items():
            if target != END and seq_of.get(target, 0) <= s.seq:
                problems.append(f"{where}: outcome {outcome} must jump forward, not to "
                                f"{target!r}")
            elif target != END:
                # owner rule (2026-12-20): a branch inside the template never jumps over an
                # approval step (END closes the case, so it skips nothing that runs).
                jumped = [x.key for x in steps if x.type == "approval"
                          and s.seq < x.seq < seq_of[target]]
                if jumped:
                    problems.append(f"{where}: outcome {outcome} jumps over the approval "
                                    f"step(s) {', '.join(jumped)}")
    return problems


# What a step's proof can be (app.services.stage_proof reads each kind from stored data).
PROOF_KINDS: tuple[str, ...] = (
    "masar_request_no", "masar_reply", "portal_request_no", "portal_screenshot",
    "nafath_reading", "lease_contract", "cd_certificate", "attach_confirmation",
    "fee_decision", "payment_receipt", "payment_status", "issued_status", "license_file",
    "new_expiry", "archive_record",
)


@dataclass(frozen=True)
class StageDef:
    """A fixed, numbered milestone of a staged template: a view over its steps."""
    no: int
    key: str                       # stable id the UI addresses the stage by
    name: str                      # Arabic label


def stage_problems(steps: tuple[StepDef, ...], stages: tuple[StageDef, ...]) -> list[str]:
    """What is wrong with a template's stages: numbers 1..n without gaps, unique keys, every
    stage has a step, steps name a known stage in a non-decreasing order, known proof kinds."""
    problems: list[str] = []
    numbers = [g.no for g in stages]
    if numbers != list(range(1, len(stages) + 1)):
        problems.append("stages must be numbered 1..n in order")
    if len({g.key for g in stages}) != len(stages):
        problems.append("stage keys repeat")
    seen = 0
    for s in sorted(steps, key=lambda s: s.seq):
        unknown = [k for k in (s.proof or ()) if k not in PROOF_KINDS]
        if unknown:
            problems.append(f"step {s.key}: unknown proof kind(s) {', '.join(unknown)}")
        if s.stage is None:
            if s.proof:
                problems.append(f"step {s.key}: a proof needs a stage")
            continue
        if s.stage not in numbers:
            problems.append(f"step {s.key}: no stage {s.stage}")
        elif s.stage < seen:
            problems.append(f"step {s.key}: stage {s.stage} comes after stage {seen}")
        seen = max(seen, s.stage)
    empty = [g.key for g in stages if all(s.stage != g.no for s in steps)]
    if empty:
        problems.append(f"stage(s) without a step: {', '.join(empty)}")
    return problems


# The situations that can open a case (owner, 2026-12-14). The list is code: an admin links
# each situation of a kind to a template and a robot (case_triggers), and cannot invent one.
EXPIRING, SUSPENDED, CANCELLED = "expiring", "suspended", "cancelled"
# Of a violation of the license (owner, 2026-12-31): a person opens the case with a button
# (app.services.violation_cases); the daily check and a status change never do.
UNPAID_FINE, OBJECTION = "unpaid_fine", "objection"
VIOLATION_TRIGGERS: tuple[str, ...] = (UNPAID_FINE, OBJECTION)
TRIGGERS: tuple[str, ...] = (EXPIRING, SUSPENDED, CANCELLED, *VIOLATION_TRIGGERS)
TRIGGER_LABELS_AR: dict[str, str] = {
    EXPIRING: "اقتراب الانتهاء (90 يومًا أو أقل)", SUSPENDED: "رخصة موقوفة",
    CANCELLED: "رخصة ملغاة", UNPAID_FINE: "غرامة مخالفة غير مسددة",
    OBJECTION: "مخالفة قابلة للاعتراض",
}


@dataclass(frozen=True)
class TemplateDef:
    kind: str
    asset_kind: str
    name: str
    version: int
    steps: tuple[StepDef, ...]
    trigger: str = EXPIRING        # the situation this template handles (one of TRIGGERS)
    # A staged template (v5): its milestones, and the steps of the default version whose
    # robots a tenant must also have before it may switch to this version.
    stages: tuple[StageDef, ...] = ()
    switch_robot_steps: tuple[str, ...] = ()


# A case opens when an asset of a kind with a template has this many days left or fewer.
RENEWAL_WINDOW_DAYS = 90
