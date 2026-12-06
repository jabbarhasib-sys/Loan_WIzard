"""Output contracts for each workflow component."""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from loan_wizard.schemas.enums import ConsentStatus, InputMode, Language, RiskBand


class ConsentResult(BaseModel):
    """Scripted prompt + ASR + constrained classifier. No free-form interpretation."""

    MAX_ATTEMPTS: ClassVar[int] = 2

    model_config = ConfigDict(frozen=True)

    status: ConsentStatus
    language: Language
    input_mode: InputMode
    script_version: str
    classifier_version: str
    attempts: int = Field(ge=1)
    transcript_segment: str
    asr_confidence: float = Field(ge=0.0, le=1.0)
    captured_at: AwareDatetime

    @property
    def needs_manual_review(self) -> bool:
        """Consent still unclear after the allowed re-asks goes to a human."""
        return self.status is ConsentStatus.UNCLEAR and self.attempts >= self.MAX_ATTEMPTS


class SoftAnomaly(BaseModel):
    """A warning from an LLM or verification tool.

    It may add a review flag, a timeline note, or request a re-check. It has no
    field that could alter a decision, price or score, by design.
    """

    model_config = ConfigDict(frozen=True)

    source: Literal["llm", "verification_tool"]
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]+$")
    note: str


class RiskResult(BaseModel):
    """Output of the ML risk model; the band comes from versioned thresholds."""

    model_config = ConfigDict(frozen=True)

    risk_pd: float = Field(ge=0.0, le=1.0)
    risk_band: RiskBand
    model_version: str
    thresholds_version: str
    reason_codes: tuple[str, ...] = ()
    soft_anomalies: tuple[SoftAnomaly, ...] = ()


class OfferTerms(BaseModel):
    """A single priced offer. Produced only by the deterministic pricing engine."""

    model_config = ConfigDict(frozen=True)

    principal: Decimal = Field(gt=0)
    annual_interest_rate_pct: Decimal = Field(ge=0)
    tenure_months: int = Field(gt=0)
    emi: Decimal = Field(gt=0)
    processing_fee: Decimal = Field(default=Decimal(0), ge=0)
    apr_pct: Decimal = Field(ge=0)


class PricingResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    pricing_version: str
    risk_band: RiskBand
    offers: tuple[OfferTerms, ...] = ()
    loop_count: int = Field(default=0, ge=0)


class Affordability(BaseModel):
    """Ratios derived from verified income and a proposed offer.

    ``None`` means the ratio could not be computed (e.g. no verified income); the
    rules engine treats that as missing data, never as a pass.
    """

    model_config = ConfigDict(frozen=True)

    foir: Decimal | None = None
    emi_to_income: Decimal | None = None
    amount_to_income_multiple: Decimal | None = None


class ExplanationResult(BaseModel):
    """Offer Explanation Agent output. Narrates a decision; never makes one."""

    model_config = ConfigDict(frozen=True)

    customer_text: str
    language: Language
    prompt_version: str
    llm_model_id: str
    langfuse_trace_id: str | None = None
