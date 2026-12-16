"""Schemas of branch management and the branch Excel import (docs/features/branches.md)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas_common import DbId, UtcDateTime


class BranchRegion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


def _no_default(schema: dict) -> None:
    """Optional in the contract without a default: a client that does not know the field
    yet does not get one added (the generated Zod would otherwise default it)."""
    schema.pop("default", None)


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    city: str | None
    municipality: str | None
    region: BranchRegion | None = Field(None, json_schema_extra=_no_default,
                                        description="null: the branch has no region")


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
    attributes: dict[str, str] | None = Field(
        description="Descriptive fields of the master sheet (opening_date, showroom_status, "
                    "licensed_area, contract_area, cr_number, license_class, signboard_size)")


def _named(value: str | None) -> str | None:
    """A name of spaces only is no name (422); the value is kept as sent (the service
    strips it)."""
    if value is not None and not value.strip():
        raise ValueError("اسم الفرع لا يكون مسافات فقط")
    return value


class BranchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=64, pattern=r"^\S(.*\S)?$",
                      description="Unique in the tenant, never reused")
    name: str = Field(min_length=1, max_length=200)
    city: str | None = Field(None, max_length=200)
    municipality: str | None = Field(None, max_length=200)
    region_id: DbId | None = Field(None, description="Required unless the caller's grant "
                                                     "is tenant-wide")

    _name = field_validator("name")(lambda v: _named(v))


class BranchPatch(BaseModel):
    """Only the fields sent change. The code never changes. No delete: is_active=false."""
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(None, min_length=1, max_length=200)
    city: str | None = Field(None, max_length=200)
    municipality: str | None = Field(None, max_length=200)
    region_id: DbId | None = None
    is_active: bool | None = None

    _name = field_validator("name")(lambda v: _named(v))


LicenseAction = Literal["new_license", "supersede", "unchanged", "skip", "invalid"]


class MasterImportCounts(BaseModel):
    rows: int
    valid: int
    invalid: int
    branches_create: int
    branches_update: int
    branches_unchanged: int
    licenses_new_license: int
    licenses_supersede: int
    licenses_unchanged: int
    licenses_skip: int = Field(description="No number or no Gregorian date: not imported")
    licenses_invalid: int
    licenses_hijri_only: int = Field(description="Skipped: only a Hijri date, no Gregorian "
                                                 "(part of licenses_skip)")
    rows_with_warnings: int


class MasterImportLicense(BaseModel):
    kind: str = Field(description="Asset kind key (GET /asset-kinds)")
    number: str | None
    expiry_date: date | None
    status: Literal["active", "suspended", "cancelled"] = Field(
        description="Set on a new license; suspended / cancelled raise the critical alert")
    action: LicenseAction | None = Field(description="null when the row itself is invalid")
    hijri_only: bool = Field(description="Skipped because only a Hijri date was given")
    reasons: list[str] = Field(description="Why it is skipped or invalid (Arabic)")
    warnings: list[str] = Field(description="Never block, e.g. a Hijri date mismatch")


class MasterImportRow(BaseModel):
    row: int = Field(description="Row number in the sheet (the header is row 1)")
    code: str
    name: str
    city: str | None
    region_code: str | None
    valid: bool = Field(description="The branch part is usable; licenses have their own")
    branch_action: Literal["create", "update", "unchanged"] | None
    branch_changes: list[str] = Field(description="The branch fields an update changes")
    reasons: list[str] = Field(description="Why the row is invalid (Arabic)")
    warnings: list[str]
    licenses: list[MasterImportLicense] = Field(description="One per license of the sheet")


class MasterImportPreview(BaseModel):
    import_id: int
    filename: str
    created_at: UtcDateTime
    expires_at: UtcDateTime
    missing_columns: list[str] = Field(description="Optional columns the sheet does not have")
    notices: list[str] = Field(description="Shown above the table (Arabic), e.g. how many "
                                           "licenses were skipped for a Hijri-only date")
    counts: MasterImportCounts
    rows: list[MasterImportRow]


class MasterImportResult(BaseModel):
    import_id: int
    counts: MasterImportCounts
