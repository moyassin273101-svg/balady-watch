"""Reading an uploaded Excel sheet safely (license import through the API).

Only .xlsx: the content is checked, not the name. Refused before a cell is read: a file
that is not a zip, a macro workbook (.xlsm), an archive that unpacks to more than
MAX_UNZIPPED, and any XML part with a DOCTYPE or ENTITY declaration (openpyxl parses XML
with the standard library, which does not stop entity-expansion attacks by itself).
openpyxl never evaluates a formula; the sheet is opened with data_only=False, so a formula
cell arrives as its text and the row is refused instead of trusting a cached value.
Limits: MAX_BYTES, MAX_ROWS data rows, MAX_CELL characters per cell.
"""
import io
import zipfile
from typing import Any

from openpyxl import load_workbook

from app.services.importer import (
    COL_CITY,
    COL_CODE,
    COL_EXPIRY,
    COL_NAME,
    COL_NUMBER,
    COL_TYPE,
    HEADERS,
    ImportFileError,
    _parse_date,
    _text,
    write_template,
)

MAX_BYTES = 5 * 1024 * 1024
MAX_UNZIPPED = 50 * 1024 * 1024
MAX_ROWS = 2000
MAX_CELL = 200
NOT_XLSX = "يجب أن يكون الملف بصيغة ‎.xlsx"
FORMULA = "تحتوي الخلية على معادلة؛ أدخل القيمة نفسها"
_FIELDS = {"code": COL_CODE, "name": COL_NAME, "city": COL_CITY, "type": COL_TYPE,
           "number": COL_NUMBER, "expiry": COL_EXPIRY}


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
            if sum(m.file_size for m in members) > MAX_UNZIPPED:
                raise ImportFileError("الملف أكبر من المسموح بعد فك الضغط")
            types = archive.read("[Content_Types].xml").lower()
            if any(n.endswith("vbaproject.bin") for n in names) or b"macroenabled" in types:
                raise ImportFileError("ملفات الماكرو (‎.xlsm) غير مقبولة؛ احفظ الملف بصيغة ‎.xlsx")
            for member in members:
                if member.filename.lower().endswith((".xml", ".rels", ".vml")):
                    part = archive.read(member)
                    if b"<!DOCTYPE" in part or b"<!ENTITY" in part:
                        raise ImportFileError("الملف يحتوي على تعريفات XML غير مقبولة")
    except (zipfile.BadZipFile, KeyError, OSError):
        raise ImportFileError(NOT_XLSX) from None


def _cell(value: object, problems: list[str]) -> str:
    text = _text(value)
    if text.startswith("="):
        problems.append(FORMULA)
        return ""
    if len(text) > MAX_CELL:
        problems.append(f"قيمة أطول من {MAX_CELL} حرفًا")
        return text[:MAX_CELL]
    return text


def read_rows(data: bytes) -> list[dict[str, Any]]:
    """The sheet's data rows as text: row number, code, name, city, type, number, expiry
    (ISO or null) and the problems found while reading the row. Raises ImportFileError for a
    file that cannot be used at all."""
    check_archive(data)
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
    except Exception:
        raise ImportFileError("تعذّر فتح ملف Excel — تأكد أنه بصيغة ‎.xlsx") from None
    try:
        rows = book.worksheets[0].iter_rows(values_only=True)
        header = [_text(h) for h in next(rows, ())]
        missing = [h for h in HEADERS if h not in header]
        if missing:
            raise ImportFileError("أعمدة ناقصة في الملف: " + "، ".join(missing))
        at = {field: header.index(col) for field, col in _FIELDS.items()}
        out: list[dict[str, Any]] = []
        for number, values in enumerate(rows, start=2):
            if all(_text(v) == "" for v in values):
                continue
            if len(out) >= MAX_ROWS:
                raise ImportFileError(f"الملف يحتوي على أكثر من {MAX_ROWS} صف؛ قسِّمه")
            problems: list[str] = []
            raw = {f: values[i] if i < len(values) else None for f, i in at.items()}
            row = {f: _cell(raw[f], problems) for f in ("code", "name", "city", "type",
                                                         "number")}
            expiry = None if _text(raw["expiry"]).startswith("=") else _parse_date(raw["expiry"])
            if _text(raw["expiry"]).startswith("="):
                problems.append(FORMULA)
            out.append({"row": number, **row, "expiry": expiry.isoformat() if expiry else None,
                        "problems": list(dict.fromkeys(problems))})
        return out
    finally:
        book.close()


def template_bytes() -> bytes:
    """The empty import template (.xlsx) with the expected header row."""
    buffer = io.BytesIO()
    write_template(buffer)
    return buffer.getvalue()
