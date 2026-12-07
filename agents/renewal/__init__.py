"""The Renewal Agent (DESIGN §2, §8): verifies a step of a renewal case with a fixed set of
tools and records every decision as an Agent Step.

    run_check(session, task_id)   the entry point (a Temporal activity from P2.4)
    tools.TOOLS                   the whole tool registry: five tools, no payment, no
                                  accepted terms, no delete (tests/test_agent_tools.py)
"""
from agents.renewal.runner import CheckOutcome, run_check

__all__ = ["CheckOutcome", "run_check"]
