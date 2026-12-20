"""The RPA Bridge's refusal, in its own module so robot services can share it."""


NO_ROBOT_AR = "لا يوجد روبوت معرَّف لهذه الخطوة"
BATCH_STEP_AR = "ينفذ هذه الخطوة روبوت الدفعة اليومية؛ لا تُشغَّل يدويًا"


class RobotError(Exception):
    """A refused robot request: Arabic message for the API detail, HTTP status, and the run
    it is about (e.g. the active run on 409)."""

    def __init__(self, message: str, status: int = 409, run_id: int | None = None) -> None:
        super().__init__(message)
        self.message, self.status, self.run_id = message, status, run_id
