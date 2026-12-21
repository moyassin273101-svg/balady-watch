"""Masar reply robot (`masar_read_reply`, contract §2-§5): every verdict, the reply stored on
the Masar request, and the step outcome the engine branches on."""
from datetime import UTC, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Alert, AuditLog, Case, MasarRequest, Task, TemplateStep, Tenant
from app.services import engine
from app.tenancy import DEFAULT_TENANT_ID as T
from app.timeutil import utc_now
from tests import test_masar_batch as batch
from tests.test_masar_batch import (
    READ,
    STEPS,
    _case,
    _open,
    _results,
    _setup_tenant,
    _task,
    _verdicts,
    _work,
)

case, token = batch.case, batch.token      # the fixtures, shared with test_masar_batch



def _now_iso(shift: timedelta = timedelta()) -> str:
    return (utc_now().replace(tzinfo=UTC) + shift).isoformat(timespec="seconds")


def _reply(work_id: int, number: str = "MS-100", closure: str = "no", **extra: object) -> dict:
    return {"work_id": work_id, "masar_request_no": number, "status": "done",
            "closure": closure, "reply_text": "لا مانع", "replied_at": _now_iso(), **extra}


def _read(client: TestClient, token: str, items: list[dict]) -> object:
    w = _work(client, token, READ)
    return _results(client, token, w["claim_id"], items, READ)


@pytest.fixture
def opened(api_client: TestClient, session: Session, case: Case, token: str) -> Task:
    _open(api_client, token, session, case)
    return _task(session, case, READ)


def test_work_offers_the_reply_task_with_its_request_number(api_client: TestClient,
                                                            opened: Task, token: str) -> None:
    [item] = _work(api_client, token, READ)["items"]
    assert item["work_id"] == opened.id and item["masar_request_no"] == "MS-100"


@pytest.mark.parametrize(("closure", "flag"), [("yes", True), ("no", False)])
def test_a_reply_is_recorded_on_the_request(api_client: TestClient, session: Session,
                                            opened: Task, token: str, closure: str,
                                            flag: bool) -> None:
    assert _verdicts(_read(api_client, token, [_reply(opened.id, closure=closure)])) == [
        "recorded"]
    session.expire_all()
    request = session.query(MasarRequest).one()
    assert request.state == "replied" and request.closure is flag
    assert request.replied_at.tzinfo is None                            # naive UTC
    assert request.reply_run_id is not None and opened.state == "done"
    assert session.query(AuditLog).filter_by(action="masar.reply").count() == 1


def test_no_reply_is_acknowledged_and_offered_again(api_client: TestClient, session: Session,
                                                    opened: Task, token: str) -> None:
    item = {"work_id": opened.id, "masar_request_no": "MS-100", "status": "no_reply"}
    assert _verdicts(_read(api_client, token, [item])) == ["acknowledged"]
    session.expire_all()
    assert opened.state == "pending" and opened.batch_claim_id is None
    assert opened.batch_attempts == 0
    assert [i["attempt"] for i in _work(api_client, token, READ)["items"]] == [1]


def test_the_same_reply_again_is_already_recorded_and_another_is_a_conflict(
        api_client: TestClient, session: Session, opened: Task, token: str) -> None:
    w = _work(api_client, token, READ)
    assert _verdicts(_results(api_client, token, w["claim_id"], [_reply(opened.id)],
                              READ)) == ["recorded"]
    again = _results(api_client, token, w["claim_id"],
                     [_reply(opened.id), _reply(opened.id, closure="yes")], READ)
    assert _verdicts(again) == ["already_recorded", "conflict"]
    session.expire_all()
    assert session.query(MasarRequest).one().closure is False             # the first stays
    assert session.query(Alert).filter_by(level="escalate").count() == 1
    denied = session.query(AuditLog).filter_by(action="masar.reply_conflict").one()
    assert denied.outcome == "denied"


def test_a_late_reply_is_stored_and_reopens_nothing(api_client: TestClient, session: Session,
                                                    case: Case, opened: Task,
                                                    token: str) -> None:
    w = _work(api_client, token, READ)
    case.state = "closed"
    session.commit()
    r = _results(api_client, token, w["claim_id"], [_reply(opened.id, closure="yes")], READ)
    assert _verdicts(r) == ["case_closed"]
    session.expire_all()
    request = session.query(MasarRequest).one()
    assert request.state == "replied" and request.note == "وصلت الإفادة بعد إغلاق الحالة"
    assert case.state == "closed" and opened.state == "pending"
    assert request.reply_run_id is not None                             # a finished run row
    assert opened.batch_claim_id is None                                # lease released


