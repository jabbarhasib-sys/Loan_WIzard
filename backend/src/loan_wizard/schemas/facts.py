from __future__ import annotations

from decimal import Decimal
from typing import ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from loan_wizard.schemas.enums import (
    ConsentStatus,
    EmploymentType,
    FieldSource,
    KycStatus,
    LivenessStatus,
)

T = TypeVar("T")


class ExtractedField(BaseModel, Generic[T]):
    """A value pulled from transcript/OCR/bank text, with extraction confidence."""

    model_config = ConfigDict(frozen=True)

    value: T | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source: FieldSource = FieldSource.TRANSCRIPT


def _empty() -> ExtractedField:  # type: ignore[type-arg]
    return ExtractedField()


class ExtractedApplication(BaseModel):
    """Output contract of the Data Extraction Agent.

    Values here are *claims* by the applicant. They never feed the rules engine
    directly; the verification toolset turns them into ``VerifiedFacts``.
    """

    REQUIRED: ClassVar[tuple[str, ...]] = (
        "full_name",
        "employment_type",
        "monthly_income",
        "requested_amount",
        "requested_tenure_months",
        "loan_purpose",
    )

    full_name: ExtractedField[str] = Field(default_factory=_empty)
    employment_type: ExtractedField[EmploymentType] = Field(default_factory=_empty)
    employer_name: ExtractedField[str] = Field(default_factory=_empty)
    monthly_income: ExtractedField[Decimal] = Field(default_factory=_empty)
    requested_amount: ExtractedField[Decimal] = Field(default_factory=_empty)
    requested_tenure_months: ExtractedField[int] = Field(default_factory=_empty)
    loan_purpose: ExtractedField[str] = Field(default_factory=_empty)
    address: ExtractedField[str] = Field(default_factory=_empty)

    def fields_needing_reask(self, min_confidence: float = 0.8) -> tuple[str, ...]:
        """Required fields that are absent or below the confidence threshold."""
        needing: list[str] = []
        for name in self.REQUIRED:
            extracted: ExtractedField = getattr(self, name)  # type: ignore[type-arg]
            if extracted.value is None or extracted.confidence < min_confidence:
                needing.append(name)
        return tuple(needing)


class VerifiedFacts(BaseModel):
    """Facts established by the verification toolset; the rules engine's only input.

    Every field is optional because verification runs incrementally. The rules
    engine fails closed on ``None``: a missing fact never counts as a pass.
    """

    model_config = ConfigDict(frozen=True)

    age: int | None = Field(default=None, ge=0, le=120)
    region: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    employment_type: EmploymentType | None = None

    consent_status: ConsentStatus | None = None
    kyc_status: KycStatus | None = None
    liveness_status: LivenessStatus | None = None
    spoof_detected: bool | None = None
    face_match_score: float | None = Field(default=None, ge=0.0, le=1.0)

    geo_match: bool | None = None
    pan_name_match: bool | None = None
    device_risk: float | None = Field(default=None, ge=0.0, le=1.0)

    bureau_score: int | None = Field(default=None, ge=300, le=900)
    verified_monthly_income: Decimal | None = Field(default=None, ge=0)
    income_mismatch_pct: Decimal | None = Field(default=None, ge=0)
    existing_monthly_obligations: Decimal | None = Field(default=None, ge=0)
