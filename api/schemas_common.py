"""Types shared by the response schemas.

`UtcDateTime`: every datetime the API sends carries its offset (RFC 3339, `Z`), as
`format: date-time` promises. The columns hold naive UTC (docs/DECISIONS.md 2026-12-09), so a
naive value is read as UTC; an aware one is converted to UTC.
"""
from datetime import datetime
from typing import Annotated

from annotated_types import Ge, Le
from pydantic import AfterValidator, BaseModel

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
