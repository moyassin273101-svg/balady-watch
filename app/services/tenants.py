"""Tenant rows."""
from sqlalchemy.orm import Session

from app.models import Tenant
from app.tenancy import DEFAULT_TENANT_ID, DEFAULT_TENANT_NAME, current_tenant


class UnknownTenantError(LookupError):
    """The tenant does not exist. The message is Arabic."""


def ensure_tenant(session: Session, tenant_id: str | None = None) -> Tenant:
    """Return the tenant. Only the default tenant is created when missing (migration 0002
    normally creates it); any other unknown id is an error, so a typo in DEFAULT_TENANT
    cannot silently start a new tenant. Flushes."""
    tid = current_tenant(tenant_id)
    tenant = session.get(Tenant, tid)
    if tenant is not None:
        return tenant
    if tid != DEFAULT_TENANT_ID:
        raise UnknownTenantError(f"الجهة (tenant) '{tid}' غير موجودة — راجع DEFAULT_TENANT")
    tenant = Tenant(id=tid, name=DEFAULT_TENANT_NAME)
    session.add(tenant)
    session.flush()
    return tenant
