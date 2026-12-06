"""Graph state and audit record.

``GraphState`` is the contract between every component in the workflow. Fields
are filled progressively; ``None`` means the producing step has not run.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from loan_wizard.hashing import sha256_hex
from loan_wizard.schemas.base import ResponseModel
from loan_wizard.schemas.checks import VerificationRecord
from loan_wizard.schemas.enums import ApplicationStatus, Language
from loan_wizard.schemas.facts import ExtractedApplication, VerifiedFacts
from loan_wizard.schemas.identity import IdentityClaim
from loan_wizard.schemas.outputs import (
    ConsentResult,
    ExplanationResult,
    OfferTerms,
    PricingResult,
    RiskResult,
)
from loan_wizard.schemas.review import ManualReviewCase
from loan_wizard.schemas.rule_results import Outcome, StageResult
from loan_wizard.schemas.verification import LivenessChallenge, LivenessResult


class VersionManifest(ResponseModel):
    """Everything needed to replay a decision. ``None`` = that stage never ran."""

    rules_version: str | None = None
    model_version: str | None = None
    risk_band_thresholds_version: str | None = None
    pricing_version: str | None = None
    prompt_version: str | None = None
    llm_model_id: str | None = None
    extraction_schema_version: str | None = None
    consent_script_version: str | None = None
    kyc_tool_versions: dict[str, str] = Field(default_factory=dict)
    bureau_mock_snapshot_id: str | None = None


class TimelineEvent(ResponseModel):
    model_config = ConfigDict(frozen=True)

    at: AwareDatetime
    component: str
    event: str
    reason_codes: tuple[str, ...] = ()


class AuditRecord(BaseModel):
    """Immutable decision record; enough to replay the decision bit for bit."""

    model_config = ConfigDict(frozen=True)

    application_id: str
    idempotency_key: str
    input_snapshot_hash: str
    versions: VersionManifest
    langfuse_trace_id: str | None = None
    loop_count: int = Field(ge=0)

    final_status: ApplicationStatus
    eligibility_outcome: Outcome | None = None
    affordability_outcome: Outcome | None = None
    reason_codes: tuple[str, ...] = ()

    reviewer_id: str | None = None
    override_reason: str | None = None
    created_at: AwareDatetime


class GraphState(BaseModel):
    application_id: str
    idempotency_key: str
    status: ApplicationStatus = ApplicationStatus.IN_PROGRESS
    language: Language = Language.ENGLISH

    extracted: ExtractedApplication = Field(default_factory=ExtractedApplication)
    consent: ConsentResult | None = None
    liveness_challenge: LivenessChallenge | None = None
    liveness: LivenessResult | None = None
    identity: IdentityClaim | None = None
    verification: VerificationRecord | None = None
    verified_facts: VerifiedFacts = Field(default_factory=VerifiedFacts)

    eligibility: StageResult | None = None
    risk: RiskResult | None = None
    pricing: PricingResult | None = None
    proposed_offer: OfferTerms | None = None
    affordability: StageResult | None = None
    explanation: ExplanationResult | None = None
    review: ManualReviewCase | None = None
    audit_log: list[AuditRecord] = Field(default_factory=list)

    loop_count: int = Field(default=0, ge=0)
    max_pricing_loops: int = Field(default=3, ge=1)

    versions: VersionManifest = Field(default_factory=VersionManifest)
    timeline: list[TimelineEvent] = Field(default_factory=list)

    @property
    def pricing_loops_exhausted(self) -> bool:
        return self.loop_count >= self.max_pricing_loops

    def with_event(
        self, *, at: datetime, component: str, event: str, reason_codes: tuple[str, ...] = ()
    ) -> GraphState:
        """Copy of the state with a timeline entry appended. Names only, never values."""
        entry = TimelineEvent(at=at, component=component, event=event, reason_codes=reason_codes)
        return self.model_copy(update={"timeline": [*self.timeline, entry]})

    def input_snapshot_hash(self) -> str:
        """Hash of everything the decision was computed from."""
        return sha256_hex(
            {
                "extracted": self.extracted,
                "consent": self.consent,
                "identity": self.identity,
                "verified_facts": self.verified_facts,
            }
        )
