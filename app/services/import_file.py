"""Reading an uploaded Excel sheet safely (license import through the API).

Only .xlsx: the content is checked, not the name. Refused before a cell is read
(check_archive): a file that is not a zip, a macro workbook (.xlsm), more than MAX_MEMBERS
parts, a part over MAX_PART or MAX_UNZIPPED in total (openpyxl loads the shared strings and
styles whole, so the budget is what a sheet of MAX_ROWS rows needs), and any XML part that
is not UTF-8 or declares a DOCTYPE or ENTITY. That is the first layer; the second is
defusedxml, a declared dependency that openpyxl uses for every XML part when it is
installed (`openpyxl.DEFUSEDXML`): without it read_rows refuses to open a workbook.
Reading is bounded too: at most SCAN_ROWS sheet rows and SCAN_COLS columns are visited
whatever the sheet claims (a "row 99999999999" would otherwise be padded with empty rows),
and a value that is not plain text, a number or a date (a formula, an array formula) makes
its row invalid: openpyxl never evaluates a formula and no cached result is trusted.
Limits: MAX_BYTES, MAX_ROWS data rows, MAX_CELL characters per cell.
"""
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import openpyxl
from openpyxl import load_workbook

from app.services.importer import (
    COL_CITY,
    COL_CODE,
    COL_EXPIRY,
    COL_NAME,
    COL_NUMBER,
    COL_TYPE,
    ImportFileError,
    _parse_date,
    _text,
    write_template,
)

MAX_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED = 20 * 1024 * 1024
MAX_PART = 8 * 1024 * 1024
MAX_MEMBERS = 200
MAX_ROWS = 2000
SCAN_ROWS = MAX_ROWS + 1000          # the header and blank rows are visited too
SCAN_COLS = 50
MAX_CELL = 200
NOT_XLSX = "يجب أن يكون الملف بصيغة ‎.xlsx"
FORMULA = "تحتوي الخلية على معادلة؛ أدخل القيمة نفسها"
BAD_XML = "الملف يحتوي على محتوى XML غير مقبول"
TOO_BIG = "محتوى الملف أكبر من المسموح؛ قسِّمه أو احذف الأوراق الزائدة"
_FIELDS = {"code": COL_CODE, "name": COL_NAME, "city": COL_CITY, "type": COL_TYPE,
           "number": COL_NUMBER, "expiry": COL_EXPIRY}
_ENCODING = re.compile(rb"""encoding\s*=\s*["']([^"']+)["']""")
_PLAIN = (str, int, float, bool, date, datetime)


