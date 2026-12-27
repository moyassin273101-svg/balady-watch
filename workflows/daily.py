"""The daily job on Temporal: a schedule starts DailyJobWorkflow once a day; its one activity
runs app.services.daily_job for every tenant.

Schedule: DAILY_JOB_CRON (default `0 6 * * *`) in DAILY_JOB_TZ (default Asia/Riyadh); overlap
SKIP (never two at once); a missed run is caught up within DAILY_JOB_CATCHUP_HOURS (default
24) after the server or the worker was down. The worker creates or updates the schedule on
start (ensure_schedule), so a changed setting takes effect on the next worker start.
"""
import asyncio
import logging
import os
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
    ScheduleUpdate,
    ScheduleUpdateInput,
)
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from app.db import SessionLocal
    from app.services import daily_job
    from app.services import robot_console as robot_sweep
    from workflows import settings

log = logging.getLogger(__name__)
SCHEDULE_ID = "balady-daily-job"
WORKFLOW_ID = "balady-daily-job-run"


@activity.defn(name="daily_job")
def daily_job_activity() -> dict[str, Any]:
    result = daily_job.run_all(SessionLocal)
    with SessionLocal() as session:
        daily_job.check_stale(session)
    return result


@workflow.defn(name="DailyJob")
class DailyJobWorkflow:
    @workflow.run
    async def run(self) -> dict[str, Any]:
        # One attempt: a timed-out attempt's thread keeps running, so a retry could overlap
        # it. A failed day is caught by the next run and by the late-job alert.
        return await workflow.execute_activity(
            daily_job_activity, start_to_close_timeout=timedelta(hours=2),
            retry_policy=RetryPolicy(maximum_attempts=1))


def schedule() -> Schedule:
    catchup = settings._num("DAILY_JOB_CATCHUP_HOURS", 24)
    return Schedule(
        action=ScheduleActionStartWorkflow(DailyJobWorkflow.run, id=WORKFLOW_ID,
                                           task_queue=settings.TASK_QUEUE),
        spec=ScheduleSpec(cron_expressions=[os.getenv("DAILY_JOB_CRON") or "0 6 * * *"],
                          time_zone_name=os.getenv("DAILY_JOB_TZ") or "Asia/Riyadh"),
        policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP,
                              catchup_window=timedelta(hours=catchup)))


async def stale_loop(stop: asyncio.Event, seconds: int = 300) -> None:
    """Every 5 minutes in the worker: the robot sweep (silent consoles, reservations never
    started), and the late-job alert when the schedule stopped firing (a
    deleted or paused schedule, a failing activity). A stopped worker is shown by GET
    /api/v1/system/daily-job (`stale`) and by the check button, which run the same test."""
    while not stop.is_set():
        try:
            await asyncio.to_thread(_check_stale)
        except Exception:
            log.exception("daily job staleness check failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except TimeoutError:
            continue


def _check_stale() -> None:
    with SessionLocal() as session:
        daily_job.check_stale(session)
        robot_sweep.sweep_all(session)      # a silent robot console calls nothing itself


async def schedule_loop(client: Client, stop: asyncio.Event, first: int = 30,
                        most: int = 1800) -> None:
    """Create or update the schedule, retrying with backoff until it works or the worker
    stops; the cases run meanwhile."""
    wait = first
    while not stop.is_set():
        try:
            await ensure_schedule(client)
            return
        except Exception:
            log.exception("daily job schedule could not be created or updated; retrying")
        try:
            await asyncio.wait_for(stop.wait(), timeout=wait)
        except TimeoutError:
            wait = min(wait * 2, most)


async def ensure_schedule(client: Client) -> None:
    """Create the schedule, or update it to the current settings when it exists."""
    wanted = schedule()
    try:
        await client.create_schedule(SCHEDULE_ID, wanted)
        log.info("daily job schedule created")
    except ScheduleAlreadyRunningError:
        def _update(current: ScheduleUpdateInput) -> ScheduleUpdate:
            # Keep the operator's state (a pause and its note): only the definition changes.
            wanted.state = current.description.schedule.state
            return ScheduleUpdate(schedule=wanted)
        await client.get_schedule_handle(SCHEDULE_ID).update(_update)
        log.info("daily job schedule updated")
