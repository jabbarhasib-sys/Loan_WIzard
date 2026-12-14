"""Deterministic pricing engine with risk-based pricing and resize loop."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from loan_wizard.rules.engine import RulesEngine
from loan_wizard.schemas.enums import RiskBand
from loan_wizard.schemas.facts import VerifiedFacts
from loan_wizard.schemas.outputs import OfferTerms, PricingResult, RiskResult
from loan_wizard.schemas.rule_results import Outcome, RuleStatus


def _default_spreads() -> dict[RiskBand, Decimal]:
    return {
        RiskBand.LOW: Decimal("0.0"),
        RiskBand.MEDIUM: Decimal("2.0"),
        RiskBand.HIGH: Decimal("5.0"),
        RiskBand.VERY_HIGH: Decimal("8.0"),
    }


@dataclass(frozen=True)
class PricingParameters:
    """Immutable pricing parameters loaded from policy."""

    base_rate_pct: Decimal = Decimal("10.0")
    risk_band_spread: dict[RiskBand, Decimal] = field(default_factory=_default_spreads)
    processing_fee_pct: Decimal = Decimal("1.5")
    max_processing_fee: Decimal = Decimal("10000")
    min_emi: Decimal = Decimal("500")
    round_emi_to: Decimal = Decimal("100")


DEFAULT_PRICING_PARAMS = PricingParameters()


def compute_emi(principal: Decimal, annual_rate_pct: Decimal, tenure_months: int) -> Decimal:
    """Compute EMI using standard reducing balance formula.

    EMI = P * r * (1+r)^n / ((1+r)^n - 1)
    where r = monthly rate = annual_rate / 12 / 100
    """
    if tenure_months <= 0:
        raise ValueError("Tenure must be positive")

    monthly_rate = (annual_rate_pct / Decimal("100")) / Decimal("12")
    if monthly_rate == 0:
        return (principal / Decimal(tenure_months)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    factor = (Decimal("1") + monthly_rate) ** tenure_months
    emi = principal * monthly_rate * factor / (factor - Decimal("1"))
    return emi.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def compute_apr(
    principal: Decimal,
    annual_rate_pct: Decimal,
    tenure_months: int,
    processing_fee: Decimal,
) -> Decimal:
    """Compute APR including processing fee (simplified)."""
    total_payable = (
        compute_emi(principal, annual_rate_pct, tenure_months) * tenure_months + processing_fee
    )
    total_interest = total_payable - principal
    years = Decimal(tenure_months) / Decimal("12")
    if years == 0:
        return Decimal("0")
    return (total_interest / principal / years * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def round_emi(emi: Decimal, round_to: Decimal = Decimal("100")) -> Decimal:
    """Round EMI to nearest round_to."""
    return (emi / round_to).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * round_to


def price_offer(
    principal: Decimal,
    risk_band: RiskBand,
    tenure_months: int,
    pricing_params: PricingParameters = DEFAULT_PRICING_PARAMS,
) -> OfferTerms:
    """Price a single offer given principal, risk band, and tenure."""
    annual_rate = min(
        pricing_params.base_rate_pct + pricing_params.risk_band_spread[risk_band],
        Decimal("36.0"),
    )

    emi = round_emi(compute_emi(principal, annual_rate, tenure_months), pricing_params.round_emi_to)
    if emi < pricing_params.min_emi:
        emi = pricing_params.min_emi

    processing_fee = min(
        (principal * pricing_params.processing_fee_pct / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ),
        pricing_params.max_processing_fee,
    )

    apr = compute_apr(principal, annual_rate, tenure_months, processing_fee)

    return OfferTerms(
        principal=principal,
        annual_interest_rate_pct=annual_rate,
        tenure_months=tenure_months,
        emi=emi,
        processing_fee=processing_fee,
        apr_pct=apr,
    )


def build_offers_for_band(
    risk_band: RiskBand,
    requested_amount: Decimal,
    requested_tenure: int,
    params: dict[str, Any],
    pricing_params: PricingParameters = DEFAULT_PRICING_PARAMS,
) -> list[OfferTerms]:
    """Build a list of candidate offers for a risk band, varying amount and tenure."""
    offers: list[OfferTerms] = []

    max_loan = Decimal(str(params.get("max_loan_amount", "1500000")))
    step = max(Decimal("1"), (max_loan / Decimal("10")).quantize(Decimal("1")))
    min_amount = max_loan * Decimal("0.1")

    amounts: list[Decimal] = []
    current = min(requested_amount, max_loan)
    while current >= min_amount:
        amounts.append(current)
        current -= step

    tenures = [requested_tenure]
    for candidate_tenure in (36, 60, 24, 12):
        if candidate_tenure not in tenures:
            tenures.append(candidate_tenure)

    min_tenure = int(params.get("min_tenure_months", 6))
    max_tenure = int(params.get("max_tenure_months", 60))

    for amount in amounts:
        for tenure in tenures:
            if tenure < min_tenure or tenure > max_tenure or amount > max_loan:
                continue
            offers.append(price_offer(amount, risk_band, tenure, pricing_params))

    offers.sort(key=lambda o: (-o.principal, o.tenure_months))
    return offers


def select_best_offer(
    offers: list[OfferTerms],
    facts: VerifiedFacts,
    engine: RulesEngine,
) -> OfferTerms | None:
    """Select the best offer that passes affordability checks.

    Starts with highest principal, shortest tenure. If affordability returns
    retry_pricing (resize), tries smaller/longer offers.
    """
    for offer in offers:
        affordability_result = engine.evaluate_affordability(facts, offer)
        if affordability_result.outcome is Outcome.PASS:
            return offer
        if affordability_result.outcome is not Outcome.RETRY_PRICING:
            break
    return None


def run_pricing_loop(
    risk_result: RiskResult,
    facts: VerifiedFacts,
    requested_amount: Decimal,
    requested_tenure: int,
    params: dict[str, Any],
    engine: RulesEngine,
    max_loops: int = 3,
    pricing_params: PricingParameters = DEFAULT_PRICING_PARAMS,
) -> PricingResult:
    """Run the pricing loop: generate offers, test affordability, resize if needed."""
    offers = build_offers_for_band(
        risk_result.risk_band, requested_amount, requested_tenure, params, pricing_params
    )

    selected_offer: OfferTerms | None = None
    loop_count = 0

    for idx, offer in enumerate(offers):
        affordability_result = engine.evaluate_affordability(facts, offer)
        if affordability_result.outcome is Outcome.PASS:
            selected_offer = offer
            loop_count = min(idx, max_loops)
            break
        if all(
            r.severity == "resize"
            for r in affordability_result.outcomes
            if r.status is not RuleStatus.PASSED
        ):
            loop_count = min(idx + 1, max_loops)
            continue
        break

    return PricingResult(
        pricing_version="1.0.0+pricing-v1",
        risk_band=risk_result.risk_band,
        offers=(selected_offer,) if selected_offer else (),
        loop_count=loop_count,
    )


def score_risk(facts: VerifiedFacts, model_version: str = "risk-model-v1") -> RiskResult:
    """Simulated deterministic risk scoring based on verified facts."""
    score = 0.0
    reason_codes: list[str] = []

    if facts.bureau_score is not None:
        if facts.bureau_score >= 750:
            score += 5
        elif facts.bureau_score >= 700:
            score += 15
        elif facts.bureau_score >= 650:
            score += 25
        else:
            score += 35
            reason_codes.append("BUREAU_SCORE_LOW")
    else:
        score += 20
        reason_codes.append("BUREAU_NO_HIT")

    if facts.employment_type == "salaried":
        score += 5
    elif facts.employment_type == "self_employed":
        score += 10
    else:
        score += 20
        reason_codes.append("EMPLOYMENT_UNSTABLE")

    if facts.income_mismatch_pct is not None:
        if facts.income_mismatch_pct <= 10:
            score += 2
        elif facts.income_mismatch_pct <= 20:
            score += 8
        else:
            score += 15
            reason_codes.append("INCOME_MISMATCH_HIGH")
    else:
        score += 10

    if (
        facts.existing_monthly_obligations is not None
        and facts.verified_monthly_income is not None
        and facts.verified_monthly_income > 0
    ):
        foir = (facts.existing_monthly_obligations / facts.verified_monthly_income) * 100
        if foir <= 30:
            score += 3
        elif foir <= 45:
            score += 10
        else:
            score += 15
            reason_codes.append("FOIR_HIGH")
    else:
        score += 8

    if facts.device_risk is not None:
        if facts.device_risk >= 0.9:
            score += 10
            reason_codes.append("DEVICE_RISK_HIGH")
        elif facts.device_risk >= 0.6:
            score += 5
            reason_codes.append("DEVICE_RISK_ELEVATED")
        else:
            score += 1
    else:
        score += 5

    if score <= 15:
        risk_band = RiskBand.LOW
    elif score <= 35:
        risk_band = RiskBand.MEDIUM
    elif score <= 60:
        risk_band = RiskBand.HIGH
    else:
        risk_band = RiskBand.VERY_HIGH

    risk_pd = min(score / 100.0, 0.95)

    return RiskResult(
        risk_pd=risk_pd,
        risk_band=risk_band,
        model_version=model_version,
        thresholds_version="thresholds-v1",
        reason_codes=tuple(reason_codes),
        soft_anomalies=(),
    )
