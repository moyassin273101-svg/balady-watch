"""Task email content (DESIGN §5): subject `[BW-CASE-000123] مطلوب: <step> — <branch>`,
the branch, the license and its expiry, what is required, the due date, and two buttons
("فتح المهمة", "تم التنفيذ") that carry the one-time link token. Jinja2: the HTML part is
autoescaped, the plain-text part is not (it is never parsed as HTML); Arabic, right to left. Times are shown in Riyadh time (UTC+3, no daylight saving).
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from jinja2 import Environment

from app.models import Notification, Violation, case_ref
from app.portals import kind_labels
from app.violation_rules import repeated

RIYADH = timedelta(hours=3)
PREFIX = {"assigned": "مطلوب", "reminder": "تذكير", "overdue": "متأخرة",
          "escalated": "تصعيد", "returned": "مرتجعة للتعديل", "nafath": "عاجل — موافقة نفاذ"}
LEAD = {
    "assigned": "أُسندت إليك مهمة جديدة.",
    "reminder": "تذكير: انقضى نصف الوقت المحدد للمهمة.",
    "overdue": "تجاوزت المهمة موعدها النهائي.",
    "escalated": "صُعِّدت المهمة وتتطلب تدخلك.",
    "returned": "أُعيدت إليك المهمة لتعديلها — السبب أدناه.",
    "nafath": "يطلب الروبوت موافقة نفاذ الآن: افتح تطبيق نفاذ ووافق على الرقم.",
}

_env = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
_HTML = _env.from_string("""<!DOCTYPE html>
<html lang="ar" dir="rtl"><body style="font-family:Tahoma,Arial,sans-serif;direction:rtl">
<p>مرحبًا {{ name }}،</p>
<p><strong>{{ lead }}</strong></p>
<table cellpadding="6" style="border-collapse:collapse">
{% for label, value in rows %}<tr><td><strong>{{ label }}</strong></td><td>{{ value }}</td></tr>
{% endfor %}</table>
<p>
<a href="{{ open_url }}" style="background:#1d4ed8;color:#fff;padding:10px 18px;text-decoration:none">فتح المهمة</a>
&nbsp;
<a href="{{ done_url }}" style="background:#15803d;color:#fff;padding:10px 18px;text-decoration:none">تم التنفيذ</a>
</p>
<p style="color:#666;font-size:12px">هذا الرابط خاص بك، ويُستخدم مرة واحدة حتى {{ expires }} بعد تسجيل الدخول.</p>
</body></html>""")
# Plain text is not HTML: escaping would turn the link's "&action=complete" into "&amp;...".
# The HTML email above keeps autoescape; this environment renders only the text/plain part.
# nosemgrep: python.jinja2.security.audit.autoescape-disabled-false.incorrect-autoescape-disabled - text/plain email, never rendered as HTML
_text_env = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True)  # nosec B701 - text/plain part only; the HTML part autoescapes
_TEXT = _text_env.from_string("""مرحبًا {{ name }}،
{{ lead }}
{% for label, value in rows %}{{ label }}: {{ value }}
{% endfor %}
فتح المهمة: {{ open_url }}
تم التنفيذ: {{ done_url }}

هذا الرابط خاص بك، ويُستخدم مرة واحدة حتى {{ expires }} بعد تسجيل الدخول.
""")


@dataclass(frozen=True)
class Email:
    subject: str
    text: str
    html: str


def local(at: datetime | None) -> str:
    return (at + RIYADH).strftime("%Y-%m-%d %H:%M") + " (توقيت الرياض)" if at else "—"


def _violation_rows(v: Violation) -> list[tuple[str, str]]:
    """What the case is about: the violation, its fine, its objection deadline."""
    rows = [("رقم المخالفة", str(v.violation_no))]
    if v.fine_amount is not None:
        rows.append(("قيمة الغرامة", f"{v.fine_amount:.2f} ريال"))
    if v.objection_deadline is not None:
        rows.append(("آخر موعد للاعتراض", str(v.objection_deadline)))
    if repeated(v.repeat_count):
        rows.append(("عدد مرات التكرار", str(v.repeat_count)))
    return rows


def render(note: Notification, open_url: str, done_url: str, expires: datetime,
           today: date) -> Email:
    task, user = note.task, note.user
    case, asset = task.case, task.case.asset
    branch = asset.branch
    subject = f"[{case_ref(case.id)}] {PREFIX[note.kind]}: {task.step.name} — {branch.name}"
    rows = [("الفرع", f"{branch.name} ({branch.code})"),
            ("الترخيص", f"{kind_labels().get(asset.kind, asset.kind)} — {asset.number or '—'}"),
            ("تاريخ الانتهاء", str(asset.expiry_date) if asset.expiry_date else "—"),
            ("الأيام المتبقية", str((asset.expiry_date - today).days)
             if asset.expiry_date else "—"),
            ("المطلوب", task.step.name),
            ("آخر موعد", local(task.due_at))]
    if case.violation is not None:
        rows[2:2] = _violation_rows(case.violation)
    if task.step.requires_evidence:
        rows.append(("الإثبات", "يجب رفع إثبات (PDF أو صورة) قبل الضغط على «تم التنفيذ»"))
    reason = (task.check_result or {}).get("reason")
    if reason and note.kind in ("returned", "escalated"):
        rows.append(("السبب", reason))
    if task.note and note.kind == "nafath":
        rows.append(("نفاذ", task.note))
    values = {"name": user.display_name or user.email, "lead": LEAD[note.kind], "rows": rows,
              "open_url": open_url, "done_url": done_url,
              "expires": local(expires)}
    return Email(subject[:300], _TEXT.render(**values), _HTML.render(**values))
