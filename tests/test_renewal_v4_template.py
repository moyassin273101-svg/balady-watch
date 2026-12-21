"""Template v4 of the Balady renewal (docs/features/renewal-v4-design.md §a, §b): the Masar
steps before v3's steps, the branches, and the owner's rule that no branch inside the
template jumps over an approval step."""
from dataclasses import replace

import pytest

from app.portals import AdapterError, register, unregister
from app.portals.adapters.balady import ADAPTER, BALADY_RENEWAL, BALADY_RENEWAL_V4
from app.portals.registry import template_def
from app.templates import END, StepDef, outcome_problems


def test_v4_is_the_masar_steps_then_v3_unchanged() -> None:
    assert ADAPTER.problems() == []
    assert template_def("balady_renewal") is BALADY_RENEWAL           # v3 stays the default
    assert template_def("balady_renewal", 4) is BALADY_RENEWAL_V4
    keys = [s.key for s in BALADY_RENEWAL_V4.steps]
    assert keys[:3] == ["masar_clearance_request", "masar_clearance_reply", "closure_decision"]
    assert [replace(s, seq=s.seq - 3) for s in BALADY_RENEWAL_V4.steps[3:]] == list(
        BALADY_RENEWAL.steps)
    reply, decision = BALADY_RENEWAL_V4.steps[1], BALADY_RENEWAL_V4.steps[2]
    assert dict(reply.next_by_outcome or ()) == {"no_closure": "submit_renewal",
                                                 "closure": "closure_decision"}
    assert dict(decision.next_by_outcome or ()) == {"transfer": END, "cancel": END}
    assert decision.type == "human" and decision.default_role == "licensing_manager"
    robots = {r.step_key: r for r in ADAPTER.robots}
    for step, action in (("masar_clearance_request", "masar_open_request"),
                         ("masar_clearance_reply", "masar_read_reply")):
        assert (robots[step].action, robots[step].mode, ADAPTER.account_of(robots[step])) == (
            action, "batch", "masar_main")


STEPS = (
    StepDef(1, "ask", "x", "human", outcomes=("a", "b"),
            next_by_outcome=(("a", "pay"), ("b", END))),
    StepDef(2, "approve", "x", "approval"),
    StepDef(3, "pay", "x", "human"),
)


def test_a_branch_that_jumps_over_an_approval_step_is_refused() -> None:
    assert outcome_problems(STEPS) == [
        "step ask: outcome a jumps over the approval step(s) approve"]
    assert outcome_problems((replace(STEPS[0], next_by_outcome=(("a", "approve"),
                                                                ("b", END))),
                             *STEPS[1:])) == []                     # to the approval: fine
    assert outcome_problems((replace(STEPS[0], next_by_outcome=(("a", END), ("b", END))),
                             *STEPS[1:])) == []                     # END skips nothing that runs


def test_the_adapter_refuses_a_v4_that_skips_the_fee_approval() -> None:
    bad = replace(BALADY_RENEWAL_V4, steps=tuple(
        replace(s, next_by_outcome=(("no_closure", "pay_sadad"),
                                    ("closure", "closure_decision")))
        if s.key == "masar_clearance_reply" else s for s in BALADY_RENEWAL_V4.steps))
    with pytest.raises(AdapterError, match="jumps over the approval step"):
        register(replace(ADAPTER, key="balady_bad", template_versions=(bad,)))
    unregister("balady_bad")
