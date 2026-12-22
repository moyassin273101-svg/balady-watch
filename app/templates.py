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
