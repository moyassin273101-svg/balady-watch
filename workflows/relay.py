"""The relay: turns the case_events outbox into `changed` signals for the case workflows.

Every change the engine must react to (a task, a robot run or step, an agent step, a case
opened by the daily check) is already written to case_events in the same transaction as
the change (app.services.events.emit). The relay reads new events every few seconds and
signals each changed case's workflow, starting it when it is missing (signal-with-start),
so nothing in the API or the services talks to Temporal, and a signal is only sent after
the change is committed. At start-up it signals every running case once: events written
while no worker ran are not lost, and the workflows' poll timer covers the rest.
"""
import asyncio
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.service import RPCError

from app.db import SessionLocal
from app.services import case_feed
from workflows import settings
from workflows.case import CaseWorkflow
from workflows.types import CaseInput, workflow_id

log = logging.getLogger("balady_watch.engine")


class Relay:
    def __init__(self, client: Client, sessions: Callable[[], Session] = SessionLocal,
                 task_queue: str = settings.TASK_QUEUE) -> None:
        self.client, self.sessions, self.task_queue = client, sessions, task_queue
        self.cursor = 0

    def _db(self, fn: Callable[..., object], *args: object) -> object:
        with self.sessions() as session:
            return fn(session, *args)

    async def signal(self, case: case_feed.ChangedCase) -> None:
        """Wake the case's workflow; start it first when the case runs and has none.
        A finished workflow of a closed case is left alone."""
        wid = workflow_id(case.tenant_id, case.case_id)
        try:
            if case.active:
                await self.client.start_workflow(
                    CaseWorkflow.run, args=[CaseInput(case.tenant_id, case.case_id),
                                            settings.poll_seconds()],
                    id=wid, task_queue=self.task_queue, start_signal="changed",
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY)
                await asyncio.to_thread(self._db, case_feed.set_workflow_id, case.tenant_id,
                                        case.case_id, wid)
            else:
                await self.client.get_workflow_handle(wid).signal(CaseWorkflow.changed)
        except RPCError as e:          # e.g. finished, or never started for a closed case
            log.debug("signal to %s not delivered: %s", wid, e)

    async def start(self) -> None:
        """Take the cursor at the end of the outbox and wake every running case once."""
        self.cursor = await asyncio.to_thread(self._db, case_feed.last_event_id)
        for case in await asyncio.to_thread(self._db, case_feed.running_cases):
            await self.signal(case)

    async def poll_once(self) -> int:
        """Signal the cases changed since the cursor; returns how many."""
        self.cursor, cases = await asyncio.to_thread(self._db, case_feed.changed_since,
                                                     self.cursor)
        for case in cases:
            await self.signal(case)
        return len(cases)

    async def run(self, stop: asyncio.Event) -> None:
        await self.start()
        while not stop.is_set():
            try:
                await self.poll_once()
            except Exception:                # a DB or Temporal hiccup: log, keep relaying
                log.exception("relay poll failed")
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.relay_seconds())
            except TimeoutError:
                pass
