"""The proof of a staged renewal's steps (docs/features/renewal-stages-design.md §2.2).

A step of a staged template (v5) names the proof it needs (`template_steps.proof`, kinds of
app.templates.PROOF_KINDS). Every kind is read here from data the platform already stores
(the Masar request, the case's documents, the robot's runs, the task's decision, the audit
log); nothing is a URL and nothing is copied. One rule, three callers:

- a person's «تم» or hand-off decision is refused without the step's proof (require);
- a robot result without its proof values fails the run (result_problems);
- the engine never goes past a stage whose proof is missing (app.services.stage_gate).

A person may finish a robot's or the agent's step by hand with an evidence file where the
design allows it (BY_HAND_STEPS); a reading only the robot can give (ROBOT_ONLY_KINDS) is
never replaced by a person's word.
"""
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import AuditLog, Case, Document, MasarRequest, RobotRun, Task, TemplateStep, User
from app.services.handoff import HandoffError, is_handoff
from app.services.renewal import new_expiry

PROOF_MISSING = "proof_missing"                  # ErrorOut.code of the 409
MISSING_AR = "لا تكتمل خطوة «{step}» دون إثباتها. الناقص: {items}"
ROBOT_ONLY_AR = ("إثبات هذه الخطوة قراءة الروبوت من البوابة، ولا يقوم مقامها تأكيد شخص: "
                 "{items}")
ARCHIVE_ACTION = "case.archive"
ROBOT_AR, SYSTEM_AR = "الروبوت", "النظام"
LABELS_AR: dict[str, str] = {
    "masar_request_no": "رقم طلب مسار", "masar_reply": "رد مسار",
    "portal_request_no": "رقم طلب بلدي", "portal_screenshot": "لقطة تقديم الطلب في بلدي",
    "nafath_reading": "قراءة الروبوت لموافقة نفاذ", "lease_contract": "عقد الإيجار",
    "cd_certificate": "شهادة سلامة الدفاع المدني",
    "attach_confirmation": "تأكيد إرفاق المستندات في بلدي", "fee_decision": "قرار اعتماد الرسوم",
    "payment_receipt": "إيصال السداد", "payment_status": "حالة السداد في البوابة",
    "issued_status": "حالة إصدار الرخصة", "license_file": "ملف الرخصة الجديدة",
    "new_expiry": "تاريخ الانتهاء الجديد", "archive_record": "سجل الأرشفة",
    "manual_evidence": "إثبات مرفوع يدويًا",
}
# A robot's or the agent's step a person may finish by hand with an evidence file (the same
# proof as the robot's; owner answer 7 for the attachment).
BY_HAND_STEPS: tuple[str, ...] = ("attach_documents", "verify_payment", "track_request",
                                  "download_license")
ROBOT_ONLY_KINDS: tuple[str, ...] = ("nafath_reading",)
# Proof that is the person's decision itself: closing the hand-off (a rejected approval the
# licensing manager settles, with the mandatory reason) is that decision.
DECISION_KINDS: tuple[str, ...] = ("fee_decision",)
# Result values a staged step's robot must send (non-empty), and the actions whose run
# must carry a screenshot.
RESULT_PROOF: dict[str, tuple[str, ...]] = {
    "submit_renewal": ("request_number",), "verify_payment": ("paid",),
    "check_status": ("status",), "download_license": ("file_id",),
    "read_nafath_status": ("approved", "read_at"),
}
SCREENSHOT_PROOF: tuple[str, ...] = ("submit_renewal", "attach_documents",
                                     "read_nafath_status")


def display_name(user: User | None) -> str | None:
    """A person as every viewer of the case sees them: the name, never the email address."""
    if user is None:
        return None
    return (user.display_name or "").strip() or f"مستخدم رقم {user.id}"


def is_staged(case: Case) -> bool:
    return any(s.stage is not None for s in case.template.steps)


@dataclass
class Evidence:
    """Everything a case's proofs are read from, loaded once."""
    case: Case
    masar: MasarRequest | None
    docs: list[Document]
    runs: list[RobotRun]                         # finished `done`, newest first
    archive: AuditLog | None
    expiry: str | None
    latest: dict[int, Task] = field(default_factory=dict)      # step id -> its newest task

    def doc(self, kind: str | None = None, doc_id: int | None = None,
            robot: bool | None = None) -> Document | None:
        """The newest document of a kind (or the one with this id)."""
        for d in reversed(self.docs):
            if doc_id is not None and d.id != doc_id:
                continue
            if kind is not None and d.kind != kind:
                continue
            if robot is not None and (d.robot_run_id is not None) != robot:
                continue
            return d
        return None

    def run(self, action: str, task: Task | None = None) -> RobotRun | None:
        """The newest done run of an action (on this task, when given)."""
        return next((r for r in self.runs if r.action == action
                     and (task is None or r.task_id == task.id)), None)


