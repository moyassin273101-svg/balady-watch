"""Schemas of branch management and the branch Excel import (docs/features/branches.md)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import DbId, UtcDateTime


class BranchDetail(BaseModel):
    """A branch as the branch screen shows it (BranchOut plus region and state)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    city: str | None
    municipality: str | None
    region_id: int | None
    is_active: bool = Field(description="False: deactivated (closed); never deleted")


class BranchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=64, pattern=r"^\S(.*\S)?$",
                      description="Unique in the tenant, never reused")
    name: str = Field(min_length=1, max_length=200)
    city: str | None = Field(None, max_length=200)
    municipality: str | None = Field(None, max_length=200)
    region_id: DbId | None = Field(None, description="Required unless the caller's grant "
                                                     "is tenant-wide")


class BranchPatch(BaseModel):
    """Only the fields sent change. The code never changes. No delete: is_active=false."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(None, min_length=1, max_length=200)
    city: str | None = Field(None, max_length=200)
    municipality: str | None = Field(None, max_length=200)
    region_id: DbId | None = None
    is_active: bool | None = None


class BranchImportCounts(BaseModel):
    rows: int
    valid: int
    invalid: int
    create: int
    update: int
    unchanged: int


class BranchImportRow(BaseModel):
    row: int = Field(description="Row number in the sheet (the header is row 1)")
    code: str
    name: str
    city: str | None
    region_code: str | None
    valid: bool
    action: Literal["create", "update", "unchanged"] | None
    changes: list[Literal["name", "city", "region_id"]] = Field(
        description="The fields an update changes")
    reasons: list[str] = Field(description="Why the row is invalid (Arabic)")


class BranchImportPreview(BaseModel):
    import_id: int
    filename: str
    created_at: UtcDateTime
    expires_at: UtcDateTime
    counts: BranchImportCounts
    rows: list[BranchImportRow]


class BranchImportResult(BaseModel):
    import_id: int
    counts: BranchImportCounts
