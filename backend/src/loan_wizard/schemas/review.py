from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class ReviewStatus(StrEnum):
    PENDING = "pending"
    DECIDED = "decided"


class ReviewDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    RECOLLECT = "recollect"


class ManualReviewCase(BaseModel):
    """A case paused at the human-review interrupt.

    The invariants below are the "no loophole" rule: a reviewer can never approve
    a case carrying a non-overridable failure (consent, KYC, liveness, hard
    eligibility, fraud), and every approval carries a written reason.
    """

    case_id: str
    application_id: str
    reason_codes: tuple[str, ...]
    non_overridable_reason_codes: tuple[str, ...] = ()
    status: ReviewStatus = ReviewStatus.PENDING
    decision: ReviewDecision | None = None
    reviewer_id: str | None = None
    override_reason: str | None = Field(default=None, min_length=10)
    decided_at: AwareDatetime | None = None

    model_config = ConfigDict(frozen=True)

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        if self.status is ReviewStatus.PENDING:
            if any((self.decision, self.reviewer_id, self.override_reason, self.decided_at)):
                raise ValueError("a pending case cannot carry decision details")
            return self
        if self.decision is None or not self.reviewer_id or self.decided_at is None:
            raise ValueError("a decided case needs decision, reviewer_id and decided_at")
        if self.decision is ReviewDecision.APPROVE:
            if self.non_overridable_reason_codes:
                raise ValueError(
                    "cannot approve a case with non-overridable failures: "
                    + ", ".join(self.non_overridable_reason_codes)
                )
            if not self.override_reason:
                raise ValueError("an approval requires an override_reason")
        return self
