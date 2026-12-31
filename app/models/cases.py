"""Renewal cases (DESIGN §2, §9): workflow templates, their steps, cases and tasks.

A Case is the renewal of one asset and follows one template; a Task is one template step
being worked on (by a robot, a person or the agent). State values are published in the API
contract (docs/API_CONTRACT_P2.md).
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    ColumnElement,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
    column,
    text,
)
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.tenancy import TenantScoped
from app.templates import EXPIRING, TRIGGERS, VIOLATION_TRIGGERS
from app.timeutil import utc_now

STEP_TYPES: tuple[str, ...] = ("robot", "human", "approval", "agent_check")

CASE_STATES: tuple[str, ...] = (
    "open", "in_progress", "waiting_human", "escalated", "closed", "cancelled",
)
# A case in one of these states still runs; at most one per license (or violation) and
# situation (partial unique indexes).
ACTIVE_CASE_STATES: tuple[str, ...] = ("open", "in_progress", "waiting_human", "escalated")

TASK_STATES: tuple[str, ...] = (
    "pending", "assigned", "submitted", "checking", "done", "rejected", "escalated",
    "cancelled", "skipped",
)
# Not finished yet: the case's current step is its open task with the lowest seq.
# Changing this list changes the uq_tasks_open_step predicate: it needs a new migration
# (0012 keeps a frozen copy; tests/test_task_guard.py compares them).
OPEN_TASK_STATES: tuple[str, ...] = (
    "pending", "assigned", "submitted", "checking", "rejected", "escalated",
)
# Waiting on the assignee (counts for overdue / waiting-on-humans).
ACTIONABLE_TASK_STATES: tuple[str, ...] = ("assigned", "rejected", "escalated")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _one_running(name: str, key: str, about: ColumnElement[bool]) -> Index:
    where = and_(about, column("state").in_(ACTIVE_CASE_STATES))
    return Index(name, "tenant_id", key, "trigger", unique=True, sqlite_where=where,
                 postgresql_where=where)


class WorkflowTemplate(TenantScoped, Base):
    __tablename__ = "workflow_templates"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "version",
                         name="uq_workflow_templates_tenant_id_kind_version"),
    )
    id = Column(Integer, primary_key=True)
    kind = Column(String(64), nullable=False)            # e.g. "balady_renewal"
    asset_kind = Column(String(64), nullable=False)      # assets.kind it renews
    name = Column(String, nullable=False)                # Arabic label
    version = Column(Integer, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)
    steps = relationship("TemplateStep", back_populates="template",
                         order_by="TemplateStep.seq")


class TemplateStep(TenantScoped, Base):
    __tablename__ = "template_steps"
    __table_args__ = (
        UniqueConstraint("template_id", "seq", name="uq_template_steps_template_id_seq"),
        UniqueConstraint("template_id", "key", name="uq_template_steps_template_id_key"),
        CheckConstraint(_in("type", STEP_TYPES), name="type"),
    )
    id = Column(Integer, primary_key=True)
    template_id = Column(Integer, ForeignKey("workflow_templates.id"), nullable=False)
    seq = Column(Integer, nullable=False)
    key = Column(String(64), nullable=False)             # stable id, e.g. "submit_renewal"
    name = Column(String, nullable=False)                # Arabic label
    type = Column(String(16), nullable=False)            # one of STEP_TYPES
    default_role = Column(String(64))                    # roles.key, NULL for robot/agent
    sla_minutes = Column(Integer)                        # NULL = no SLA
    requires_evidence = Column(Boolean, nullable=False, default=False)
    check_strategy = Column(String(64))                  # how agent_check verifies
    outcomes = Column(JSON)                              # list[str]; NULL = no branching
    next_by_outcome = Column(JSON)                       # {outcome: step key | "end"}
    stage = Column(Integer)                              # stage number; NULL = no stage
    proof = Column(JSON)                                 # list[str] of proof kinds; NULL = none
    template = relationship("WorkflowTemplate", back_populates="steps")


class Case(TenantScoped, Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(_in("state", CASE_STATES), name="state"),
        CheckConstraint(_in("trigger", TRIGGERS), name="trigger"),
        # About a violation exactly when the situation is a violation's.
        CheckConstraint(f"(violation_id IS NOT NULL) = ({_in('trigger', VIOLATION_TRIGGERS)})",
                        name="violation"),
        # One running case per license and situation, and one per violation and situation (a
        # license may have several violations).
        _one_running("uq_cases_active_asset_trigger", "asset_id",
                     column("violation_id").is_(None)),
        _one_running("uq_cases_active_violation_trigger", "violation_id",
                     column("violation_id").is_not(None)),
    )
    id = Column(Integer, primary_key=True)
    # Always set: the license gives the case its branch, so its scope and its assignees.
    asset_id = Column(Integer, ForeignKey("assets.id"), nullable=False, index=True)
    violation_id = Column(Integer, ForeignKey("violations.id"), index=True)
    template_id = Column(Integer, ForeignKey("workflow_templates.id"), nullable=False,
                         index=True)
    # The situation that opened the case, and the robot linked to it at that moment: a
    # later change of the admin's link (case_triggers) does not reach a running case.
    trigger = Column(String(16), nullable=False, default=EXPIRING, server_default=EXPIRING)
    robot_definition_id = Column(Integer, ForeignKey("robot_definitions.id"))
    temporal_workflow_id = Column(String(128))           # set from P2.4
    state = Column(String(16), nullable=False, default="open")
    opened_at = Column(DateTime, nullable=False, default=utc_now)
    closed_at = Column(DateTime)
    # Set when a step's outcome ended the case (renewal-v4 §b): no renewed license expected.
    outcome = Column(String(32))
    # Stage 3's proof entered by hand (renewal stages design §7); the robot's is in its run.
    portal_request_no = Column(String(64))
    portal_submitted_at = Column(DateTime)
    asset = relationship("Asset")
    violation = relationship("Violation")
    template = relationship("WorkflowTemplate")
    tasks = relationship("Task", back_populates="case", order_by="Task.id")

    @property
    def ref(self) -> str:
        """Display number (DESIGN §5), computed from the id and never stored."""
        return case_ref(self.id)


def case_ref(case_id: int) -> str:
    return f"BW-CASE-{case_id:06d}"


class Task(TenantScoped, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(_in("state", TASK_STATES), name="state"),
        # At most one open task per step of a case: an overlapping engine retry cannot
        # start the same step twice (step_case re-reads on the conflict).
        Index("uq_tasks_open_step", "case_id", "step_id", unique=True,
              sqlite_where=text(_in("state", OPEN_TASK_STATES)),
              postgresql_where=text(_in("state", OPEN_TASK_STATES))),
    )
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    step_id = Column(Integer, ForeignKey("template_steps.id"), nullable=False, index=True)
    assignee_id = Column(Integer, ForeignKey("users.id"), index=True)
    state = Column(String(16), nullable=False, default="pending")
    assigned_at = Column(DateTime)
    due_at = Column(DateTime)
    completed_by = Column(Integer, ForeignKey("users.id"))
    completed_at = Column(DateTime)
    note = Column(Text)
    evidence_file_id = Column(Integer)                   # documents.id (FK from P2.5)
    check_result = Column(JSON)                          # last agent_check verdict
    attempts = Column(Integer, nullable=False, default=0)
    # SLA reminders done: 0 none, 1 reminder (50%), 2 overdue (100%), 3 escalated (150%).
    sla_stage = Column(Integer, nullable=False, default=0, server_default="0")
    check_claimed_at = Column(DateTime)                  # an agent check is running (lease)
    outcome = Column(String(32))                         # one of its step's outcomes
    # Batch robots (renewal v4 §c): the lease of a daily robot's work call.
    batch_claim_id = Column(String(40), index=True)
    batch_claimed_until = Column(DateTime)
    batch_request_key = Column(String(64))
    batch_client_id = Column(Integer, ForeignKey("robot_clients.id"), index=True)   # who holds the lease
    batch_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, nullable=False, default=utc_now)
    case = relationship("Case", back_populates="tasks")
    step = relationship("TemplateStep")
    assignee = relationship("User", foreign_keys=[assignee_id])
    completer = relationship("User", foreign_keys=[completed_by])
