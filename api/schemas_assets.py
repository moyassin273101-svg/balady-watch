"""Schemas of the asset list and the dashboard summary (GET /assets, /dashboard/summary).
Split out of api/schemas.py, which re-exports them."""
from datetime import date

from pydantic import BaseModel, Field

from .schemas_common import UtcDateTime


class AssetItem(BaseModel):
    id: int
    kind: str = Field(description="Asset kind key (GET /asset-kinds)")
    number: str | None
    branch_id: int
    branch_code: str
    branch_name: str
    region_code: str | None
    issue_date: date | None
    expiry_date: date
    days_left: int = Field(description="expiry_date - today; negative when expired")
    status: str
    open_case_id: int | None = Field(description="The asset's running case, if any")
    superseded_at: UtcDateTime | None = Field(
        default=None, description="Set on an archived version (include_archived=true)")
    superseded_by_id: int | None = Field(default=None, description="The version after it")
    status_reason: str | None = Field(default=None, description="Why suspended / cancelled")


class DashboardSummary(BaseModel):
    assets_total: int
    in_renewal_window: int = Field(description="Not expired, 90 days or fewer left")
    expired: int
    suspended: int = Field(default=0, description="Suspended by the authority")
    cancelled: int = Field(default=0, description="Cancelled by the authority")
    cases_active: int
    cases_by_state: dict[str, int]
    tasks_overdue: int
    tasks_waiting_human: int = Field(description="assigned, rejected or escalated")
    generated_at: UtcDateTime
