"""RPA Bridge data (DESIGN §9, P2.2): portal accounts, robot definitions, robot runs and
their steps, and the case documents a run uploads.

One run at a time per portal account (the account lock) and one active run per task are
partial unique indexes. Values are published in docs/API_CONTRACT_P2.md and
docs/rpa/BALADY_ROBOT_CONTRACT.md.
"""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship

from app.db import Base
from app.models.cases import _in
from app.models.tenancy import TenantScoped
from app.timeutil import utc_now

ROBOT_ACTIONS: tuple[str, ...] = (
    "submit_renewal", "check_status", "verify_payment", "download_license",
    "lift_suspension", "reissue_license",   # in the contract, no robot implements them yet
    "masar_open_request", "masar_read_reply",   # daily batch robots (renewal v4 §c)
    "read_nafath_status", "attach_documents",   # renewal v5; no robot implements them yet
)
ROBOT_MODES: tuple[str, ...] = ("attended", "unattended", "batch")
ROBOT_PROVIDERS: tuple[str, ...] = ("uipath", "mock")
RUN_STATUSES: tuple[str, ...] = (
    "queued", "ready", "running", "done", "failed", "expired", "cancelled",
)
# Holds the portal account (at most one per account).
LOCK_STATUSES: tuple[str, ...] = ("ready", "running")
# Not finished (at most one per task).
ACTIVE_RUN_STATUSES: tuple[str, ...] = ("queued", "ready", "running")
STEP_STATUSES: tuple[str, ...] = ("queued", "running", "success", "failed")


class PortalAccount(TenantScoped, Base):
    __tablename__ = "portal_accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_portal_accounts_tenant_id_key"),
    )
    id = Column(Integer, primary_key=True)
    key = Column(String(64), nullable=False)               # "balady_main"
    display_name_ar = Column(String, nullable=False)
    portal = Column(String(32), nullable=False)            # "balady"
    credential_asset = Column(String(128), nullable=False)  # Orchestrator asset name
    nafath_owner_user_id = Column(Integer, ForeignKey("users.id"))     # admin setting
    robot_operator_user_id = Column(Integer, ForeignKey("users.id"))   # admin setting
    created_at = Column(DateTime, nullable=False, default=utc_now)
    nafath_owner = relationship("User", foreign_keys=[nafath_owner_user_id])
    robot_operator = relationship("User", foreign_keys=[robot_operator_user_id])


class RobotDefinition(TenantScoped, Base):
    __tablename__ = "robot_definitions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "key", name="uq_robot_definitions_tenant_id_key"),
        # A process may serve several actions (one REFramework project), each once.
        UniqueConstraint("tenant_id", "uipath_process_name", "action",
                         name="uq_robot_definitions_tenant_id_process_action"),
        # One active robot per step of an account (the button runs exactly one).
        Index("uq_robot_definitions_active_step", "tenant_id", "account_key", "step_key",
              unique=True, sqlite_where=text("is_active"),
              postgresql_where=text("is_active")),
        CheckConstraint(_in("action", ROBOT_ACTIONS), name="action"),
        CheckConstraint(_in("mode", ROBOT_MODES), name="mode"),
        CheckConstraint(_in("provider", ROBOT_PROVIDERS), name="provider"),
    )
    id = Column(Integer, primary_key=True)
    key = Column(String(64), nullable=False)               # "balady_submit_renewal"
    # Admin-managed (/admin/robot-definitions); adapters only seed missing ones.
    display_name_ar = Column(String, nullable=False)
    uipath_process_name = Column(String(128), nullable=False)
    action = Column(String(32), nullable=False)
    mode = Column(String(16), nullable=False, default="attended")
    provider = Column(String(16), nullable=False, default="mock")
    step_key = Column(String(64), nullable=False)          # template_steps.key it serves
    account_key = Column(String(64), nullable=False)       # portal_accounts.key
    is_active = Column(Boolean, nullable=False, default=True)


