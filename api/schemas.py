"""Pydantic response models for the API."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    city: str | None
    municipality: str | None


class LicenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    branch_id: int
    branch_code: str
    type: str
    number: str | None
    issue_date: date | None
    expiry_date: date
    status: str
    days_left: int


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_id: int
    level: str
    message: str
    created_at: datetime


class CheckResult(BaseModel):
    alerts: list[AlertOut]
    renewal_jobs_queued: int


class RenewalJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_id: int
    branch_code: str
    license_type: str
    status: str
    created_at: datetime


class UploadResult(BaseModel):
    license: LicenseOut
    extracted: dict


class RegionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class GrantOut(BaseModel):
    """A role held by a user, limited to the tenant (global), one region or one branch."""
    id: int
    role: str
    scope_type: Literal["global", "region", "branch"]
    scope_code: str | None
    orphaned: bool = Field(default=False, description=(
        "The region/branch no longer exists: the grant gives no access; revoke it"))


class MeOut(BaseModel):
    id: int
    email: str
    display_name: str | None
    tenant_id: str
    roles: list[GrantOut]
    permissions: list[str] = Field(description='"resource:action" strings, e.g. "assets:read"')


class RoleOut(BaseModel):
    key: str
    name: str
    permissions: list[str]


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str | None
    is_active: bool
    linked: bool = Field(description="True once the user has signed in with Keycloak")
    last_login_at: datetime | None
    roles: list[GrantOut]


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str | None = Field(default=None, max_length=200)


class GrantCreate(BaseModel):
    role: str = Field(max_length=64)
    scope_type: Literal["global", "region", "branch"] = "global"
    scope_code: str | None = Field(default=None, max_length=64,
                                   description="Region or branch code; empty for global")


class AuditEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor: str
    action: str
    entity: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    at: datetime
