"""Admin review contracts (Slice 4). Everything shown here is simulated or synthetic."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from loan_wizard.schemas.base import ResponseModel
from loan_wizard.schemas.checks import ProviderResultView
from loan_wizard.schemas.enums import ApplicationStatus
from loan_wizard.schemas.review import ManualReviewCase, ReviewDecision
from loan_wizard.schemas.rule_results import Outcome, RuleStatus, Severity
from loan_wizard.schemas.state import AuditRecord, TimelineEvent, VersionManifest

ADMIN_NOTICE = (
    "Synthetic demo. Every check below is simulated. The recommendation comes from the "
    "policy rules; only a person can decide."
)


class QueueFilter(StrEnum):
    MANUAL_REVIEW = "manual_review"
    APPROVED_FOR_OFFER = "approved_for_offer"
    REJECTED = "rejected"
    RECOLLECTING = "recollecting"
    ALL = "all"


ReviewerId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]{1,39}$")]
OverrideReason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class CaseSummary(ResponseModel):
    case_id: str
    application_id: str
    applicant_name: str | None
    status: ApplicationStatus
    recommendation: Outcome | None
    reason_codes: list[str]
    non_overridable_reason_codes: list[str]
    opened_at: AwareDatetime
    decided_at: AwareDatetime | None


class CaseList(ResponseModel):
    cases: list[CaseSummary]


class ComparisonRow(ResponseModel):
    field: str
    label: str
    claimed: str | None
    verified: str | None
    match: Literal["match", "mismatch", "unverified"]


class RuleOutcomeView(ResponseModel):
    rule_id: str
    description: str
    status: RuleStatus
    severity: Severity | None
    reason_code: str | None
    missing_fields: list[str]


class CaseDetail(ResponseModel):
    case_id: str
    application_id: str
    status: ApplicationStatus
    recommendation: Outcome | None
    notice: str = ADMIN_NOTICE
    comparison: list[ComparisonRow]
    rules: list[RuleOutcomeView]
    reason_codes: list[str]
    non_overridable_reason_codes: list[str]
    can_approve: bool
    providers: list[ProviderResultView]
    timeline: list[TimelineEvent]
    versions: VersionManifest
    input_snapshot_hash: str
    review: ManualReviewCase
    audit_log: list[AuditRecord]


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_id: ReviewerId
    decision: ReviewDecision
    # Required for approvals (enforced by the service so the error names the field).
    override_reason: OverrideReason | None = Field(default=None)
