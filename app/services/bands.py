"""License bands (docs/features/license-dashboard-api.md): ONE band per current license, no
overlap, computed on the server with the Riyadh date. The first match wins:

    cancelled > suspended > expired > in_renewal > d0_30 > d31_60 > d61_90 > valid

"expired" is the system status or an expiry date before today, so an expired license whose
renewal was submitted stays "expired"; "in_renewal" is the system status «قيد التجديد»
(app/services/renewal_status.py); d0_30 is 0 to 30 days left
(today included), and so on. The dashboard counts (GET /dashboard/licenses) and the list
filter (GET /assets?band=) use the same expression, so a card's count always equals the
total of its list.
"""
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, case, or_

from app.models import Asset

BANDS: tuple[str, ...] = ("cancelled", "suspended", "expired", "in_renewal", "d0_30",
                          "d31_60", "d61_90", "valid")
# (band, first day left, last day left) of the day windows.
WINDOWS: tuple[tuple[str, int, int], ...] = (("d0_30", 0, 30), ("d31_60", 31, 60),
                                             ("d61_90", 61, 90))
LABELS: dict[str, str] = {
    "cancelled": "ملغاة", "suspended": "موقوفة", "expired": "منتهية",
    "in_renewal": "قيد التجديد",
    "d0_30": "تنتهي خلال 30 يومًا", "d31_60": "تنتهي خلال 31–60 يومًا",
    "d61_90": "تنتهي خلال 61–90 يومًا", "valid": "سارية",
}


def band_of(status: str | None, expiry: date, day: date) -> str:
    """The band of one license (the same rule as band_expr, in Python)."""
    if status in ("cancelled", "suspended"):
        return status
    if status == "expired" or expiry < day:
        return "expired"
    if status == "in_renewal":
        return "in_renewal"
    left = (expiry - day).days
    return next((band for band, _, last in WINDOWS if left <= last), "valid")


def band_expr(day: date) -> ColumnElement[str]:
    """The band of Asset rows as a SQL expression (first match wins)."""
    return case(
        (Asset.status == "cancelled", "cancelled"),
        (Asset.status == "suspended", "suspended"),
        (or_(Asset.status == "expired", Asset.expiry_date < day), "expired"),
        (Asset.status == "in_renewal", "in_renewal"),
        *[(Asset.expiry_date <= day + timedelta(days=last), band) for band, _, last in WINDOWS],
        else_="valid")


def describe(day: date) -> list[dict[str, Any]]:
    """The bands with their boundaries for `day` (shown by the page, never recomputed)."""
    windows = {band: (first, last) for band, first, last in WINDOWS}
    out = []
    for band in BANDS:
        first, last = windows.get(band, (None, None))
        if band == "valid":
            first = WINDOWS[-1][2] + 1
        out.append({"key": band, "label": LABELS[band], "min_days": first, "max_days": last,
                    "from_date": day + timedelta(days=first) if first is not None else None,
                    "to_date": day + timedelta(days=last) if last is not None else None})
    return out
