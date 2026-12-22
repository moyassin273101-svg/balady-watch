"""Types shared by the response schemas.

`UtcDateTime`: every datetime the API sends carries its offset (RFC 3339, `Z`), as
`format: date-time` promises. The columns hold naive UTC (docs/DECISIONS.md 2026-12-09), so a
naive value is read as UTC; an aware one is converted to UTC.
"""
from datetime import datetime
from typing import Annotated, Literal

from annotated_types import Ge, Le
from pydantic import AfterValidator, BaseModel, Field

from app.timeutil import as_utc

UtcDateTime = Annotated[datetime, AfterValidator(as_utc)]

# A database id from the caller (path, query, form or body): the columns are Postgres
# `integer`, so a larger number, zero or a negative one is a 422 before it reaches a query
# (schemathesis ST101: 9223372036854775808 made "integer out of range", a 500).
INT32_MAX = 2_147_483_647
DbId = Annotated[int, Ge(1), Le(INT32_MAX)]


class RobotRef(BaseModel):
    key: str
    display_name_ar: str


class MasarCandidate(BaseModel):
    name: str
    score: float


class MasarTaskFields(BaseModel):
    """What a Masar step's task carries (renewal v4); null on every other step."""
    waiting_ar: str | None = Field(None, description=(
        "A Masar reply step still waiting: «في انتظار إفادة مسار منذ N أيام» (renewal v4 §e)"))
    waiting_for: Literal["masar_branch"] | None = Field(None, description=(
        "masar_branch: the Masar robot was unsure of the branch's name; confirm it with "
        "POST /tasks/{task_id}/masar-branch"))
    masar_branch_candidates: list[MasarCandidate] | None = Field(None, description=(
        "With waiting_for=masar_branch: the robot's candidates (may be empty)"))
    masar_request_open: bool | None = Field(None, description=(
        "On a Masar step: a Masar request is already open for the case; null elsewhere"))
