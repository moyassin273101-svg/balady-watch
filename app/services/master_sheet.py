"""The owner's master sheet (docs/features/branches.md): one row per branch with all its
licenses. This module is the sheet's shape (exact Arabic headers, matched after trimming
spaces and newlines) and the pure reading of one row into its licenses. No DB.

Ignored columns (any column not listed here is ignored): «المدة المتبقية للرخصة» (computed
by the platform) and «نقل تصريح الدفاع المدني الي السجل الرئيسي» (owner: dropped).
"""
from dataclasses import dataclass
from datetime import date
from typing import Any

from app import hijri
from app.services.import_file import SheetSpec
from app.services.licenses import field_problems
from app.timeutil import riyadh_today

BRANCH_COLUMNS: dict[str, str] = {
    "code": "كود مايكروسوفت", "name": "الاسم - جديد", "municipality": "البلدية",
    "city": "المدينة", "region": "المنطقة",
}
# Descriptive branch fields, kept in branches.attributes {key: text}.
ATTRIBUTES: dict[str, str] = {
    "opening_date": "تاريخ إفتتاح المعرض", "showroom_status": "حالة المعرض",
    "licensed_area": "مساحة المعرض بالرخصة", "contract_area": "المساحة لدى العقود",
    "cr_number": "السجلات", "license_class": "تصنيف الرخصة", "signboard_size": "مقاس اللوحات",
}
LICENSE_COLUMNS: dict[str, str] = {
    "balady_number": "رقم الرخصة", "balady_hijri": "تاريخ انتهاءالهجري",
    "balady_expiry": "تاريخ انتهاء الرخصة-ميلادي", "balady_renewed": "تاريخ تجديد الرخصة",
    "balady_status": "حالة الرخصة", "balady_notes": "مشاكل الرخص",
    "cd_number": "رقم تصريح الدفاع المدني",
    "cd_expiry": "تاريخ الانتهاء تصريح الدفاع المدني ميلادي",
    "cd_hijri": "تاريخ الانتهاء تصريح الدفاع المدني هجري",
    "cd_notes": "ملاحظات الدفاع المدني",
    "board_expiry": "تاريخ انتهاء البوستر",
    "work24_expiry": "تاريخ انتهاء تصريح العمل 24 ساعه",
    "cleaning_number": "رقم عقد النظافة", "cleaning_expiry": "تاريخ انتهاء عقد النظافة",
}
COLUMNS = {**BRANCH_COLUMNS, **ATTRIBUTES, **LICENSE_COLUMNS}
DATES = ("opening_date", "balady_expiry", "balady_renewed", "cd_expiry", "board_expiry",
         "work24_expiry", "cleaning_expiry")
SPEC = SheetSpec(COLUMNS, DATES, frozenset(COLUMNS) - {"code", "name"})
# "منتهية" is not stored: whether a license is expired follows from its date (a warning
# when the sheet says expired and the date has not passed).
STATUSES: dict[str, str] = {
    "سارية": "active", "ساري": "active", "منتهية": "active", "منتهي": "active",
    "موقوفة": "suspended", "موقوف": "suspended", "ملغية": "cancelled", "ملغي": "cancelled",
    "ملغاة": "cancelled",
}


@dataclass(frozen=True)
class LicenseColumns:
    """Where one license of the row is: field names of COLUMNS (None: not in the sheet)."""
    kind: str
    expiry: str
    number: str | None = None
    hijri: str | None = None
    issue: str | None = None
    status: str | None = None
    notes: str | None = None


LICENSES: tuple[LicenseColumns, ...] = (
    LicenseColumns("balady", "balady_expiry", "balady_number", "balady_hijri",
                   "balady_renewed", "balady_status", "balady_notes"),
    LicenseColumns("civil_defense", "cd_expiry", "cd_number", "cd_hijri", notes="cd_notes"),
    LicenseColumns("ad_board_permit", "board_expiry"),
    LicenseColumns("work_permit_24h", "work24_expiry"),
    LicenseColumns("cleaning_contract", "cleaning_expiry", "cleaning_number"),
)


def attributes(row: dict[str, Any]) -> dict[str, str]:
    """The row's filled descriptive fields."""
    return {key: str(row[key]) for key in ATTRIBUTES if row.get(key)}


def _get(row: dict[str, Any], field: str | None) -> str:
    return (row.get(field) or "") if field else ""


def license_part(row: dict[str, Any], cols: LicenseColumns,
                 today: date | None = None) -> dict[str, Any]:
    """One license of the row: its fields, and whether it is skipped (no number or no
    Gregorian date: only this license, not the row), invalid (reasons) or usable. Warnings
    never block: a Hijri date that does not match the Gregorian one (± 1 day)."""
    today = today or riyadh_today()
    bad = set(row.get("bad_dates") or ())
    number, expiry_text = _get(row, cols.number) or None, row.get(cols.expiry)
    issue_text = _get(row, cols.issue) or None
    status_text, hijri_text = _get(row, cols.status), _get(row, cols.hijri)
    part: dict[str, Any] = {
        "kind": cols.kind, "number": number, "expiry_date": expiry_text,
        "issue_date": issue_text, "status": STATUSES.get(status_text, "active"),
        "notes": _get(row, cols.notes) or None, "skip": None, "hijri_only": False,
        "reasons": [], "warnings": []}
    if cols.expiry in bad:
        part["reasons"].append("تاريخ الانتهاء الميلادي غير صالح (المتوقع YYYY-MM-DD أو "
                               "DD/MM/YYYY)")
    elif not expiry_text or (cols.number and not number):
        part["skip"] = "لا يوجد رقم أو تاريخ انتهاء ميلادي"
        if not expiry_text and hijri_text:
            part["hijri_only"] = True
            part["warnings"].append("التاريخ الهجري وحده لا يُستخدم؛ أضف التاريخ الميلادي")
        return part
    if status_text and status_text not in STATUSES:
        part["reasons"].append(f"حالة الرخصة غير معروفة: {status_text[:40]}")
    if cols.issue in bad:
        part["warnings"].append("تاريخ التجديد غير صالح؛ لم يُستخدم")
        part["issue_date"] = None
    expiry = date.fromisoformat(expiry_text) if expiry_text else None
    issue = date.fromisoformat(part["issue_date"]) if part["issue_date"] else None
    part["reasons"].extend(field_problems(cols.kind, number, issue, expiry))
    if status_text in ("منتهية", "منتهي") and expiry is not None and expiry >= today:
        part["warnings"].append("الحالة «منتهية» وتاريخ الانتهاء لم يمرّ؛ اعتُمد التاريخ")
    if expiry is not None and hijri.mismatch(expiry, hijri_text):
        part["warnings"].append("التاريخ الهجري لا يطابق التاريخ الميلادي؛ اعتُمد الميلادي")
    return part
