"""Schemas of /admin/renewal-versions (renewal v4 design §a)."""
from pydantic import BaseModel, ConfigDict, Field

from .schemas_common import UtcDateTime


class RenewalVersionOut(BaseModel):
    template_kind: str
    version: int = Field(description="The version new cases of this kind use")
    versions: list[int] = Field(description="The versions the platform has")
    default: int = Field(description="The version when the tenant chose none")
    updated_at: UtcDateTime | None = None


class RenewalVersionSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1, le=99)
