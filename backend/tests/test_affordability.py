from __future__ import annotations

from decimal import Decimal

import pytest

from loan_wizard.rules.affordability import compute_affordability
from loan_wizard.schemas import Outcome


def test_clean_offer_passes(engine, clean_facts, clean_offer):
    result = engine.evaluate_affordability(clean_facts, clean_offer)
    assert result.outcome is Outcome.PASS


def test_ratios(clean_facts, clean_offer):
    ratios = compute_affordability(clean_facts, clean_offer)
    assert ratios.foir == Decimal("0.2298")  # (5000 + 13380) / 80000 = 0.22975, rounded up
    assert ratios.emi_to_income == Decimal("0.1673")
    assert ratios.amount_to_income_multiple == Decimal("5.0000")


def test_ratio_rounds_up_so_a_marginal_breach_cannot_pass(clean_facts, clean_offer):
    facts = clean_facts.model_copy(
        update={
            "verified_monthly_income": Decimal("100000"),
            "existing_monthly_obligations": Decimal("36620.04"),
        }
    )
    offer = clean_offer.model_copy(update={"emi": Decimal("13380")})
    assert compute_affordability(facts, offer).foir == Decimal("0.5001")


@pytest.mark.parametrize(
    ("facts_update", "offer_update", "blocking"),
    [
        ({"existing_monthly_obligations": Decimal("30000")}, {}, ("FOIR_EXCEEDED",)),
        ({}, {"emi": Decimal("33000")}, ("EMI_TO_INCOME_EXCEEDED",)),
        (
            {"verified_monthly_income": Decimal("15000")},
            {"principal": Decimal("400000")},
            ("AMOUNT_EXCEEDS_INCOME_MULTIPLE",),
        ),
        ({}, {"principal": Decimal("1600000")}, ("AMOUNT_EXCEEDS_PRODUCT_CAP",)),
        ({}, {"tenure_months": 72}, ("TENURE_OUT_OF_POLICY",)),
        ({}, {"tenure_months": 3}, ("TENURE_OUT_OF_POLICY",)),
    ],
)
def test_breaches_trigger_pricing_retry(
    engine, clean_facts, clean_offer, facts_update, offer_update, blocking
):
    facts = clean_facts.model_copy(update=facts_update)
    offer = clean_offer.model_copy(update=offer_update)
    result = engine.evaluate_affordability(facts, offer)
    assert result.outcome is Outcome.RETRY_PRICING
    assert set(blocking) <= set(result.blocking_reason_codes)


def test_missing_income_cannot_be_judged(engine, clean_facts, clean_offer):
    facts = clean_facts.model_copy(update={"verified_monthly_income": None})
    result = engine.evaluate_affordability(facts, clean_offer)
    assert result.outcome is Outcome.RECOLLECT
    assert result.blocking_reason_codes == ("DATA_MISSING",)


def test_unknown_obligations_cannot_be_judged(engine, clean_facts, clean_offer):
    facts = clean_facts.model_copy(update={"existing_monthly_obligations": None})
    result = engine.evaluate_affordability(facts, clean_offer)
    assert result.outcome is Outcome.RECOLLECT
