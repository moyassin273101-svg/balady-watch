"""Schemas of the Excel license import (docs/features/license-intake.md, part 2)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .schemas_common import UtcDateTime


class ImportCounts(BaseModel):
    rows: int = Field(description="Data rows read from the sheet")
    valid: int
    invalid: int
    new_branches: int
    new_licenses: int
    superseded: int = Field(description="New licenses that archive the current one")
    unchanged: int = Field(description="Same number and expiry as the current license")


class ImportRow(BaseModel):
    row: int = Field(description="Row number in the sheet (the header is row 1)")
    branch_code: str
    branch_name: str
    kind: str | None = Field(description="Asset kind key; null when the type is unknown")
    number: str | None
    expiry_date: date | None
    valid: bool
    action: Literal["new_license", "supersede", "unchanged"] | None = Field(
        description="What the commit does with a valid row; null for an invalid one")
    new_branch: bool = Field(description="The commit also creates the row's branch")
    reasons: list[str] = Field(description="Why the row is invalid (Arabic)")


class ImportPreview(BaseModel):
    import_id: int
    filename: str
    created_at: UtcDateTime
    expires_at: UtcDateTime
    counts: ImportCounts
    rows: list[ImportRow]


class ImportResult(BaseModel):
    import_id: int
    counts: ImportCounts = Field(description="What was written: `invalid` rows were skipped")
