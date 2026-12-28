"""The RPA Bridge's refusal, in its own module so robot services can share it."""


NO_ROBOT_AR = "لا يوجد روبوت معرَّف لهذه الخطوة"
BATCH_STEP_AR = "ينفذ هذه الخطوة روبوت الدفعة اليومية؛ لا تُشغَّل يدويًا"


# Why a run is over, by its final status: what the device that runs the robot is told (the
# console heartbeat's `ended_reason`, the tab heartbeat's 409 `code`). Only `cancelled`
# asks a tab to stop its robot; `completed` is the robot's own normal finish.
ENDED_REASONS: dict[str, str] = {"cancelled": "cancelled", "done": "completed",
                                 "failed": "failed", "expired": "expired"}


def ended_reason(status: object) -> str | None:
    """`cancelled`, `completed`, `failed` or `expired`; None while the run is not over."""
    return ENDED_REASONS.get(str(status))


def ended_code(status: object) -> str | None:
    """ErrorOut.code of a 409 on a run that is over (`run_cancelled`, ...), else None."""
    reason = ended_reason(status)
    return f"run_{reason}" if reason else None


class RobotError(Exception):
    """A refused robot request: Arabic message for the API detail, HTTP status, the run it
    is about (e.g. the active run on 409) and, on a refusal a screen branches on, its
    stable code (api/errors.py ERROR_CODES). `over`: the run's status when the refusal is
    "this run is not active"; it gives the code that says why once the run is over."""

    def __init__(self, message: str, status: int = 409, run_id: int | None = None,
                 code: str | None = None, over: object = None) -> None:
        super().__init__(message)
        self.message, self.status, self.run_id = message, status, run_id
        self.code = code or (ended_code(over) if over is not None else None)
