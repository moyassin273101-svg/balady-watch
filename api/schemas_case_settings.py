"""Schemas of /admin/renewal-versions (renewal v4 design §a)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RenewalVersionOut(BaseModel):
    template_kind: str
    version: int = Field(description="The version new cases of this kind use")
    versions: list[int] = Field(description="The versions the platform has")
    default: int = Field(description="The version when the tenant chose none")
    updated_at: datetime | None = None


class RenewalVersionSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1, le=99)
