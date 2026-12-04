"""Alert rules engine: decides what to do based on days left."""
from datetime import date

from .models import Alert, License, RenewalJob

# (min_days_left_inclusive_upper, level, action)
RULES = [
    (7,  "critical", "إنذار أحمر: الترخيص ينتهي خلال أسبوع — خطر غرامة/إغلاق"),
    (30, "escalate", "تصعيد للمدير: الترخيص ينتهي خلال 30 يوم"),
    (60, "warn",     "بدء التجديد: الترخيص ينتهي خلال 60 يوم"),
    (90, "info",     "تذكير: راجع متطلبات التجديد (عقد الإيجار، الدفاع المدني)"),
]


def evaluate(lic: License, today: date | None = None) -> tuple[str, str] | None:
    days = lic.days_left(today)
    if days < 0:
        return "critical", f"منتهي منذ {-days} يوم!"
    for limit, level, msg in RULES:
        if days <= limit:
            return level, f"{msg} (متبقي {days} يوم)"
    return None


def check_dependencies(lic: License) -> list[str]:
    """Balady renewal usually needs a valid civil-defense certificate."""
    issues = []
    if lic.type == "balady":
        cd = [l for l in lic.branch.licenses if l.type == "civil_defense"]
        if not cd:
            issues.append("لا توجد شهادة دفاع مدني مسجلة لهذا الفرع")
        elif min(c.expiry_date for c in cd) < lic.expiry_date:
            issues.append("شهادة الدفاع المدني تنتهي قبل ترخيص بلدي — جدّدها أولاً")
    return issues


def run(session, today: date | None = None) -> list[Alert]:
    created = []
    for lic in session.query(License).all():
        result = evaluate(lic, today)
        if not result:
            continue
        level, msg = result
        deps = check_dependencies(lic)
        if deps:
            msg += " | ⚠ " + " ؛ ".join(deps)
        alert = Alert(license_id=lic.id, level=level, message=msg)
        session.add(alert)
        created.append(alert)
        if level in ("warn", "escalate", "critical") and lic.status == "active":
            session.add(RenewalJob(license_id=lic.id))
            lic.status = "renewing"
    session.commit()
    return created
