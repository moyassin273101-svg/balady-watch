"""Request/response shapes of the renewal v4 task actions (PR 4b): the Masar reply recorded
by hand and the closure decision."""
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .schemas import TaskOut
from .schemas_common import DbId


class MasarReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    closure: bool = Field(description="true: Masar says the branch is being closed")
    reply_text: str | None = Field(default=None, max_length=2000, description=(
        "The reply's text as written in Masar (optional)"))
    replied_at: AwareDatetime = Field(description=(
        "When the reply was given: Gregorian ISO 8601 with its offset; not before the "
        "request was opened and not in the future (422)"))


class MasarReplyOut(BaseModel):
    verdict: Literal["recorded", "already_recorded"] = Field(description=(
        "already_recorded: the same answer was already on the request; nothing changed"))
    task: TaskOut


class ClosureDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["transfer", "cancel"]
    target_branch_id: DbId | None = Field(default=None, description=(
        "transfer: the branch the license moves to (required, in the caller's scope)"))
    reason: str | None = Field(default=None, max_length=2000, description=(
        "cancel: why the license is cancelled (required)"))

    @model_validator(mode="after")
    def _needs(self) -> "ClosureDecisionIn":
        if self.decision == "transfer" and self.target_branch_id is None:
            raise ValueError("اختر الفرع المنقول إليه")
        if self.decision == "cancel" and not (self.reason or "").strip():
            raise ValueError("سبب الإلغاء مطلوب")
        return self
