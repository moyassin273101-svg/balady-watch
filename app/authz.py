"""Authorization with Casbin: which role may do which action on which resource.

The role → permission matrix below is code (reviewed in PRs). Which user holds which role,
and where (whole tenant / region / branch), is data in `user_roles`, managed by admins
through the API. Scope (which branches) is applied by app.services.access, not here.
"""
from functools import lru_cache

import casbin

# key -> Arabic label (DESIGN.md §4). Migration 0005 seeds the P1 roles; roles added later
# (robot_operator, P2.2) are created by ensure_roles(), which grant_role() calls.
ROLES: dict[str, str] = {
    "admin": "مدير النظام",
    "licensing_manager": "مدير التراخيص",
    "regional_manager": "مدير منطقة",
    "finance_approver": "معتمد مالي",
    "accountant": "محاسب",
    "branch_officer": "مسؤول فرع",
    "procurement": "المشتريات",
    "viewer": "مشاهد",
    "robot_operator": "مشغّل الروبوت",
    "robot_console": "جهاز الروبوت",
}

# Roles a human task or an approval can be assigned to (DESIGN §3, §4).
TASK_ROLES: tuple[str, ...] = ("licensing_manager", "regional_manager", "finance_approver",
                               "accountant", "branch_officer", "procurement")

# (role, resource, action). "*" matches anything. Keep it least-privilege: P2 adds
# tasks/approvals/robots permissions as those endpoints land.
POLICY: list[tuple[str, str, str]] = [
    ("admin", "*", "*"),
    # Robot registry (/admin/robot-definitions): tenant-wide admins only. Listed although
    # "*" covers it, so the permission is visible in the code and in /admin/roles.
    ("admin", "robots", "manage"),
    # Case triggers (/admin/case-triggers): which template and robot run for which license
    # situation. Tenant-wide admins only, listed for the same reason.
    ("admin", "case_triggers", "manage"),
    # Renewal template version of new cases (/admin/renewal-versions, renewal v4 §a).
    ("admin", "case_settings", "manage"),
    # Renewal cases are visible to every role, limited to the grant's scope.
    *[(role, "cases", "read") for role in (
        "licensing_manager", "regional_manager", "finance_approver", "accountant",
        "branch_officer", "procurement", "viewer", "robot_operator")],
    # "My tasks": every role that can be assigned a human task or an approval. Which tasks
    # are listed is decided by assignment (and the grant's scope), not by the role.
    *[(role, "tasks", "read") for role in TASK_ROLES],
    # Closing a task assigned to you (P2.5 endpoint; today the hand-offs of
    # app.services.handoff). An escalated task may also be closed by its manager.
    *[(role, "tasks", "complete") for role in TASK_ROLES],
    ("licensing_manager", "tasks", "complete_escalated"),
    # Renewal v4 (PR 4b): the Masar reply recorded by hand, and the closure decision
    # (transfer or cancel the license). The licensing manager only; admin through "*".
    ("licensing_manager", "masar_replies", "record"),
    ("licensing_manager", "closure_decisions", "decide"),
    # Open a pay-fine or objection case from a violation (owner, 2026-12-31: a person's button).
    *[(role, "violation_cases", "open") for role in ("licensing_manager", "accountant")],
    # Approve/reject an approval step assigned to you (always a person, never the agent).
    *[(role, "approvals", "decide") for role in (
        "finance_approver", "regional_manager", "licensing_manager")],
    # Upload a document (the evidence of a human task) to a case on your branch.
    *[(role, "documents", "create") for role in (
        "branch_officer", "accountant", "licensing_manager")],
    # Robot runs, queue and diagnostics are visible to everyone who sees cases. Starting a
    # run also needs to be the portal account's robot operator (app.services.robots).
    *[(role, "robots", "read") for role in (
        "licensing_manager", "regional_manager", "finance_approver", "accountant",
        "branch_officer", "procurement", "viewer", "robot_operator")],
    ("robot_operator", "robots", "run"),
    # The robot PC's console (docs/rpa/OPERATOR_CONSOLE.md): listen for ready runs, reserve
    # one and report its heartbeat. Nothing else: no case, branch or asset read.
    ("robot_console", "rpa_console", "listen"),
    ("robot_console", "rpa_console", "report"),
    # The diagnostics page shows who operates the robots and the setup: not for everyone.
    ("robot_operator", "robots", "diagnose"),
    ("licensing_manager", "robots", "diagnose"),
    ("licensing_manager", "robots", "cancel_any"),   # cancel anyone's active run
    ("robot_operator", "branches", "read"),
    ("robot_operator", "assets", "read"),
    ("licensing_manager", "branches", "read"),
    ("licensing_manager", "regions", "read"),
    ("licensing_manager", "assets", "read"),
    ("licensing_manager", "assets", "create"),
    # Record that the authority suspended / cancelled a license (license intake).
    ("licensing_manager", "assets", "update"),
    # Confirm someone else's uploaded-certificate draft: tenant-wide admins only. Listed
    # although "*" covers it, so the permission is visible.
    ("admin", "license_drafts", "manage"),
    # Excel import of licenses (preview + commit). A branch- or region-scoped manager
    # imports rows of their branches only; creating a branch needs a tenant-wide grant.
    ("licensing_manager", "imports", "create"),
    # Branches: create, edit, deactivate (never delete) and the Excel import of branches.
    # Scoped: a region grant manages the branches of its region, a branch grant its branch
    # (no creating); a tenant-wide grant everything. Listed for admin too, to be visible.
    ("licensing_manager", "branches", "manage"),
    ("admin", "branches", "manage"),
    ("admin", "imports", "manage"),           # see or commit another user's preview
    ("licensing_manager", "checks", "run"),
    ("licensing_manager", "legacy_jobs", "read"),
    ("regional_manager", "branches", "read"),
    ("regional_manager", "regions", "read"),
    ("regional_manager", "assets", "read"),
    ("finance_approver", "branches", "read"),
    ("finance_approver", "assets", "read"),
    ("accountant", "branches", "read"),
    ("accountant", "assets", "read"),
    ("branch_officer", "branches", "read"),
    ("branch_officer", "assets", "read"),
    ("branch_officer", "assets", "create"),
    ("procurement", "branches", "read"),
    ("procurement", "assets", "read"),
    ("viewer", "branches", "read"),
    ("viewer", "regions", "read"),
    ("viewer", "assets", "read"),
    ("viewer", "legacy_jobs", "read"),
]

MODEL = """
[request_definition]
r = sub, obj, act

[policy_definition]
p = sub, obj, act

[policy_effect]
e = some(where (p.eft == allow))

[matchers]
m = r.sub == p.sub && (p.obj == "*" || r.obj == p.obj) && (p.act == "*" || r.act == p.act)
"""


@lru_cache(maxsize=1)
def enforcer() -> casbin.Enforcer:
    """Read-only after construction, so one instance is safe to share across threads."""
    e = casbin.Enforcer(casbin.Enforcer.new_model(text=MODEL))
    unknown = {role for role, _, _ in POLICY} - set(ROLES)
    if unknown:
        raise ValueError(f"policy names unknown roles: {sorted(unknown)}")
    e.add_policies([list(rule) for rule in POLICY])
    return e


def role_allows(role: str, resource: str, action: str) -> bool:
    return bool(enforcer().enforce(role, resource, action))


def permissions(role: str) -> list[str]:
    """"resource:action" strings granted to the role (for /me and the admin screen)."""
    return sorted(f"{obj}:{act}" for sub, obj, act in POLICY if sub == role)
