"""Bulk import of branches and licenses from an Excel sheet.

Expected header row (Arabic, first sheet):
    كود الفرع | اسم الفرع | المدينة | نوع الترخيص | رقم الترخيص | تاريخ الانتهاء

Rows with errors are skipped and reported; valid rows are imported.
Existing branches are matched by code; existing licenses by (branch, type, number)
and their expiry date is updated.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import BinaryIO

from openpyxl import Workbook, load_workbook
from sqlalchemy.orm import Session

from app.models import Branch, Company, License
from app.portals.registry import import_aliases
from app.services import audit
from app.services.licenses import asset_fields
from app.services.tenants import ensure_tenant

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


@dataclass
class ImportReport:
    branches_created: int = 0
    licenses_created: int = 0
    licenses_updated: int = 0
    errors: list[RowError] = field(default_factory=list)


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


def _upsert_license(session: Session, branch: Branch, lic_type: str, number: str | None,
                    expiry: date, source: str, actor: audit.Actor,
                    report: ImportReport) -> None:
    """A row's license: new, or the existing one's expiry date changed (both audited)."""
    tid = branch.tenant_id
    existing = session.query(License).filter_by(
        tenant_id=tid, branch_id=branch.id, type=lic_type, number=number).first()
    if existing is None:
        new = License(tenant_id=tid, branch_id=branch.id, type=lic_type, number=number,
                      expiry_date=expiry, source_file=source)
        session.add(new)
        session.flush()
        report.licenses_created += 1
        audit.record(session, tid, actor, "asset.create", "asset", new.id,
                     after={**asset_fields(new), "source": "import"})
    elif existing.expiry_date != expiry:
        before = {"expiry_date": existing.expiry_date.isoformat()}
        existing.expiry_date = expiry
        report.licenses_updated += 1
        audit.record(session, tid, actor, "asset.update", "asset", existing.id, before=before,
                     after={"expiry_date": expiry.isoformat(), "source": "import"})
    session.flush()


def import_excel(session: Session, path: str | Path, company_name: str = "Demo Retail",
                 tenant_id: str | None = None,
                 actor: audit.Actor = audit.SYSTEM) -> ImportReport:
    """Import rows from the first sheet of an .xlsx file. Audited: a row per new branch,
    per new license and per changed expiry date, and one asset.import summary. Commits."""
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception:
        raise ImportFileError("تعذّر فتح ملف Excel — تأكد أنه بصيغة .xlsx") from None
    ws = wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [_text(h) for h in next(rows, ())]
    missing = [h for h in HEADERS if h not in header]
    if missing:
        wb.close()
        raise ImportFileError("أعمدة ناقصة في الملف: " + "، ".join(missing))
    idx = {h: header.index(h) for h in HEADERS}

    report = ImportReport()
    aliases = import_aliases()          # Arabic names of each asset kind (Portal Adapters)
    tid = ensure_tenant(session, tenant_id).id
    company = _get_company(session, company_name, tid)
    branches = {b.code: b for b in session.query(Branch).filter_by(tenant_id=tid).all()}

    for row_no, values in enumerate(rows, start=2):
        def cell(col: str, values: tuple = values) -> object:
            return values[idx[col]] if idx[col] < len(values) else None
        if all(_text(v) == "" for v in values):
            continue
        code = _text(cell(COL_CODE))
        name = _text(cell(COL_NAME))
        city = _text(cell(COL_CITY))
        raw_type = _text(cell(COL_TYPE))
        number = _text(cell(COL_NUMBER)) or None
        expiry = _parse_date(cell(COL_EXPIRY))

        if not code:
            report.errors.append(RowError(row_no, "كود الفرع فارغ"))
            continue
        lic_type = aliases.get(raw_type)
        if not lic_type:
            report.errors.append(RowError(row_no, f"نوع ترخيص غير معروف: {raw_type or '(فارغ)'}"))
            continue
        if not expiry:
            report.errors.append(RowError(
                row_no, "تاريخ الانتهاء فارغ أو غير صالح (المتوقع YYYY-MM-DD أو DD/MM/YYYY)"))
            continue

        branch = branches.get(code)
        if branch is None:
            if not name:
                report.errors.append(RowError(row_no, f"اسم الفرع مطلوب للفرع الجديد {code}"))
                continue
            branch = Branch(tenant_id=tid, company_id=company.id, code=code, name=name,
                            city=city or None)
            session.add(branch)
            session.flush()
            branches[code] = branch
            report.branches_created += 1
            audit.record(session, tid, actor, "branch.create", "branch", branch.id,
                         after={"code": code, "name": name, "city": city or None})
        else:
            if name:
                branch.name = name
            if city:
                branch.city = city

        _upsert_license(session, branch, lic_type, number, expiry, str(path), actor, report)

    wb.close()
    audit.record(session, tid, actor, "asset.import", "import", after={
        "file": Path(path).name, "branches_created": report.branches_created,
        "licenses_created": report.licenses_created,
        "licenses_updated": report.licenses_updated, "rows_refused": len(report.errors)})
    session.commit()
    return report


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
