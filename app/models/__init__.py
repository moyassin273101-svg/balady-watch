"""Database schema for Balady Watch (multi-tenant). Import models from here."""
from app.db import DB_URL, Base, SessionLocal, engine, init_db
from app.models.agent import AGENT_DECISIONS, EVENT_TYPES, AgentStep, CaseEvent
from app.models.assets import (
    ALERT_KINDS,
    ASSET_STATUSES,
    IN_RENEWAL,
    MANUAL_STATUSES,
    VERSIONED_EXCEPT,
    Alert,
    Asset,
    License,
)
from app.models.auth import SCOPE_TYPES, AuditLog, Role, User, UserRole
from app.models.case_settings import CaseSetting
from app.models.cases import (
    ACTIONABLE_TASK_STATES,
    ACTIVE_CASE_STATES,
    CASE_STATES,
    OPEN_TASK_STATES,
    STEP_TYPES,
    TASK_STATES,
    Case,
    Task,
    TemplateStep,
    WorkflowTemplate,
    case_ref,
)
from app.models.intake import DRAFT_TTL, LicenseDraft, LicenseImport
from app.models.job_runs import JobRun
from app.models.legacy import LEGACY_JOB_STATUSES, LegacyRenewalJob, RenewalJob
from app.models.masar import MASAR_STATES, MasarRequest
from app.models.notify import NOTIFY_KINDS, NOTIFY_STATUSES, Notification
from app.models.org import Branch, Company, Region
from app.models.robot_clients import BATCH_ACTIONS, RobotClient
from app.models.robot_consoles import RobotConsole
from app.models.robots import (
    ACTIVE_RUN_STATUSES,
    LOCK_STATUSES,
    ROBOT_ACTIONS,
    RUN_STATUSES,
    STEP_STATUSES,
    Document,
    PortalAccount,
    RobotDefinition,
    RobotRun,
    RobotRunStep,
)
from app.models.tenancy import Tenant, TenantScoped
from app.models.triggers import CaseTrigger
from app.models.violations import INVOICE_STATUSES, VIOLATION_STATUSES, Violation, ViolationRun

__all__ = [
    "ACTIONABLE_TASK_STATES", "ACTIVE_CASE_STATES", "CASE_STATES", "OPEN_TASK_STATES",
    "STEP_TYPES", "TASK_STATES", "Case", "Task", "TemplateStep", "WorkflowTemplate", "case_ref",
    "ASSET_STATUSES", "IN_RENEWAL", "ALERT_KINDS",
    "Alert", "Asset", "AuditLog", "Base", "Branch", "Company",
    "DB_URL", "LEGACY_JOB_STATUSES", "LegacyRenewalJob", "License", "Region",
    "RenewalJob", "Role", "SCOPE_TYPES", "SessionLocal", "Tenant", "TenantScoped", "User",
    "UserRole", "engine", "init_db",
    "ACTIVE_RUN_STATUSES", "LOCK_STATUSES", "ROBOT_ACTIONS", "RUN_STATUSES", "STEP_STATUSES",
    "Document", "PortalAccount", "RobotDefinition", "RobotRun", "RobotRunStep",
    "AGENT_DECISIONS", "EVENT_TYPES", "AgentStep", "CaseEvent",
    "NOTIFY_KINDS", "NOTIFY_STATUSES", "Notification",
    "DRAFT_TTL", "LicenseDraft", "LicenseImport", "MANUAL_STATUSES", "VERSIONED_EXCEPT",
    "CaseTrigger", "CaseSetting", "BATCH_ACTIONS", "RobotClient", "JobRun", "RobotConsole",
    "Violation", "ViolationRun", "VIOLATION_STATUSES", "INVOICE_STATUSES", "MASAR_STATES", "MasarRequest",
]
