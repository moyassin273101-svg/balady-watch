"""Create licenses from AI-extracted certificate data."""
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.models import Branch, License
from app.portals import asset_kinds
from app.services import audit, supersede

# Fields shown for review after extraction.
REVIEW_FIELDS: tuple[str, ...] = ("type", "number", "issue_date", "expiry_date")
LOW_CONFIDENCE = 0.7


def uncertain_fields(data: dict) -> set[str]:
    """Fields the user should double-check: flagged by the model, missing,
    or all of them when overall confidence is low."""
    flagged = {f for f in data.get("uncertain_fields") or [] if f in REVIEW_FIELDS}
    missing = {f for f in REVIEW_FIELDS if data.get(f) in (None, "")}
    try:
        confidence = float(data.get("confidence"))
    except (TypeError, ValueError):
        confidence = 0.0
    low = set(REVIEW_FIELDS) if confidence < LOW_CONFIDENCE else set()
    return flagged | missing | low


class ExtractionError(ValueError):
    """Extractor output is unusable. The message is user-facing (Arabic)."""


def _parse_date(value: object, label: str, required: bool) -> date | None:
    if value in (None, ""):
        if required:
            raise ExtractionError(
                f"لم يتم العثور على {label} في الشهادة — راجع الملف أو أدخل التاريخ يدويًا"
            )
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ExtractionError(
            f"{label} غير صالح ({value}) — المتوقع بالصيغة YYYY-MM-DD"
        ) from None


MAX_NUMBER = 64
YEARS = (2000, 2100)            # outside it the date is a typo or an unconverted Hijri date


def field_problems(kind: object, number: object, issue: date | None,
                   expiry: date | None) -> list[str]:
    """What is wrong with a license's fields (Arabic, one sentence each); empty when they
    can be saved. The same rules for the reviewed upload and for an imported row."""
    problems: list[str] = []
    if kind not in asset_kinds():
        problems.append("نوع الترخيص غير معروف")
    if number is not None and len(str(number)) > MAX_NUMBER:
        problems.append(f"رقم الترخيص أطول من {MAX_NUMBER} حرفًا")
    if expiry is None:
        problems.append("تاريخ الانتهاء مطلوب")
    for label, value in (("تاريخ الانتهاء", expiry), ("تاريخ الإصدار", issue)):
        if value is not None and not YEARS[0] <= value.year <= YEARS[1]:
            problems.append(f"{label} خارج المدى المقبول ({YEARS[0]}–{YEARS[1]})")
    if issue is not None and expiry is not None and issue > expiry:
        problems.append("تاريخ الإصدار بعد تاريخ الانتهاء")
    return problems


def asset_fields(lic: License) -> dict[str, object]:
    """What audit_log keeps of a license (asset.create / asset.update)."""
    return {"branch_id": lic.branch_id, "kind": lic.type, "number": lic.number,
            "issue_date": lic.issue_date.isoformat() if lic.issue_date else None,
            "expiry_date": lic.expiry_date.isoformat()}


def create_from_extraction(session: Session, branch: Branch, data: dict,
                           source_file: str | None = None,
                           actor: audit.Actor = audit.SYSTEM) -> License:
    """Validate extractor output and persist a License (audited: asset.create). Commits.
    The one-step path (the deprecated POST /licenses/upload and the CLI): the branch's
    current license of the kind is archived like in the reviewed upload, but nobody can be
    asked about a running case, so that case raises SupersedeError and nothing is saved.

    Raises ExtractionError (Arabic message) if dates are missing or invalid.
    """
    expiry = _parse_date(data.get("expiry_date"), "تاريخ الانتهاء", required=True)
    issue = _parse_date(data.get("issue_date"), "تاريخ الإصدار", required=False)
    lic_type = data.get("type")
    lic = License(
        tenant_id=branch.tenant_id,
        branch_id=branch.id,
        type=lic_type if lic_type in asset_kinds() else "other",
        number=data.get("number"),
        issue_date=issue,
        expiry_date=expiry,
        source_file=source_file,
    )
    session.add(lic)
    session.flush()
    try:
        archived = supersede.supersede(session, lic, actor, datetime.utcnow())
    except supersede.SupersedeError:
        session.rollback()
        raise
    audit.record(session, branch.tenant_id, actor, "asset.create", "asset", lic.id,
                 after={**asset_fields(lic), "source": "extraction",
                        "supersedes": [a.id for a in archived]})
    session.commit()
    return lic
