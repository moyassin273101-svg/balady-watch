"""Create licenses from AI-extracted certificate data."""
from datetime import date

from sqlalchemy.orm import Session

from app.models import Branch, License


def create_from_extraction(session: Session, branch: Branch, data: dict,
                           source_file: str | None = None) -> License:
    """Persist a License built from extractor output. Commits."""
    lic = License(
        branch_id=branch.id,
        type=data.get("type") or "other",
        number=data.get("number"),
        issue_date=date.fromisoformat(data["issue_date"]) if data.get("issue_date") else None,
        expiry_date=date.fromisoformat(data["expiry_date"]),
        source_file=source_file,
    )
    session.add(lic)
    session.commit()
    return lic
