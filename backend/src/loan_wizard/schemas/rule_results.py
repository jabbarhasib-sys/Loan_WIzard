"""Result types produced by the rules engine.

Kept in ``schemas`` (not ``rules``) so graph state and audit records can embed
them without importing the engine.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, computed_field


class Stage(StrEnum):
    ELIGIBILITY = "eligibility"
    AFFORDABILITY = "affordability"


class Severity(StrEnum):
    """What a failed rule demands of the workflow.

    HARD       stop; the application cannot proceed (rejection / fraud block)
    RECOLLECT  required data or evidence is missing or unusable; ask again
    RESIZE     affordability breach; re-run pricing with a smaller/longer offer
    REVIEW     a human officer must look at the case
    SOFT       informational; recorded on the timeline, never blocks
    """

    HARD = "hard"
    RECOLLECT = "recollect"
    RESIZE = "resize"
    REVIEW = "review"
    SOFT = "soft"

    @property
    def reviewer_overridable(self) -> bool:
        """Only judgement-call failures may be overridden by a reviewer."""
        return self in {Severity.REVIEW, Severity.SOFT}


class Outcome(StrEnum):
    PASS = "pass"
    MANUAL_REVIEW = "manual_review"
    RETRY_PRICING = "retry_pricing"
    RECOLLECT = "recollect"
    REJECT = "reject"


# Dominance when several rules fail. Fixable problems (recollect, resize) outrank
# review so the workflow repairs what it can before a human is involved; any
# review flags remain on the result and travel with the case.
_OUTCOME_RANK: dict[Outcome, int] = {
    Outcome.PASS: 0,
    Outcome.MANUAL_REVIEW: 1,
    Outcome.RETRY_PRICING: 2,
    Outcome.RECOLLECT: 3,
    Outcome.REJECT: 4,
}

_SEVERITY_TO_OUTCOME: dict[Severity, Outcome] = {
    Severity.HARD: Outcome.REJECT,
    Severity.RECOLLECT: Outcome.RECOLLECT,
    Severity.RESIZE: Outcome.RETRY_PRICING,
    Severity.REVIEW: Outcome.MANUAL_REVIEW,
    Severity.SOFT: Outcome.PASS,
}


class RuleStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    MISSING_DATA = "missing_data"


DATA_MISSING_CODE = "DATA_MISSING"


class RuleOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_id: str
    status: RuleStatus
    severity: Severity | None = None
    reason_code: str | None = None
    missing_fields: tuple[str, ...] = ()

    @property
    def is_failure(self) -> bool:
        return self.status is not RuleStatus.PASSED


class StageResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    stage: Stage
    rules_version: str
    outcomes: tuple[RuleOutcome, ...]

    @property
    def failures(self) -> tuple[RuleOutcome, ...]:
        return tuple(o for o in self.outcomes if o.is_failure)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def outcome(self) -> Outcome:
        dominant = Outcome.PASS
        for failure in self.failures:
            assert failure.severity is not None
            candidate = _SEVERITY_TO_OUTCOME[failure.severity]
            if _OUTCOME_RANK[candidate] > _OUTCOME_RANK[dominant]:
                dominant = candidate
        return dominant

    @computed_field  # type: ignore[prop-decorator]
    @property
    def blocking_reason_codes(self) -> tuple[str, ...]:
        """Reason codes of the failures that determine the outcome."""
        dominant = self.outcome
        if dominant is Outcome.PASS:
            return ()
        codes = (
            f.reason_code
            for f in self.failures
            if f.severity is not None
            and _SEVERITY_TO_OUTCOME[f.severity] is dominant
            and f.reason_code is not None
        )
        return tuple(dict.fromkeys(codes))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def reason_codes(self) -> tuple[str, ...]:
        """Every failed rule's reason code, blocking or not, in rule order."""
        return tuple(dict.fromkeys(f.reason_code for f in self.failures if f.reason_code))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def non_overridable_reason_codes(self) -> tuple[str, ...]:
        """Failures a human reviewer is never allowed to override."""
        codes = (
            f.reason_code
            for f in self.failures
            if f.severity is not None and not f.severity.reviewer_overridable and f.reason_code
        )
        return tuple(dict.fromkeys(codes))
