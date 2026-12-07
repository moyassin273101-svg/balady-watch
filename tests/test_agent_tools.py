"""The Renewal Agent's tool registry (DESIGN §2 "حدود الـ Agent"): exactly five tools, and
never one that pays, accepts terms, approves or deletes."""
from typing import Any

import pytest
from pydantic_ai.models.test import TestModel

from agents.renewal import tools
from agents.renewal.agent import build_agent
from app.services import agent_checks
from app.services.agent_steps import TOOL_LABELS

# Written out on purpose: adding, renaming or removing an agent tool must fail here first,
# and the change then needs the owner's decision (docs/DECISIONS.md).
EXPECTED = {"read_asset", "read_documents", "check_dependencies", "request_robot_run",
            "create_human_task"}


def _named(name: str) -> Any:
    async def tool(ctx: Any) -> dict[str, Any]:
        return {}
    tool.__name__ = name
    return tool


def test_registry_is_exactly_the_five_allowed_tools() -> None:
    names = [t.__name__ for t in tools.TOOLS]
    assert set(names) == EXPECTED == set(tools.ALLOWED_TOOLS)
    assert len(names) == len(EXPECTED)
    assert EXPECTED <= set(TOOL_LABELS)            # each has an Arabic label for the panel
    tools.check_registry()


def test_no_registered_tool_pays_accepts_terms_or_deletes() -> None:
    for name in (t.__name__ for t in tools.TOOLS):
        assert not tools.FORBIDDEN.search(name), name


@pytest.mark.parametrize("name", [
    "pay_fees", "pay_sadad", "submit_payment", "accept_terms", "agree_to_declaration",
    "approve_fees", "delete_document", "remove_task", "cancel_case", "sign_declaration"])
def test_forbidden_tool_is_refused_when_the_agent_is_built(
        name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "TOOLS", (*tools.TOOLS, _named(name)))
    with pytest.raises(tools.ForbiddenToolError):
        tools.check_registry(tools.TOOLS)
    monkeypatch.setattr("agents.renewal.agent.TOOLS", tools.TOOLS)
    with pytest.raises(tools.ForbiddenToolError):
        build_agent()


def test_unlisted_tool_is_refused_even_with_a_harmless_name() -> None:
    with pytest.raises(tools.ForbiddenToolError):
        tools.check_registry((*tools.TOOLS, _named("send_report")))
    with pytest.raises(tools.ForbiddenToolError):
        tools.check_registry(tools.TOOLS[:-1])


def test_the_model_is_offered_only_the_registry() -> None:
    """What the model actually receives, not just what the registry says."""
    model = TestModel(call_tools=[])
    build_agent().run_sync("{}", model=model, deps=None)   # no tool is called
    offered = {t.name for t in model.last_model_request_parameters.function_tools}
    assert offered == EXPECTED


def test_agent_service_has_no_payment_or_delete_use_case() -> None:
    """The DB use cases behind the tools: nothing there pays, accepts or deletes either."""
    public = [n for n, v in vars(agent_checks).items()
              if callable(v) and not n.startswith("_")
              and getattr(v, "__module__", "") == agent_checks.__name__]
    assert public and not [n for n in public if tools.FORBIDDEN.search(n)]
