"""Hijri dates read from a sheet (the master sheet import, docs/features/branches.md).

The conversion is the tabular (arithmetic) Islamic calendar, which can differ from the Umm
al-Qura calendar used in Saudi Arabia by a day, rarely two. It is therefore used only to
CHECK a Hijri cell against the Gregorian date next to it (a warning, never a value): the
Gregorian date is the one that is stored. Pure: no DB, no network.
"""
import re
from datetime import date

_EPOCH = 227015                     # fixed day number of 1 Muharram 1 AH (Julian 622-07-16)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_PARTS = re.compile(r"^(\d{1,4})\D(\d{1,2})\D(\d{1,4})$")
YEARS = (1300, 1600)


def to_gregorian(year: int, month: int, day: int) -> date:
    """The Gregorian date of a Hijri date (tabular calendar). Raises ValueError when the
    Hijri date cannot exist."""
    leap = (14 + 11 * year) % 30 < 11
    length = 30 if month % 2 or (month == 12 and leap) else 29
    if not (1 <= month <= 12 and 1 <= day <= length and YEARS[0] <= year <= YEARS[1]):
        raise ValueError("not a Hijri date")
    fixed = (_EPOCH - 1 + (year - 1) * 354 + (3 + 11 * year) // 30
             + 29 * (month - 1) + month // 2 + day)
    return date.fromordinal(fixed)


def parse(text: str) -> date | None:
    """A Hijri cell ("1447/05/12", "12-05-1447", Arabic digits, a trailing "هـ") as its
    Gregorian date, or None when it cannot be read."""
    cleaned = text.translate(_DIGITS).replace("هـ", "").replace("ه", "").strip()
    cleaned = cleaned.split(" ")[0]          # a cell Excel took for a date: "1447-05-12 00:00:00"
    found = _PARTS.match(cleaned)
    if found is None:
        return None
    a, month, b = (int(x) for x in found.groups())
    year, day = (a, b) if a > 31 else (b, a)
    try:
        return to_gregorian(year, month, day)
    except ValueError:
        return None


def mismatch(gregorian: date, hijri_text: str, tolerance: int = 1) -> bool:
    """True when a Hijri cell is present and is not the Gregorian date (± tolerance days).
    An unreadable Hijri cell counts as a mismatch."""
    if not hijri_text.strip():
        return False
    other = parse(hijri_text)
    return other is None or abs((other - gregorian).days) > tolerance
