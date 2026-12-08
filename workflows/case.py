"""CaseWorkflow: one renewal case from its first step to closed (DESIGN §2, P2.4).

The loop is short on purpose; the rules are in app.services.engine (an activity):
1. step_case: advance the case in the database and say what it waits for;
2. "check" → run the Renewal Agent on the task (activity agent_check), then step again;
3. "wait" → sleep until the `changed` signal (sent by the relay for every case event) or
   the timer (a model-failure backoff, or the poll that catches a missed signal);
4. "closed" → the workflow ends.

A failing activity is retried by Temporal; an agent check that keeps failing is logged and
tried again after the poll interval, it never fails the case's workflow. The history is
cut with continue-as-new so a 90-day case stays small.
"""
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from workflows.types import CaseRun, CheckInput, StepResult

STEP_TIMEOUT = timedelta(minutes=2)
CHECK_TIMEOUT = timedelta(minutes=15)          # one LLM run, tools included
STEP_RETRY = RetryPolicy(initial_interval=timedelta(seconds=5),
                         maximum_interval=timedelta(minutes=10))     # DB down: keep trying
CHECK_RETRY = RetryPolicy(initial_interval=timedelta(seconds=30), maximum_attempts=3)
MAX_HISTORY = 2000


@workflow.defn(name="CaseWorkflow")
class CaseWorkflow:
    def __init__(self) -> None:
        self._changed = False
        self._check_queue: str | None = None    # agent checks' own queue (CaseRun)

    @workflow.signal
    def changed(self) -> None:
        """Something on the case changed (a task, a robot run, an agent step...)."""
        self._changed = True

    @workflow.run
    async def run(self, run: CaseRun) -> str:
        """`run.check_queue`: the agent checks' task queue (their own worker slots, so a
        slow LLM never holds up the steps of other cases)."""
        self._check_queue, case, poll_seconds = run.check_queue, run.case, run.poll_seconds
        while True:
            if self._too_long():
                workflow.continue_as_new(run)
            self._changed = False          # a signal during the activity wakes the next wait
            nxt: StepResult = await workflow.execute_activity(
                "step_case", case, result_type=StepResult,
                start_to_close_timeout=STEP_TIMEOUT, retry_policy=STEP_RETRY)
            if nxt.action == "closed":
                return "closed"
            if nxt.action == "check" and nxt.task_id is not None:
                if await self._check(CheckInput(case.tenant_id, nxt.task_id)):
                    continue
                await self._wait(poll_seconds)
            else:
                await self._wait(nxt.wait_seconds or poll_seconds)

    async def _check(self, check: CheckInput) -> bool:
        """Run the agent check. True when the agent decided (step again at once); False
        when it kept failing, or did not run (another check holds the task, or the task
        moved on): then wait for a change or the timer, never loop."""
        try:
            decision = await workflow.execute_activity(
                "agent_check", check, result_type=str | None, task_queue=self._check_queue,
                start_to_close_timeout=CHECK_TIMEOUT, retry_policy=CHECK_RETRY)
        except ActivityError as e:
            workflow.logger.warning("agent check of task %s failed: %s", check.task_id, e)
            return False
        return decision is not None

    async def _wait(self, seconds: int) -> None:
        try:
            await workflow.wait_condition(lambda: self._changed,
                                          timeout=timedelta(seconds=seconds))
        except TimeoutError:
            pass

    @staticmethod
    def _too_long() -> bool:
        info = workflow.info()
        return (info.is_continue_as_new_suggested()
                or info.get_current_history_length() > MAX_HISTORY)
