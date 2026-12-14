"""The Excel sheet of branches and licenses: its columns, cell helpers and the template.

Expected header row (Arabic, first sheet):
    كود الفرع | اسم الفرع | المدينة | نوع الترخيص | رقم الترخيص | تاريخ الانتهاء

Reading an uploaded sheet: app/services/import_file.py. What each row does and the writing:
app/services/import_plan.py (API) and app/services/import_cli.py (the operator's CLI).
"""
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import BinaryIO

from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.models import Company

COL_CODE = "كود الفرع"
COL_NAME = "اسم الفرع"
COL_CITY = "المدينة"
COL_TYPE = "نوع الترخيص"
COL_NUMBER = "رقم الترخيص"
COL_EXPIRY = "تاريخ الانتهاء"
HEADERS: list[str] = [COL_CODE, COL_NAME, COL_CITY, COL_TYPE, COL_NUMBER, COL_EXPIRY]



class ImportFileError(ValueError):
    """The file itself is unusable (unreadable, missing columns). Arabic message."""


@dataclass(frozen=True)
class RowError:
    row: int
    message: str


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _parse_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = _text(value)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _get_company(session: Session, name: str, tenant_id: str) -> Company:
    company = session.query(Company).filter_by(tenant_id=tenant_id, name=name).first()
    if not company:
        company = Company(tenant_id=tenant_id, name=name)
        session.add(company)
        session.flush()
    return company


def safe_cell(value: object) -> object:
    """A value a spreadsheet program will not run as a formula when it opens a file we
    wrote (formula injection): text starting with = + - @, tab or CR gets a leading quote."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def write_template(path: str | Path | BinaryIO,
                   rows: list[list[object]] | None = None) -> Path | None:
    """Write an .xlsx with the expected headers (and optional rows, made formula-safe) to a
    path (returned) or to a binary stream."""
    wb = Workbook()
    ws = wb.active
    ws.title = "التراخيص"
    ws.sheet_view.rightToLeft = True
    ws.append(HEADERS)
    for r in rows or []:
        ws.append([safe_cell(v) for v in r])
    for col, width in zip("ABCDEF", (12, 22, 16, 16, 18, 16), strict=True):
        ws.column_dimensions[col].width = width
    if not isinstance(path, str | Path):
        wb.save(path)
        return None
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