class RobotRun(TenantScoped, Base):
    __tablename__ = "robot_runs"
    __table_args__ = (
        CheckConstraint(_in("status", RUN_STATUSES), name="status"),
        CheckConstraint(_in("action", ROBOT_ACTIONS), name="action"),
        CheckConstraint(_in("mode", ROBOT_MODES), name="mode"),
        CheckConstraint(_in("provider", ROBOT_PROVIDERS), name="provider"),
        # The account lock: one ready/running run per portal account.
        Index("uq_robot_runs_account_lock", "portal_account_id", unique=True,
              sqlite_where=text(_in("status", LOCK_STATUSES)),
              postgresql_where=text(_in("status", LOCK_STATUSES))),
        # One unfinished run per task.
        Index("uq_robot_runs_active_task", "task_id", unique=True,
              sqlite_where=text(_in("status", ACTIVE_RUN_STATUSES)),
              postgresql_where=text(_in("status", ACTIVE_RUN_STATUSES))),
        Index("ix_robot_runs_account_status", "portal_account_id", "status", "id"),
    )
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False, index=True)
    robot_definition_id = Column(Integer, ForeignKey("robot_definitions.id"), nullable=False)
    portal_account_id = Column(Integer, ForeignKey("portal_accounts.id"), nullable=False)
    action = Column(String(32), nullable=False)
    mode = Column(String(16), nullable=False)
    provider = Column(String(16), nullable=False)
    requested_by = Column(Integer, ForeignKey("users.id"))
    status = Column(String(16), nullable=False, default="queued")
    callback_token_hash = Column(String(64))               # SHA-256 hex, robot callbacks
    launch_token_hash = Column(String(64))                 # SHA-256 hex, tab beacon
    created_at = Column(DateTime, nullable=False, default=utc_now)
    ready_at = Column(DateTime)
    launched_at = Column(DateTime)
    started_at = Column(DateTime)
    finished_at = Column(DateTime)
    last_callback_at = Column(DateTime)
    last_heartbeat_at = Column(DateTime)
    orchestrator_ref = Column(String(128))                 # unattended only (later)
    result_json = Column(JSON)
    error_code = Column(String(32))
    error = Column(Text)                                   # Arabic
    robot_version = Column(String(64))                     # out_RobotVersion, as sent
    contract_version = Column(String(16))                  # out_ContractVersion; NULL = not sent
    # The robot console that reserved this run (docs/rpa/OPERATOR_CONSOLE.md); NULL = none.
    console_id = Column(Integer, ForeignKey("robot_consoles.id"), index=True)
    reserved_at = Column(DateTime)
    reservations = Column(Integer, nullable=False, default=0, server_default="0")
    definition = relationship("RobotDefinition")
    account = relationship("PortalAccount")
    case = relationship("Case")
    task = relationship("Task")
    requester = relationship("User", foreign_keys=[requested_by])
    steps = relationship("RobotRunStep", back_populates="run", order_by="RobotRunStep.seq")


class RobotRunStep(TenantScoped, Base):
    __tablename__ = "robot_run_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "seq", name="uq_robot_run_steps_run_id_seq"),
        CheckConstraint(_in("status", STEP_STATUSES), name="status"),
    )
    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("robot_runs.id"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    name = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False)
    screenshot_key = Column(String(512))                   # S3 key
    message = Column(Text)
    data = Column(JSON)
    at = Column(DateTime, nullable=False, default=utc_now)
    run = relationship("RobotRun", back_populates="steps")


class Document(TenantScoped, Base):
    """A file of a case (DESIGN §9 documents; P2.2 the robot's files, P2.5 uploads by
    people) or a license's own certificate (license intake: `asset_id`, no case)."""
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("case_id IS NOT NULL OR asset_id IS NOT NULL", name="owner"),
    )
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), index=True)       # a case's file, or
    asset_id = Column(Integer, ForeignKey("assets.id"), index=True)     # a license's own file
    kind = Column(String(32), nullable=False)              # "license_pdf", ...
    s3_key = Column(String(512), nullable=False)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(128), nullable=False)
    size = Column(Integer, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"))   # NULL = a robot run
    robot_run_id = Column(Integer, ForeignKey("robot_runs.id"))
    uploaded_at = Column(DateTime, nullable=False, default=utc_now)
    extracted_json = Column(JSON)
    uploader = relationship("User")
