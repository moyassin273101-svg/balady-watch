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


def evaluate(lic: License, today: date | None = None) -> tuple[str, str] | None:
    """Return (level, message) for a license, or None if no alert is due."""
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
    older expired records are ignored once a renewed one exists.
    """
    issues: list[str] = []
    if lic.type == "balady":
        cd = [l for l in lic.branch.licenses if l.type == "civil_defense"]
        if not cd:
            issues.append("لا توجد شهادة دفاع مدني مسجلة لهذا الفرع")
        elif max(c.expiry_date for c in cd) < lic.expiry_date:
            issues.append("شهادة الدفاع المدني تنتهي قبل ترخيص بلدي — جدّدها أولاً")
    return issues
