"""A license's documents with short-lived download links (GET /assets/{id}/documents): its
own certificate files (license intake) and, for a caller who may read the branch's cases,
the files of its renewal cases. The links are presigned S3 URLs that stop working after
LINK_SECONDS; issuing them is audited (`document.links`, ids only, never a URL)."""
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import Case, Document
from app.services import audit
from app.services.access import Principal
from app.services.asset_status import asset_in_scope
from app.services.cases import person
from app.services.storage import get_storage

LINK_SECONDS = 5 * 60


def list_with_links(session: Session, principal: Principal,
                    asset_id: int) -> list[dict[str, Any]]:
    """Documents of the asset, newest first, each with a download link. Commits the audit
    row when there is at least one document."""
    asset = asset_in_scope(session, principal, asset_id)
    tid = principal.tenant_id
    owner = Document.asset_id == asset.id
    if principal.can("cases", "read", asset.branch_id):
        cases = select(Case.id).where(Case.tenant_id == tid, Case.asset_id == asset.id)
        owner = or_(owner, Document.case_id.in_(cases))
    docs = session.scalars(select(Document).options(joinedload(Document.uploader)).where(
        Document.tenant_id == tid, owner).order_by(Document.id.desc())).all()
    store = get_storage()
    items = [{"id": d.id, "kind": d.kind, "filename": d.filename,
              "content_type": d.content_type, "size": d.size, "uploaded_at": d.uploaded_at,
              "case_id": d.case_id, "asset_id": d.asset_id if d.asset_id else asset.id,
              "uploaded_by": person(d.uploader),
              "download_url": store.url(d.s3_key, LINK_SECONDS),
              "expires_in": LINK_SECONDS} for d in docs]
    if items:
        audit.record(session, tid, audit.actor_of(principal), "document.links", "asset",
                     asset.id, after={"documents": [d.id for d in docs],
                                      "seconds": LINK_SECONDS})
        session.commit()
    return items