def _check_xml(part: bytes) -> None:
    """A part that an XML parser could read must be UTF-8 without DOCTYPE or ENTITY."""
    head = part[:4]
    if head[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in head:
        raise ImportFileError(BAD_XML)                      # UTF-16 / UTF-32
    body = part.removeprefix(b"\xef\xbb\xbf").lstrip()
    if not body.startswith(b"<"):
        return                                              # not XML (an image, a binary)
    declared = _ENCODING.search(body[:200]) if body.startswith(b"<?xml") else None
    if declared and declared.group(1).lower() not in (b"utf-8", b"utf8", b"us-ascii"):
        raise ImportFileError(BAD_XML)
    if b"<!DOCTYPE" in part or b"<!ENTITY" in part:
        raise ImportFileError(BAD_XML)


def check_archive(data: bytes) -> None:
    """Refuse anything that is not a plain, small .xlsx. Raises ImportFileError."""
    if not data.startswith(b"PK\x03\x04"):
        raise ImportFileError(NOT_XLSX)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            names = {m.filename.lower() for m in members}
            if "xl/workbook.xml" not in names:
                raise ImportFileError(NOT_XLSX)
            if (len(members) > MAX_MEMBERS or any(m.file_size > MAX_PART for m in members)
                    or sum(m.file_size for m in members) > MAX_UNZIPPED):
                raise ImportFileError(TOO_BIG)
            types = archive.read("[Content_Types].xml").lower()
            if any(n.endswith("vbaproject.bin") for n in names) or b"macroenabled" in types:
                raise ImportFileError("ملفات الماكرو (‎.xlsm) غير مقبولة؛ احفظ الملف بصيغة ‎.xlsx")
            for member in members:                          # every part, whatever its name
                _check_xml(archive.read(member))
    except (zipfile.BadZipFile, KeyError, OSError):
        raise ImportFileError(NOT_XLSX) from None


def _cell(value: object, problems: list[str]) -> str:
    if value is not None and not isinstance(value, _PLAIN):
        problems.append(FORMULA)                            # ArrayFormula, DataTableFormula
        return ""
    text = _text(value)
    if text.startswith("="):
        problems.append(FORMULA)
        return ""
    if len(text) > MAX_CELL:
        problems.append(f"قيمة أطول من {MAX_CELL} حرفًا")
        return text[:MAX_CELL]
    return text


@dataclass(frozen=True)
class SheetSpec:
    """The columns a sheet is read with: {field: header}; the `dates` fields are parsed as
    dates; an `optional` column may be missing (its cells read as empty)."""
    columns: dict[str, str]
    dates: tuple[str, ...] = ()
    optional: frozenset[str] = frozenset()


LICENSES = SheetSpec(_FIELDS, ("expiry",))


def header_key(value: object) -> str:
    """A header as it is matched: trimmed, inner spaces and newlines collapsed."""
    return " ".join(_text(value).split())


def _rows(sheet: Any, spec: SheetSpec) -> tuple[list[dict[str, Any]], list[str]]:
    rows = sheet.iter_rows(min_row=1, max_row=SCAN_ROWS + 1, max_col=SCAN_COLS,
                           values_only=True)
    header = [header_key(h) for h in next(rows, ())]
    wanted = {field: header_key(col) for field, col in spec.columns.items()}
    absent = [f for f, col in wanted.items() if col not in header]
    missing = [spec.columns[f] for f in absent if f not in spec.optional]
    if missing:
        raise ImportFileError("أعمدة ناقصة في الملف: " + "، ".join(missing))
    at = {field: header.index(col) for field, col in wanted.items() if field not in absent}
    columns, dates = spec.columns, spec.dates
    out: list[dict[str, Any]] = []
    for number, values in enumerate(rows, start=2):
        if number > SCAN_ROWS:
            raise ImportFileError(f"الورقة أطول من {SCAN_ROWS} صف؛ احذف الصفوف الفارغة أو "
                                  "قسِّم الملف")
        if all(v is None or _text(v) == "" for v in values):
            continue
        if len(out) >= MAX_ROWS:
            raise ImportFileError(f"الملف يحتوي على أكثر من {MAX_ROWS} صف؛ قسِّمه")
        problems: list[str] = []
        raw = {f: values[at[f]] if f in at and at[f] < len(values) else None
               for f in columns}
        row: dict[str, Any] = {f: _cell(raw[f], problems) for f in columns if f not in dates}
        for field in dates:
            when = raw[field]
            if when is not None and not isinstance(when, _PLAIN) or _text(when).startswith("="):
                problems.append(FORMULA)
                when = None
            parsed = _parse_date(when)
            row[field] = parsed.isoformat() if parsed else None
            if parsed is None and _text(when):
                row.setdefault("bad_dates", []).append(field)
        out.append({"row": number, **row, "problems": list(dict.fromkeys(problems))})
    return out, [spec.columns[f] for f in absent]


def read_rows(data: bytes) -> list[dict[str, Any]]:
    """The license import's rows (code, name, city, type, number, expiry): read_sheet."""
    return read_sheet(data, LICENSES)[0]


def read_sheet(data: bytes, spec: SheetSpec) -> tuple[list[dict[str, Any]], list[str]]:
    """The first sheet's data rows: row number, one text value per field of the spec, the
    date fields as ISO or null (an unreadable one listed in `bad_dates`), and the problems
    found while reading the row; and the optional columns the sheet does not have. Raises
    ImportFileError for a file that cannot be used at all (its content is never logged)."""
    # Fail closed: defusedxml must be the parser of every part. With lxml installed openpyxl
    # would read half of them with lxml instead, so that is refused too.
    if not openpyxl.DEFUSEDXML or openpyxl.LXML:
        raise ImportFileError("قراءة ملفات Excel غير متاحة الآن؛ راجع مدير النظام")
    check_archive(data)
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception:
        raise ImportFileError("تعذّر فتح ملف Excel — تأكد أنه بصيغة ‎.xlsx") from None
    try:
        if not book.worksheets:
            raise ImportFileError(NOT_XLSX)
        return _rows(book.worksheets[0], spec)
    except ImportFileError:
        raise
    except Exception:
        raise ImportFileError("تعذّرت قراءة ورقة Excel؛ أعد حفظ الملف بصيغة ‎.xlsx") from None
    finally:
        book.close()


def template_bytes() -> bytes:
    """The empty import template (.xlsx) with the expected header row."""
    buffer = io.BytesIO()
    write_template(buffer)
    return buffer.getvalue()
