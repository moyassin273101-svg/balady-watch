"""Create licenses from AI-extracted certificate data."""
from datetime import date

from sqlalchemy.orm import Session

from app.models import Branch, License
from app.portals import asset_kinds
from app.services import audit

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


def asset_fields(lic: License) -> dict[str, object]:
    """What audit_log keeps of a license (asset.create / asset.update)."""
    return {"branch_id": lic.branch_id, "kind": lic.type, "number": lic.number,
            "issue_date": lic.issue_date.isoformat() if lic.issue_date else None,
            "expiry_date": lic.expiry_date.isoformat()}


def create_from_extraction(session: Session, branch: Branch, data: dict,
                           source_file: str | None = None,
                           actor: audit.Actor = audit.SYSTEM) -> License:
    """Validate extractor output and persist a License (audited: asset.create). Commits.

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
    audit.record(session, branch.tenant_id, actor, "asset.create", "asset", lic.id,
                 after={**asset_fields(lic), "source": "extraction"})
    session.commit()
    return lic
