"""Human-override policy."""

from __future__ import annotations

from loan_wizard.schemas.review import ManualReviewCase
from loan_wizard.schemas.rule_results import Outcome, StageResult


def reviewer_may_override(result: StageResult) -> bool:
    """A reviewer may only overrule judgement-call failures.

    Missing consent, KYC or liveness failures, hard eligibility failures and
    fraud blocks require re-collection, correction or rejection instead.
    """
    return result.outcome is Outcome.MANUAL_REVIEW and not result.non_overridable_reason_codes


def open_review_case(case_id: str, application_id: str, result: StageResult) -> ManualReviewCase:
    return ManualReviewCase(
        case_id=case_id,
        application_id=application_id,
        reason_codes=result.reason_codes,
        non_overridable_reason_codes=result.non_overridable_reason_codes,
    )
