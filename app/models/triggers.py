"""Case triggers: which case template, and which robot, runs for which license situation.
The situations (app.templates.TRIGGERS) and the templates are code; the LINK is this table,
managed by the tenant's admin (owner, 2026-12-14)."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from app.db import Base
from app.models.cases import _in
from app.models.tenancy import TenantScoped
from app.templates import TRIGGERS
from app.timeutil import utc_now


class CaseTrigger(TenantScoped, Base):
    """One row per asset kind and situation. No row, or `enabled` false: no case opens (the
    alert still fires; a violation's case cannot be opened with the button either). A change affects new cases only: a case keeps its own template and
    robot (cases.template_id, cases.robot_definition_id)."""
    __tablename__ = "case_triggers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_kind", "trigger",
                         name="uq_case_triggers_tenant_id_asset_kind_trigger"),
        CheckConstraint(_in("trigger", TRIGGERS), name="trigger"),
    )
    id = Column(Integer, primary_key=True)
    asset_kind = Column(String(64), nullable=False)
    trigger = Column(String(16), nullable=False)
    template_key = Column(String(64), nullable=False)       # a TemplateDef.kind of the kind
    robot_definition_id = Column(Integer, ForeignKey("robot_definitions.id"))
    enabled = Column(Boolean, nullable=False, default=False)
    updated_by = Column(Integer, ForeignKey("users.id"))    # null: the system's default row
    updated_at = Column(DateTime, nullable=False, default=utc_now)
