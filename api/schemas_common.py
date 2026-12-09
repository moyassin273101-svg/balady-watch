"""Types shared by the response schemas.

`UtcDateTime`: every datetime the API sends carries its offset (RFC 3339, `Z`), as
`format: date-time` promises. The columns hold naive UTC (docs/DECISIONS.md 2026-12-09), so a
naive value is read as UTC; an aware one is converted to UTC.
"""
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator

from app.timeutil import as_utc

UtcDateTime = Annotated[datetime, AfterValidator(as_utc)]
