"""Stop the case workflows of a database before demo-seed wipes it (cli_demo.py).

The ids are the ones stored on the cases (cases.temporal_workflow_id), so only this
database's workflows are touched: another demo on the same Temporal namespace keeps its own.
A workflow that is no longer running is left alone. The activities' ownership check
(workflows/activities.py) still covers a workflow this step missed (Temporal down)."""
import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable

from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode

log = logging.getLogger("balady_watch.engine")

REASON = "demo-seed rebuilt the database: this case no longer exists"
CONNECT_SECONDS = 5


async def terminate(client: Client, ids: Iterable[str], reason: str = REASON) -> int:
    """Terminate each running workflow of `ids`. Returns how many were terminated."""
    done = 0
    for wid in ids:
        handle = client.get_workflow_handle(wid)
        try:
            if (await handle.describe()).status != WorkflowExecutionStatus.RUNNING:
                continue
            await handle.terminate(reason=reason)
            done += 1
        except RPCError as e:
            if e.status != RPCStatusCode.NOT_FOUND:     # never started, or already gone
                raise
    return done


def stop_case_workflows(ids: list[str],
                        connect: Callable[[], Awaitable[Client]] | None = None) -> int | None:
    """Terminate the running workflows of `ids`; None when Temporal cannot be reached
    (the caller warns and goes on)."""
    if not ids:
        return 0

    async def main() -> int:
        from workflows.worker import connect as default_connect
        client = await asyncio.wait_for((connect or default_connect)(), CONNECT_SECONDS)
        return await terminate(client, ids)

    try:
        return asyncio.run(main())
    except Exception:                    # unreachable, timed out, or refused
        log.warning("could not stop the old case workflows", exc_info=True)
        return None
