from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

from loan_wizard.schemas.facts import VerifiedFacts
from loan_wizard.schemas.outputs import Affordability, OfferTerms

_PRECISION = Decimal("0.0001")


def _ratio(numerator: Decimal, denominator: Decimal) -> Decimal:
    # Round up: a ratio that is 0.50004 must not slip under a 0.50 cap.
    return (numerator / denominator).quantize(_PRECISION, rounding=ROUND_CEILING)


def compute_affordability(facts: VerifiedFacts, offer: OfferTerms) -> Affordability:
    """Derive repayment ratios from verified income. Pure and deterministic."""
    income = facts.verified_monthly_income
    if income is None or income <= 0:
        return Affordability()

    obligations = facts.existing_monthly_obligations
    return Affordability(
        foir=None if obligations is None else _ratio(obligations + offer.emi, income),
        emi_to_income=_ratio(offer.emi, income),
        amount_to_income_multiple=_ratio(offer.principal, income),
    )
