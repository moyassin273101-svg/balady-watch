"""The renewed license (DESIGN §3 step 9-10): when a case closes, its asset takes the new
expiry date the download robot read from the portal (`download_license` →
`new_expiry_date`). Audited, and shown on the live panel as an agent step of the engine.
The asset's alerts go: each is an expiry alert of the old date (a dependency warning is only
ever appended to one), and run_checks raises new ones, warnings included, when the new date
falls due. The audit row keeps what was deleted (id, level, date)."""
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Alert, Case, RobotRun
from app.services import audit, expiry_missing, renewal_status
from app.services.agent_steps import record_agent_step

ENGINE_TOOL = "workflow"
GREGORIAN_FROM = 1900          # an earlier year is a Hijri date the platform does not convert


def _by_hand(case: Case) -> str:
    """The date a person gave when they closed the license download by hand (renewal v5:
    handoff.close_handoff stores it with the decision); "" when there is none."""
    for task in sorted(case.tasks, key=lambda t: t.id, reverse=True):
        result = dict(task.check_result or {})
        if task.state == "done" and result.get("decided_by") == "human":
            given = str(result.get("new_expiry_date") or "").strip()
            if given:
                return given
    return ""


def new_expiry(session: Session, case: Case) -> tuple[date | None, str | None]:
    """The parsed new expiry and the raw text: the date a person gave with a by-hand close
    of the download, else the one of the case's latest done download run."""
    run = session.scalars(select(RobotRun).where(
        RobotRun.tenant_id == case.tenant_id, RobotRun.case_id == case.id,
        RobotRun.action == "download_license", RobotRun.status == "done")
        .order_by(RobotRun.id.desc())).first()
    raw = _by_hand(case) or (
        ((run.result_json or {}).get("new_expiry_date") or "").strip() if run else "")
    if not raw:
        return None, None
    try:
        parsed = date.fromisoformat(raw[:10])
    except ValueError:
        return None, raw
    return (parsed, raw) if parsed.year >= GREGORIAN_FROM else (None, raw)


def apply_new_expiry(session: Session, case: Case, at: datetime) -> date | None:
    """Renew the case's asset from the download robot's result. A missing or unreadable
    date leaves the asset as it is and says so on the live panel. Flushes."""
    expiry, raw = new_expiry(session, case)
    asset = case.asset
    if expiry is None:
        if raw is None:
            return None
        record_agent_step(session, case.tenant_id, case.id, tool=ENGINE_TOOL,
                          summary_ar=f"لم يُحدَّث تاريخ انتهاء الرخصة: تعذّرت قراءة التاريخ "
                                     f"({raw[:40]})؛ يلزم تحديثه يدويًا.",
                          decision="info", confidence=1.0, at=at, commit=False)
        return None
    mine = (Alert.tenant_id == case.tenant_id, Alert.asset_id == asset.id,
            Alert.kind == "license")      # a renewal clears license alerts, not violations
    alerts = [{"id": a.id, "level": a.level, "created_at": str(a.created_at)}
              for a in session.scalars(select(Alert).where(*mine).order_by(Alert.id))]
    before = {"expiry_date": str(asset.expiry_date), "status": asset.status, "alerts": alerts}
    status = renewal_status.renewed_status(asset)      # active, unless the authority's
    asset.expiry_date, asset.status = expiry, status
    expiry_missing.clear(session, asset, at, "renewed")
    session.execute(delete(Alert).where(*mine))
    audit.record(session, case.tenant_id, audit.SYSTEM, "asset.renewed", "asset", asset.id,
                 before=before, after={"expiry_date": str(expiry), "status": status,
                                       "case_id": case.id, "alerts_cleared": len(alerts)})
    record_agent_step(session, case.tenant_id, case.id, tool=ENGINE_TOOL,
                      summary_ar=f"حُدِّث تاريخ انتهاء الرخصة إلى {expiry.isoformat()}.",
                      decision="info", confidence=1.0, at=at, commit=False)
    session.flush()
    return expiry
