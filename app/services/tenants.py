"""Tenant rows."""
from sqlalchemy.orm import Session

from app.models import Tenant
from app.tenancy import DEFAULT_TENANT_ID, DEFAULT_TENANT_NAME, current_tenant


def ensure_tenant(session: Session, tenant_id: str | None = None) -> Tenant:
    """Return the tenant, creating it if missing (migration 0002 creates "deraah"). Flushes."""
    tid = current_tenant(tenant_id)
    tenant = session.get(Tenant, tid)
    if tenant is None:
        tenant = Tenant(id=tid, name=DEFAULT_TENANT_NAME if tid == DEFAULT_TENANT_ID else tid)
        session.add(tenant)
        session.flush()
    return tenant
