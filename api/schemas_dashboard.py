"""Schemas of the license dashboard (P3, docs/features/license-dashboard-api.md)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .schemas_common import UtcDateTime

LicenseBand = Literal["cancelled", "suspended", "expired", "in_renewal", "d0_30", "d31_60",
                      "d61_90", "valid"]
ActionReason = Literal["expiry_not_updated", "expired_no_case", "expiring_no_case",
                       "suspended", "cancelled", "overdue_task", "waiting_on_person",
                       "expired_in_case"]


class BandCounts(BaseModel):
    cancelled: int
    suspended: int
    expired: int
    in_renewal: int = Field(description="«قيد التجديد»: the renewal was submitted (not "
                                        "expired)")
    d0_30: int
    d31_60: int
    d61_90: int
    valid: int


class BandInfo(BaseModel):
    key: LicenseBand
    label: str = Field(description="Arabic")
    min_days: int | None = Field(description="First day left of the window; null: none")
    max_days: int | None
    from_date: date | None = Field(description="as_of + min_days")
    to_date: date | None = Field(description="as_of + max_days")


class CountsGroup(BaseModel):
    key: str = Field(description="Region code (`-`: no region), branch code or kind key")
    label: str
    counts: BandCounts
    total: int


class BranchGroup(CountsGroup):
    branch_id: int
    region_code: str | None


class ScopeRegion(BaseModel):
    code: str
    name: str


class DashboardScope(BaseModel):
    all: bool = Field(description="Every branch of the tenant, no region chosen")
    regions: list[ScopeRegion] = Field(description="Regions of the branches in scope")
    branches: int = Field(description="Active branches in scope")


class CasesSummary(BaseModel):
    active: int
    overdue_tasks: int
    escalated: int


class LicenseDashboard(BaseModel):
    as_of: date = Field(description="Today in Riyadh: the date every band is computed with")
    generated_at: UtcDateTime
    bands: list[BandInfo] = Field(description="Band order and boundaries (first match wins)")
    scope: DashboardScope
    totals: BandCounts
    total: int
    by_region: list[CountsGroup]
    by_branch: list[BranchGroup]
    by_kind: list[CountsGroup]
    cases: CasesSummary = Field(description="Zeros without cases:read")


class ActionTarget(BaseModel):
    type: Literal["case", "asset"]
    id: int


class ActionItem(BaseModel):
    rank: int = Field(description="0 most urgent; the reason's rank")
    reason: ActionReason
    reason_label: str = Field(description="Arabic")
    asset_id: int
    kind: str
    kind_label: str
    number: str | None
    branch_id: int
    branch_code: str
    branch_name: str
    region_code: str | None
    expiry_date: date
    days_left: int = Field(description="Negative when expired (Riyadh date)")
    case_id: int | None
    task_id: int | None = Field(description="overdue_task / waiting_on_person")
    due_at: UtcDateTime | None
    target: ActionTarget = Field(description="Where the item opens: the case, else the license")


class ActionPage(BaseModel):
    as_of: date
    items: list[ActionItem]
    total: int
