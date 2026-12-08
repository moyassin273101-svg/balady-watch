"""The engine's worker process (`python cli.py worker`): runs the case workflows and their
activities on the task queue, and the relay that signals them from the case_events outbox.
One process is enough; a second one only repeats signals, which the workflows ignore."""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from app.db import engine as db_engine
from workflows import settings
from workflows.activities import ACTIVITIES
from workflows.case import CaseWorkflow
from workflows.relay import Relay

log = logging.getLogger("balady_watch.engine")


async def connect() -> Client:
    return await Client.connect(settings.address(), namespace=settings.namespace())


def activity_slots() -> int:
    """SQLite (local development and demos only) takes one writer at a time: parallel
    activities would only fail with "database is locked" and retry, so one runs at a time
    and an agent check delays the other cases' steps. Postgres runs them in parallel."""
    return 1 if db_engine.dialect.name == "sqlite" else 8


def build_worker(client: Client, executor: ThreadPoolExecutor,
                 task_queue: str = settings.TASK_QUEUE) -> Worker:
    return Worker(client, task_queue=task_queue, workflows=[CaseWorkflow],
                  activities=ACTIVITIES, activity_executor=executor,
                  max_concurrent_activities=activity_slots())


async def run(stop: asyncio.Event | None = None) -> None:
    """Run until `stop` is set (or forever)."""
    stop = stop or asyncio.Event()
    client = await connect()
    log.info("engine worker on %s (namespace %s, queue %s)", settings.address(),
             settings.namespace(), settings.TASK_QUEUE)
    with ThreadPoolExecutor(max_workers=8) as executor:
        async with build_worker(client, executor):
            await Relay(client).run(stop)