def test_another_tenants_work_or_another_cases_number_is_unknown(
        api_client: TestClient, session: Session, branch, opened: Task,  # noqa: ANN001
        token: str) -> None:
    other = _case(session, branch.id, number="LIC-2")
    _open(api_client, token, session, other, number="MS-200")
    session.add(Tenant(id="other", name="Other"))
    session.commit()
    _setup_tenant(session, "other")
    theirs = _task(session, _case(session, branch.id, tid="other", number="LIC-X"), READ)
    r = _read(api_client, token, [_reply(opened.id, number="MS-200"),
                                  _reply(theirs.id), _reply(2147483647)])
    items = r.json()["items"]                                             # type: ignore[attr-defined]
    assert [i["verdict"] for i in items] == ["unknown"] * 3
    assert all(i.get("detail") is None for i in items)                    # nothing revealed
    session.expire_all()
    assert session.query(MasarRequest).filter_by(state="replied").count() == 0
    refused = session.query(AuditLog).filter_by(action="masar.reply_refused").all()
    assert len(refused) == 3 and {a.outcome for a in refused} == {"denied"}


@pytest.mark.parametrize(("change", "detail"), [
    ({"replied_at": "1448-06-21T09:15:00+03:00"}, "ميلادي"),               # Hijri year
    ({"replied_at": "2026-12-22T09:15:00"}, "فرق التوقيت"),               # no offset
    ({"replied_at": "2026-12-22"}, "ميلادي"),                             # date only
    ({"replied_at": "22/12/2026 09:15"}, "ميلادي"),
    ({"replied_at": _now_iso(timedelta(hours=1))}, "المستقبل"),          # future
    ({"replied_at": _now_iso(-timedelta(days=30))}, "قبل فتح"),           # before the request
    ({"reply_text": "ن" * 2001}, "2000"),
    ({"closure": "maybe"}, "closure"),
    ({"work_id": None}, "work_id"),
])
def test_a_bad_reply_is_invalid_and_stores_nothing(api_client: TestClient, session: Session,
                                                   opened: Task, token: str,
                                                   change: dict, detail: str) -> None:
    item = {k: v for k, v in (_reply(opened.id) | change).items() if v is not None}
    r = _read(api_client, token, [item])
    assert _verdicts(r) == ["invalid"]
    assert detail in r.json()["items"][0]["detail"]                       # type: ignore[attr-defined]
    session.expire_all()
    assert session.query(MasarRequest).one().state == "opened"


def test_an_expired_lease_is_invalid(api_client: TestClient, session: Session, opened: Task,
                                     token: str) -> None:
    w = _work(api_client, token, READ)
    opened.batch_claimed_until = utc_now() - timedelta(seconds=1)
    session.commit()
    r = _results(api_client, token, w["claim_id"], [_reply(opened.id)], READ)
    assert _verdicts(r) == ["invalid"] and "انتهت" in r.json()["items"][0]["detail"]  # type: ignore[attr-defined]


def test_a_late_reply_without_a_live_claim_is_invalid(api_client: TestClient,
                                                      session: Session, case: Case,
                                                      opened: Task, token: str) -> None:
    w = _work(api_client, token, READ)
    case.state = "closed"
    opened.batch_claimed_until = utc_now() - timedelta(seconds=1)
    session.commit()
    r = _results(api_client, token, w["claim_id"], [_reply(opened.id, closure="yes")], READ)
    assert _verdicts(r) == ["invalid"]
    session.expire_all()
    assert session.query(MasarRequest).one().state == "opened"


# --- The engine branches on the reply --------------------------------------------------


@pytest.mark.parametrize(("closure", "nxt"), [("no", "submit"), ("yes", "decide")])
def test_the_engine_branches_on_closure(api_client: TestClient, session: Session,
                                        case: Case, token: str, closure: str,
                                        nxt: str) -> None:
    reply = next(s for s in case.template.steps if s.key == STEPS[READ])
    reply.outcomes = ["no_closure", "closure"]
    reply.next_by_outcome = {"no_closure": "submit", "closure": "decide"}
    for seq, key in ((3, "decide"), (4, "submit")):
        session.add(TemplateStep(tenant_id=T, template_id=case.template_id, seq=seq, key=key,
                                 name=key, type="human", default_role="licensing_manager"))
    session.commit()
    _open(api_client, token, session, case)
    task = _task(session, case, READ)
    assert _verdicts(_read(api_client, token, [_reply(task.id, closure=closure)])) == [
        "recorded"]
    session.expire_all()
    assert task.outcome == ("closure" if closure == "yes" else "no_closure")
    engine.step_case(session, T, case.id)
    session.expire_all()
    states = {t.step.key: t.state for t in case.tasks}
    assert states[nxt] == "assigned" and states.get("decide" if nxt == "submit" else "submit") in (
        None, "skipped")