def load(session: Session, case: Case, tasks: list[Task] | None = None) -> Evidence:
    tid = case.tenant_id
    rows = tasks if tasks is not None else list(case.tasks)
    latest: dict[int, Task] = {}
    for t in sorted(rows, key=lambda t: t.id):
        if t.state != "cancelled":
            latest[int(t.step_id)] = t
    expiry, _raw = new_expiry(session, case)
    return Evidence(
        case=case,
        masar=session.scalars(select(MasarRequest).where(
            MasarRequest.tenant_id == tid, MasarRequest.case_id == case.id)).first(),
        docs=list(session.scalars(select(Document).options(joinedload(Document.uploader))
                                  .where(Document.tenant_id == tid, Document.case_id == case.id)
                                  .order_by(Document.id))),
        runs=list(session.scalars(select(RobotRun).options(joinedload(RobotRun.definition))
                                  .where(RobotRun.tenant_id == tid, RobotRun.case_id == case.id,
                                         RobotRun.status == "done")
                                  .order_by(RobotRun.id.desc()))),
        archive=session.scalars(select(AuditLog).where(
            AuditLog.tenant_id == tid, AuditLog.action == ARCHIVE_ACTION,
            AuditLog.entity == "case", AuditLog.entity_id == str(case.id))).first(),
        expiry=expiry.isoformat() if expiry else None, latest=latest)


def _item(kind: str, **values: Any) -> dict[str, Any]:
    base = {"kind": kind, "label_ar": LABELS_AR[kind], "state": "present", "value": None,
            "document_id": None, "robot_run_id": None, "at": None, "by": None,
            "filename": None, "content_type": None, "reason": None}
    return {**base, **values}


def _file(kind: str, doc: Document | None, **values: Any) -> dict[str, Any] | None:
    if doc is None:
        return None
    by = ROBOT_AR if doc.robot_run_id is not None else display_name(doc.uploader)
    return _item(kind, document_id=doc.id, at=doc.uploaded_at, by=by, filename=doc.filename,
                 content_type=doc.content_type, **values)


def _reading(kind: str, run: RobotRun | None, key: str | None = None,
             wanted: str | None = None, shot: bool = False) -> dict[str, Any] | None:
    """A done run as proof: its result value `key` (equal to `wanted` when given), and a
    screenshot among its steps when `shot`."""
    if run is None:
        return None
    result: dict[str, Any] = dict(run.result_json or {})
    value = str(result.get(key) or "").strip() if key else None
    if key and (not value or (wanted is not None and value != wanted)):
        return None
    if shot and not any(s.screenshot_key for s in run.steps):
        return None
    return _item(kind, value=(value or None), robot_run_id=run.id, at=run.finished_at,
                 by=run.definition.display_name_ar if run.definition else ROBOT_AR)


def _masar(ev: Evidence, kind: str) -> dict[str, Any] | None:
    m = ev.masar
    if m is None:
        return None
    if kind == "masar_request_no":
        return _item(kind, value=m.request_no, robot_run_id=m.opened_run_id, at=m.opened_at)
    if m.state != "replied" or m.closure is None:
        return None
    return _item(kind, value="closure" if m.closure else "no_closure",
                 reason=(m.reply_text or "")[:500] or None, robot_run_id=m.reply_run_id,
                 at=m.replied_at)


def _submission(ev: Evidence, kind: str, task: Task | None,
                evidence: int | None) -> dict[str, Any] | None:
    case, run = ev.case, ev.run("submit_renewal", task)
    if kind == "portal_request_no":
        if case.portal_request_no:
            return _item(kind, value=case.portal_request_no, at=case.portal_submitted_at)
        return _reading(kind, run, "request_number")
    attached = ev.doc("portal_screenshot", doc_id=evidence) if evidence else None
    return (_file(kind, attached or ev.doc("portal_screenshot"))     # the task's own first
            or _reading(kind, run, shot=True))


def _decision(kind: str, task: Task | None) -> dict[str, Any] | None:
    result: dict[str, Any] = dict(task.check_result or {}) if task is not None else {}
    if task is None or task.state != "done" or result.get("decided_by") != "human":
        return None
    return _item(kind, value="approved" if not result.get("handoff") else "decided_by_manager",
                 at=task.completed_at, by=display_name(task.completer), reason=task.note)


