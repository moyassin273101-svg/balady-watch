"""Write the code-defined templates (one per Portal Adapter, app.portals) into
workflow_templates/template_steps."""
from sqlalchemy.orm import Session

from app.models import TemplateStep, WorkflowTemplate
from app.portals.registry import templates
from app.templates import StepDef, TemplateDef
from app.tenancy import current_tenant


class TemplateMismatchError(RuntimeError):
    """A stored template version differs from its code definition (bump `version`)."""


def _step_fields(step: TemplateStep) -> tuple:
    return (step.seq, step.key, step.name, step.type, step.default_role, step.sla_minutes,
            bool(step.requires_evidence), step.check_strategy, step.outcomes,
            step.next_by_outcome, step.stage, step.proof)


def _branching(s: StepDef) -> tuple[list[str] | None, dict[str, str] | None]:
    """The step's outcomes and targets as stored (JSON list and map; None when linear)."""
    return (list(s.outcomes) if s.outcomes is not None else None,
            dict(s.next_by_outcome) if s.next_by_outcome is not None else None)


def _proof(s: StepDef) -> list[str] | None:
    return list(s.proof) if s.proof else None


def _deactivate_others(session: Session, tid: str, kind: str) -> None:
    """Every active template of this kind for the tenant becomes inactive (new cases use
    the one about to be activated); running cases keep the template they started on."""
    for old in (session.query(WorkflowTemplate)
                .filter_by(tenant_id=tid, kind=kind, is_active=True)):
        old.is_active = False  # type: ignore[assignment]  # running cases keep theirs


def ensure_template(session: Session, definition: TemplateDef,
                    tenant_id: str | None = None) -> WorkflowTemplate:
    """The stored row for this template version, created from the definition if missing.
    A stored version is never rewritten: cases point at it. Changing the steps needs a new
    `version` in app.templates, otherwise this raises. Flushes."""
    tid = current_tenant(tenant_id)
    tpl = (session.query(WorkflowTemplate)
           .filter_by(tenant_id=tid, kind=definition.kind, version=definition.version)
           .one_or_none())
    expected = [(s.seq, s.key, s.name, s.type, s.default_role, s.sla_minutes,
                 s.requires_evidence, s.check_strategy, *_branching(s), s.stage, _proof(s))
                for s in definition.steps]
    if tpl is not None:
        stored = [_step_fields(s) for s in sorted(tpl.steps, key=lambda s: s.seq)]
        if stored != expected:
            raise TemplateMismatchError(
                f"template {definition.kind} v{definition.version} differs from the database; "
                "bump its version in app/templates.py")
        if not tpl.is_active:          # the tenant went back to this version (case_settings)
            _deactivate_others(session, tid, definition.kind)
            tpl.is_active = True  # type: ignore[assignment]
            session.flush()
        return tpl
    _deactivate_others(session, tid, definition.kind)
    tpl = WorkflowTemplate(tenant_id=tid, kind=definition.kind,
                           asset_kind=definition.asset_kind, name=definition.name,
                           version=definition.version, is_active=True)
    session.add(tpl)
    session.flush()
    for s in definition.steps:
        outcomes, targets = _branching(s)
        session.add(TemplateStep(tenant_id=tid, template_id=tpl.id, seq=s.seq, key=s.key,
                                 name=s.name, type=s.type, default_role=s.default_role,
                                 sla_minutes=s.sla_minutes,
                                 requires_evidence=s.requires_evidence,
                                 check_strategy=s.check_strategy, outcomes=outcomes,
                                 next_by_outcome=targets, stage=s.stage, proof=_proof(s)))
    session.flush()
    session.refresh(tpl)
    return tpl


def ensure_templates(session: Session, tenant_id: str | None = None) -> list[WorkflowTemplate]:
    """Every registered adapter's template, stored. Flushes."""
    return [ensure_template(session, d, tenant_id) for d in templates()]
