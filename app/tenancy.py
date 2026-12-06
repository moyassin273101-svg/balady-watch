"""Tenant resolution.

Every tenant-owned row carries `tenant_id` (a tenant slug). There is a single tenant for
now (`DEFAULT_TENANT`, "deraah"); services take an optional `tenant_id` and fall back to
it. From P1 PR 3 the API passes the signed-in user's tenant explicitly.
"""
import os

DEFAULT_TENANT_ID = "deraah"
DEFAULT_TENANT_NAME = "Deraah"


def current_tenant(tenant_id: str | None = None) -> str:
    """The tenant to scope a query or new row to."""
    return tenant_id or os.getenv("DEFAULT_TENANT", DEFAULT_TENANT_ID)
