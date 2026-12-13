"""Alert rules engine: pure decisions based on days left and license dependencies."""
from datetime import date

from .models import License

# (max_days_left_inclusive, level, message)
RULES: list[tuple[int, str, str]] = [
    (7,  "critical", "إنذار أحمر: الترخيص ينتهي خلال أسبوع — خطر غرامة/إغلاق"),
    (30, "escalate", "تصعيد للمدير: الترخيص ينتهي خلال 30 يومًا"),
    (60, "warn",     "بدء التجديد: الترخيص ينتهي خلال 60 يومًا"),
    (90, "info",     "تذكير: راجع متطلبات التجديد (عقد الإيجار، الدفاع المدني)"),
]

# Levels that should push the license into the UiPath renewal queue.
RENEWAL_LEVELS: frozenset[str] = frozenset({"warn", "escalate", "critical"})


# A license the authority suspended or cancelled is critical whatever its expiry date.
STATUS_ALERTS: dict[str, str] = {
    "suspended": "الترخيص موقوف من الجهة المُصدِرة: يلزم إجراء فوري لتفادي الغرامة أو الإغلاق",
    "cancelled": "الترخيص ملغى من الجهة المُصدِرة: يلزم إجراء فوري لتفادي الغرامة أو الإغلاق",
}
NOT_VALID: frozenset[str] = frozenset(STATUS_ALERTS)


def evaluate(lic: License, today: date | None = None) -> tuple[str, str] | None:
    """Return (level, message) for a license, or None if no alert is due."""
    if lic.status in STATUS_ALERTS:
        return "critical", STATUS_ALERTS[lic.status]
    days = lic.days_left(today)
    if days < 0:
        return "critical", f"منتهٍ منذ {-days} يوم!"
    for limit, level, msg in RULES:
        if days <= limit:
            return level, f"{msg} (متبقي {days} يوم)"
    return None


def check_dependencies(lic: License) -> list[str]:
    """Balady renewal usually needs a valid civil-defense certificate.

    The latest civil-defense certificate on the branch is the one that counts;
    older expired records are ignored once a renewed one exists. Archived (superseded)
    versions never count, and a suspended or cancelled certificate is not a valid one.
    """
    issues: list[str] = []
    if lic.type == "balady":
        cd = [l for l in lic.branch.licenses
              if l.type == "civil_defense" and l.superseded_at is None]
        valid = [c for c in cd if c.status not in NOT_VALID]
        if not cd:
            issues.append("لا توجد شهادة دفاع مدني مسجلة لهذا الفرع")
        elif not valid:
            issues.append("شهادة الدفاع المدني موقوفة أو ملغاة — عالجها أولاً")
        elif max(c.expiry_date for c in valid) < lic.expiry_date:
            issues.append("شهادة الدفاع المدني تنتهي قبل ترخيص بلدي — جدّدها أولاً")
    return issues