def read(ev: Evidence, kind: str, task: Task | None,
         pending: int | None = None) -> dict[str, Any] | None:
    """The stored proof of one kind for a step's task, or None. `pending`: the evidence
    file of the action being checked right now (not on the task yet)."""
    stored = task.evidence_file_id if task is not None else None
    evidence = pending or (int(stored) if stored is not None else None)
    if kind in ("masar_request_no", "masar_reply"):
        return _masar(ev, kind)
    if kind in ("portal_request_no", "portal_screenshot"):
        return _submission(ev, kind, task, evidence)
    if kind in ("lease_contract", "cd_certificate"):
        return _file(kind, ev.doc(kind))
    if kind == "payment_receipt":
        return _file(kind, ev.doc(doc_id=evidence) if evidence else None)
    if kind == "fee_decision":
        return _decision(kind, task)
    if kind == "license_file":
        return _file(kind, ev.doc("license_pdf", robot=True))
    if kind == "new_expiry":
        return _item(kind, value=ev.expiry) if ev.expiry else None
    if kind == "archive_record":
        return _item(kind, value="archived", at=ev.archive.at, by=SYSTEM_AR) \
            if ev.archive is not None else None
    readings = {"nafath_reading": ("read_nafath_status", "approved", "true", True),
                "attach_confirmation": ("attach_documents", None, None, True),
                "payment_status": ("verify_payment", "paid", "true", False),
                "issued_status": ("check_status", "status", "issued", False)}
    action, key, wanted, shot = readings[kind]
    return _reading(kind, ev.run(action, task), key, wanted, shot)


def _by_hand(ev: Evidence, step: TemplateStep, task: Task | None, pending: int | None,
             closing: bool) -> dict[str, Any] | None:
    """A person's evidence file on a step they may finish by hand: it stands for the
    robot's proof. `closing`: the hand-off is being closed now with `pending`."""
    if step.key not in BY_HAND_STEPS or task is None:
        return None
    result: dict[str, Any] = dict(task.check_result or {})
    decided = task.state == "done" and result.get("decided_by") == "human"
    stored = task.evidence_file_id if decided else None
    file_id = pending if closing else (int(stored) if stored is not None else None)
    doc = ev.doc(doc_id=file_id) if file_id else None
    return _file("manual_evidence", doc, reason=None if closing else task.note)


def step_items(ev: Evidence, step: TemplateStep, pending: int | None = None,
               closing: bool = False) -> list[dict[str, Any]]:
    """One item per proof kind of the step: present (with what proves it) or missing."""
    task = ev.latest.get(int(step.id))
    manual = _by_hand(ev, step, task, pending, closing)
    items = []
    for kind in list(step.proof or ()):
        found = read(ev, kind, task, pending)
        if found is None and manual is not None and kind not in ROBOT_ONLY_KINDS:
            found = {**manual, "kind": kind, "label_ar": LABELS_AR[kind]}
        items.append(found or _item(kind, state="missing"))
    return items


def missing(items: list[dict[str, Any]]) -> list[str]:
    return [i["kind"] for i in items if i["state"] == "missing"]


def require(session: Session, task: Task, evidence_file_id: int | None) -> None:
    """Refuse (409, code proof_missing) a person finishing a staged step without its proof.
    Steps of v3/v4 (no stage) are never refused here."""
    step = task.step
    if step.stage is None or not step.proof:
        return
    ev = load(session, task.case)
    ev.latest[step.id] = task
    closing = is_handoff(task)
    lacking = [k for k in missing(step_items(ev, step, evidence_file_id, closing=closing))
               if not (closing and k in DECISION_KINDS)]
    if not lacking:
        return
    names = "، ".join(LABELS_AR[k] for k in lacking)
    text = ROBOT_ONLY_AR if all(k in ROBOT_ONLY_KINDS for k in lacking) else MISSING_AR
    raise HandoffError(text.format(step=step.name, items=names), 409, PROOF_MISSING)


def result_problems(run: RobotRun, output: dict[str, str]) -> list[str]:
    """What a `done` result of a staged step's own robot lacks as proof (result keys, or
    "screenshot"); [] for v3/v4 steps and for another step's robot (the status check)."""
    step = run.task.step
    if step.stage is None or run.definition.step_key != step.key:
        return []
    lacking = [k for k in RESULT_PROOF.get(str(run.action), ())
               if not str(output.get(k) or "").strip()]
    if run.action in SCREENSHOT_PROOF and not any(s.screenshot_key for s in run.steps):
        lacking.append("screenshot")
    return lacking
