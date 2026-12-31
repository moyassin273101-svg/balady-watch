"""Pure checks of one violation item sent by the snapshot robot (SNAPSHOT_CONTRACT.md §4).

No DB, no clock of its own: `today` is passed in. The result splits the item into the values
the platform trusts and the reason codes of what it will not guess at.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from app.models.violations import INVOICE_STATUSES, VIOLATION_STATUSES

NUMBER = re.compile(r"^[A-Za-z0-9/-]{1,64}$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOOKS_LIKE_DATE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}")
NATIONAL_ID = re.compile(r"^[12][0-9]{9}$")      # checked on ASCII digits (see _ascii)
ID_INSIDE = re.compile(r"(?<![0-9])[12][0-9]{9}(?![0-9])")     # one written inside a text
CR_NUMBER = re.compile(r"^[0-9]{10}$")           # a Commercial Register number
MAX_FINE = Decimal("10000000")
MAX_OBJECTION_DAYS = 90
REPEAT_FROM = 2                 # a repeat count from which the violation is escalated
TEXT_LIMITS = {"description": 2000, "municipality": 200, "regulation_item": 500,
               "license_no": 64, "invoice_no": 64, "establishment_name": 200,
               "license_type": 100, "notes": 2000, "raw_status": 100}
# Text stored as it is, unless a number that looks like a national ID is anywhere in it.
DETAIL_FIELDS = ("invoice_no", "establishment_name", "license_type", "notes", "raw_status")
FIELDS = ("description", "detected_on", "license_no", "municipality", "regulation_item",
          "repeat_count", "units", "objection_deadline", "status", "fine_amount",
          "invoice_status", "cr_number", *DETAIL_FIELDS)
# Free text of the portal: a national ID written in one is never stored either.
FREE_TEXT = ("description", "municipality", "regulation_item")


class Invalid(Exception):
    """The item cannot be stored at all (Arabic detail)."""


@dataclass
class Checked:
    number: str
    values: dict[str, Any] = field(default_factory=dict)   # trusted values only
    faults: list[str] = field(default_factory=list)        # reason codes, in order

    def fault(self, code: str) -> None:
        if code not in self.faults:
            self.faults.append(code)


def check_item(item: dict[str, Any], today: date) -> Checked:
    number = item.get("violation_no")
    if not isinstance(number, str) or not NUMBER.fullmatch(number):
        raise Invalid("رقم المخالفة مطلوب (حروف إنجليزية وأرقام و/ و- حتى 64)")
    out = Checked(number)
    for name, limit in TEXT_LIMITS.items():
        value = item.get(name)
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            raise Invalid(f"الحقل {name} نص حتى {limit} حرف")
    _text(out, item)
    _license(out, item.get("license_no"))
    _details(out, item)
    _dates(out, item, today)
    _fine(out, item.get("fine_amount"))
    _choice(out, item, "status", VIOLATION_STATUSES)
    _choice(out, item, "invoice_status", INVOICE_STATUSES)
    for name in ("repeat_count", "units"):
        value = item.get(name)
        if type(value) is int and 0 <= value <= 9999:
            out.values[name] = value
        elif value is not None:
            out.fault("count_unreadable")
    return out


def _clean(value: object) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def has_national_id(value: object) -> bool:
    """A number that looks like a national ID anywhere in the text, in any digits."""
    return isinstance(value, str) and ID_INSIDE.search(_ascii(value)) is not None


def _text(out: Checked, item: dict[str, Any]) -> None:
    unread = item.get("details_read") is False or _clean(item.get("description")) is None
    if unread:
        out.fault("details_unread")
    for name in FREE_TEXT:
        value = _clean(item.get(name))
        if value is None or (unread and name == "description"):
            continue
        if has_national_id(value):
            out.fault("value_is_national_id")       # never stored, never logged
        else:
            out.values[name] = value


def _license(out: Checked, value: object) -> None:
    text = _clean(value)
    if text is None:
        return
    if _is_national_id(text):
        out.fault("license_is_national_id")         # never stored, never logged
        return
    out.values["license_no"] = text


def _ascii(text: str) -> str:
    """The text with every Unicode decimal digit (Arabic-Indic, fullwidth...) as ASCII."""
    return "".join(str(unicodedata.decimal(c, c)) for c in text)


def _is_national_id(text: str) -> bool:
    """A national ID, or any number not written in ASCII digits: never stored."""
    ascii_text = _ascii(text)
    return bool(NATIONAL_ID.match(ascii_text) or (ascii_text != text and ascii_text.isdigit()))


def _details(out: Checked, item: dict[str, Any]) -> None:
    """The invoice number, the establishment, the license type, the notes, the portal's own
    status text, and the Commercial Register number."""
    for name in DETAIL_FIELDS:
        text = _clean(item.get(name))
        if text is None:
            continue
        if _is_national_id(text) or has_national_id(text):
            out.fault("value_is_national_id")       # never stored, never logged
        else:
            out.values[name] = text
    cr = item.get("cr_number")
    if cr is None or (isinstance(cr, str) and not cr.strip()):
        return
    if isinstance(cr, str) and CR_NUMBER.fullmatch(cr.strip()):
        out.values["cr_number"] = cr.strip()     # the CR's own shape overlaps a national ID's
    else:
        out.fault("cr_unreadable")


def unpaid_fine(invoice_status: object, fine_amount: object) -> bool:
    """A fine the portal says is not paid: invoice `unpaid` and an amount above zero.
    False for a value that is not set (None), as on a new row."""
    return invoice_status == "unpaid" and isinstance(fine_amount, Decimal) and fine_amount > 0


def repeated(repeat_count: object) -> bool:
    """A repeat count of REPEAT_FROM or more; False when it is not set (None)."""
    return type(repeat_count) is int and repeat_count >= REPEAT_FROM


def objection_open(status: object, deadline: object, today: date) -> bool:
    """The violation can still be objected to: open, with a stored deadline not yet past."""
    return status == "open" and isinstance(deadline, date) and today <= deadline


def _date(out: Checked, value: object) -> date | None:
    if value is None:
        return None
    if not isinstance(value, str) or not ISO_DATE.match(value):
        out.fault("date_format")
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        out.fault("date_format")
        return None


def dates_agree(detected: date | None, deadline: date | None) -> bool:
    return detected is None or deadline is None or (
        detected <= deadline <= detected + timedelta(days=MAX_OBJECTION_DAYS))


def _dates(out: Checked, item: dict[str, Any], today: date) -> None:
    detected = _date(out, item.get("detected_on"))
    deadline = _date(out, item.get("objection_deadline"))
    bad = (detected is not None and detected > today + timedelta(days=1)) or not dates_agree(
        detected, deadline)
    if bad:                     # often a swapped day and month: neither date is trusted
        out.fault("dates_inconsistent")
        return
    if detected is not None:
        out.values["detected_on"] = detected
    if deadline is not None:
        out.values["objection_deadline"] = deadline


def _fine(out: Checked, value: object) -> None:
    if value is None:
        return
    if isinstance(value, str) and LOOKS_LIKE_DATE.search(value):
        out.fault("shifted_columns")
        return
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        out.fault("fine_unreadable")
        return
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation:
        out.fault("fine_unreadable")
        return
    if not amount.is_finite() or not 0 <= amount <= MAX_FINE:
        out.fault("fine_unreadable")
        return
    out.values["fine_amount"] = amount.quantize(Decimal("0.01"))


def _choice(out: Checked, item: dict[str, Any], name: str, allowed: tuple[str, ...]) -> None:
    value = item.get(name)
    if value is None:
        return
    if value in allowed:
        out.values[name] = value
    else:
        out.fault("status_unknown")
