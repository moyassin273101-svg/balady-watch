"""The relay: turns the case_events outbox into `changed` signals for the case workflows.

Every change the engine must react to (a task, a robot run or step, an agent step, a case
opened by the daily check) is already written to case_events in the same transaction as
the change (app.services.events.emit). The relay reads new events every few seconds and
signals each changed case's workflow, starting it when it is missing (signal-with-start),
so nothing in the API or the services talks to Temporal, and a signal is only sent after
the change is committed.

Nothing is lost: the cursor moves only after a whole batch was handled (a Temporal outage
retries the batch), events of the last LOOK_BACK_SECONDS are read again because two writers
may commit out of id order (as in the SSE stream), and at start-up every running case is
signalled once. Signals are idempotent, so repeating one costs a workflow wake-up.
"""
import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from app.db import SessionLocal
from app.services import case_feed
from app.timeutil import utc_now
from workflows import settings
from workflows.case import CaseWorkflow
from workflows.context import outgoing_request_id
from workflows.types import CaseRun

log = logging.getLogger("balady_watch.engine")

LOOK_BACK_SECONDS = 30
# Temporal is unreachable or overloaded: keep the cursor and retry the batch.
TRANSIENT = (RPCStatusCode.UNAVAILABLE, RPCStatusCode.DEADLINE_EXCEEDED,
             RPCStatusCode.RESOURCE_EXHAUSTED, RPCStatusCode.CANCELLED)


class Relay:
    def __init__(self, client: Client, sessions: Callable[[], Session] = SessionLocal,
                 task_queue: str = settings.TASK_QUEUE, check_queue: str | None = None
                 ) -> None:
        self.client, self.sessions, self.task_queue = client, sessions, task_queue
        self.check_queue = check_queue
        self.cursor = 0
        self.known: set[str] = set()               # workflow ids already stored on a case
        self.seen: dict[int, datetime] = {}        # event ids signalled in the look-back

    def _db(self, fn: Callable[..., object], *args: object) -> object:
        with self.sessions() as session:
            return fn(session, *args)

    async def _start(self, case: case_feed.ChangedCase, wid: str) -> None:
        await self.client.start_workflow(
            CaseWorkflow.run, CaseRun(case.tenant_id, case.case_id, settings.poll_seconds(),
                                      self.check_queue),
            id=wid, task_queue=self.task_queue, start_signal="changed",
            id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY)
        if wid not in self.known:
            try:
                await asyncio.to_thread(self._db, case_feed.set_workflow_id,
                                        case.tenant_id, case.case_id, wid)
                self.known.add(wid)
            except Exception:              # the signal went out; store the id next time
                log.exception("could not store workflow id %s", wid)

    async def signal(self, case: case_feed.ChangedCase) -> None:
        """Wake the case's workflow; start it first when the case runs and has none. A
        finished workflow is left alone. Raises only when Temporal is unreachable."""
        wid = case.workflow_id
        try:
            with outgoing_request_id(case.request_id):
                if case.active:
                    await self._start(case, wid)
                else:
                    self.known.discard(wid)
                    await self.client.get_workflow_handle(wid).signal(CaseWorkflow.changed)
        except WorkflowAlreadyStartedError:
            log.warning("workflow %s already completed but its case still runs", wid)
        except RPCError as e:
            if e.status in TRANSIENT:
                raise
            log.debug("signal to %s not delivered: %s", wid, e)
        except Exception:                  # one bad case must not hold up the others
            log.exception("signal to %s failed", wid)

    async def start(self, now: datetime | None = None) -> None:
        """Take the cursor at the end of the outbox and wake every running case once (the
        recent events count as handled: their cases were just signalled)."""
        cursor = await asyncio.to_thread(self._db, case_feed.last_event_id)
        recent = await asyncio.to_thread(self._db, case_feed.changed_since, cursor,
                                         self._since(now))
        for case in await asyncio.to_thread(self._db, case_feed.running_cases):
            await self.signal(case)
        self.cursor, self.seen = cursor, dict(recent.events)

    @staticmethod
    def _since(now: datetime | None) -> datetime:
        return (now or utc_now()) - timedelta(seconds=LOOK_BACK_SECONDS)

    async def poll_once(self, now: datetime | None = None) -> int:
        """Signal the cases changed since the cursor (and in the look-back window); the
        cursor moves only once all were handled. Returns how many cases."""
        since = self._since(now)
        batch = await asyncio.to_thread(self._db, case_feed.changed_since, self.cursor,
                                        since, set(self.seen))
        for case in batch.cases:
            await self.signal(case)
        self.cursor = batch.cursor
        self.seen = {i: at for i, at in {**self.seen, **batch.events}.items() if at >= since}
        return len(batch.cases)

    async def _sleep(self, stop: asyncio.Event) -> None:
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.relay_seconds())
        except TimeoutError:
            pass

    async def run(self, stop: asyncio.Event) -> None:
        started = False
        while not stop.is_set():
            try:
                if not started:
                    await self.start()
                    started = True
                await self.poll_once()
            except Exception:                # DB or Temporal down: log, retry the batch
                log.exception("relay poll failed")
            await self._sleep(stop)
