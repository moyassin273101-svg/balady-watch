"""The engine's worker process (`python cli.py worker`): runs the case workflows and their
activities on the task queue, and the relay that signals them from the case_events outbox.
One process is enough; a second one only repeats signals, which the workflows ignore."""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from temporalio.client import Client
from temporalio.worker import Worker

from app.db import engine as db_engine
from app.runtime import refuse_sqlite
from workflows import mail, settings
from workflows.activities import CHECK_ACTIVITIES, STEP_ACTIVITIES
from workflows.case import CaseWorkflow
from workflows.context import RequestIdInterceptor
from workflows.daily import DailyJobWorkflow, daily_job_activity, ensure_schedule, stale_loop
from workflows.relay import Relay

log = logging.getLogger("balady_watch.engine")


class TemporalUnavailable(RuntimeError):
    """The worker cannot reach the Temporal server."""


async def connect() -> Client:
    try:
        # The API request id travels as a header (workflows/context.py): the relay's
        # signals carry it, the worker copies it onto activities and into their logs.
        return await Client.connect(settings.address(), namespace=settings.namespace(),
                                    interceptors=[RequestIdInterceptor()])
    except RuntimeError as e:          # the SDK's "Failed client connect"
        raise TemporalUnavailable(str(e)) from e


def activity_slots(parallel: int) -> int:
    """SQLite (APP_ENV=test only: run() refuses it otherwise) takes one writer at a
    time: parallel activities would only fail with "database is locked" and retry.
    Postgres runs them in parallel."""
    return 1 if db_engine.dialect.name == "sqlite" else parallel


def build_workers(client: Client, executor: ThreadPoolExecutor) -> list[Worker]:
    """Two workers: workflows + step_case, and the agent checks on their own queue, so
    slow LLM checks never take the slots that move the other cases."""
    return [Worker(client, task_queue=settings.TASK_QUEUE,
                   workflows=[CaseWorkflow, DailyJobWorkflow],
                   activities=[*STEP_ACTIVITIES, daily_job_activity], activity_executor=executor,
                   max_concurrent_activities=activity_slots(8)),
            Worker(client, task_queue=settings.CHECK_QUEUE, activities=CHECK_ACTIVITIES,
                   activity_executor=executor, max_concurrent_activities=activity_slots(4))]


async def run(stop: asyncio.Event | None = None) -> None:
    """Run until `stop` is set (or forever). Refuses SQLite outside APP_ENV=test."""
    refuse_sqlite(db_engine.dialect.name)
    stop = stop or asyncio.Event()
    client = await connect()
    log.info("engine worker on %s (namespace %s, queue %s)", settings.address(),
             settings.namespace(), settings.TASK_QUEUE)
    try:
        await ensure_schedule(client)
    except Exception:       # the cases still run; the late-job alert will say it
        log.exception("daily job schedule could not be created or updated")
    with ThreadPoolExecutor(max_workers=12) as executor:
        steps, checks = build_workers(client, executor)
        async with steps, checks:
            await asyncio.gather(Relay(client, check_queue=settings.CHECK_QUEUE).run(stop),
                                 mail.run(stop), stale_loop(stop))
