"""Robot definitions as the core reads them: which robot serves a template step, the robot
steps an admin may attach a robot to, and what the last runs reported about versions.

A definition belongs to a portal through its account (portal_accounts.portal = the Portal
Adapter's key), and serves one step of that adapter's template. Rows are admin-managed
(app.services.robot_registry); adapters only seed the defaults.
"""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RobotDefinition, RobotRun
from app.portals.base import ROBOT_ACTIONS, PortalAdapter
from app.portals.registry import adapters as portal_adapters
from app.templates import StepDef
from orchestrator.contract import ROBOT_CONTRACT_VERSION

# Finished by the platform, not by a robot result: they say nothing about the robot's version.
NO_RESULT_CODES: tuple[str, ...] = ("TAB_CLOSED", "LOCK_TIMEOUT")


def is_robot_step(step: StepDef) -> bool:
    """A step a robot can serve: a robot step, or an agent check that runs a robot
    (check_strategy "robot_…", e.g. Balady's verify_payment)."""
    return step.type == "robot" or (step.type == "agent_check"
                                    and (step.check_strategy or "").startswith("robot_"))


def default_action(adapter: PortalAdapter, step: StepDef) -> str | None:
    """The contract action for a step: the adapter's own robot for it, else the step key
    when it names an action."""
    spec = next((r for r in adapter.robots if r.step_key == step.key), None)
    if spec is not None:
        return spec.action
    return step.key if step.key in ROBOT_ACTIONS else None


def robot_steps() -> list[dict[str, Any]]:
    """Every step a robot can serve, per adapter template (the admin screen's dropdown)."""
    return [{"template_kind": a.template.kind, "template_name_ar": a.template.name,
             "step_key": s.key, "step_name_ar": s.name, "step_type": s.type,
             "account_key": a.account.key, "action": default_action(a, s)}
            for a in portal_adapters() for s in a.template.steps if is_robot_step(s)]


def adapter_for_account(portal: str) -> PortalAdapter | None:
    return next((a for a in portal_adapters() if a.key == portal), None)


def definitions_by_step(session: Session, tid: str,
                        template_kind: str) -> dict[str, RobotDefinition]:
    """{step key: active robot definition} for one template: the definitions on its
    adapter's account (two portals may both have a "submit_renewal" step)."""
    adapter = next((a for a in portal_adapters() if a.template.kind == template_kind), None)
    if adapter is None:
        return {}
    steps = {s.key for s in adapter.template.steps if is_robot_step(s)}
    rows = session.scalars(select(RobotDefinition).where(
        RobotDefinition.tenant_id == tid, RobotDefinition.is_active.is_(True),
        RobotDefinition.account_key == adapter.account.key).order_by(RobotDefinition.id))
    return {d.step_key: d for d in rows if d.step_key in steps}


def version_warning(contract: str | None) -> str | None:
    """Arabic warning about the contract version of the robot's last result."""
    if contract is None:
        return (f"آخر نتيجة من هذا الروبوت لم تتضمن out_ContractVersion. حدّث الروبوت "
                f"لإصدار العقد {ROBOT_CONTRACT_VERSION}؛ سيصبح إلزاميًا قريبًا")
    if contract != str(ROBOT_CONTRACT_VERSION):
        return (f"آخر نتيجة كانت بإصدار عقد {contract} والمنصة تعمل بالإصدار "
                f"{ROBOT_CONTRACT_VERSION}: لن تُسجَّل نتائجه حتى يُحدَّث")
    return None


def version_info(session: Session, tid: str, d: RobotDefinition) -> dict[str, Any]:
    """The robot version that ran last, and the contract version of its last result."""
    runs = select(RobotRun).where(RobotRun.tenant_id == tid,
                                  RobotRun.robot_definition_id == d.id)
    versioned = session.scalars(runs.where(RobotRun.robot_version.is_not(None))
                                .order_by(RobotRun.id.desc())).first()
    result = session.scalars(runs.where(
        RobotRun.status.in_(("done", "failed")),
        RobotRun.error_code.is_(None) | RobotRun.error_code.not_in(NO_RESULT_CODES))
        .order_by(RobotRun.id.desc())).first()
    contract = result.contract_version if result else None
    return {"last_robot_version": versioned.robot_version if versioned else None,
            "last_contract_version": contract,
            "contract_warning": version_warning(contract) if result else None}
