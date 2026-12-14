"""Tests for deterministic pricing, affordability offer selection, and risk scoring."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from loan_wizard.rules import RulesEngine
from loan_wizard.rules.pricing import (
    build_offers_for_band,
    compute_emi,
    run_pricing_loop,
    score_risk,
    select_best_offer,
)
from loan_wizard.schemas import EmploymentType, RiskBand, VerifiedFacts
from loan_wizard.schemas.rule_results import Outcome

RULES_PATH = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "loan_wizard"
    / "rules"
    / "policies"
    / "rules_v1.yaml"
)


def _facts(**overrides) -> VerifiedFacts:
    base = {
        "age": 30,
        "region": "KA",
        "employment_type": EmploymentType.SALARIED,
        "bureau_score": 760,
        "verified_monthly_income": Decimal("80000"),
        "income_mismatch_pct": Decimal("0"),
        "existing_monthly_obligations": Decimal("5000"),
        "device_risk": 0.1,
    }
    base.update(overrides)
    return VerifiedFacts(**base)


def test_compute_emi_zero_rate():
    assert compute_emi(Decimal("12000"), Decimal("0"), 12) == Decimal("1000.00")


def test_select_best_offer_succeeds_for_affordable_request():
    engine = RulesEngine.from_yaml(RULES_PATH)
    facts = _facts()
    offers = build_offers_for_band(RiskBand.LOW, Decimal("200000"), 24, engine._params)
    selected = select_best_offer(offers, facts, engine)
    assert selected is not None
    assert selected.principal == Decimal("200000")
    assert engine.evaluate_affordability(facts, selected).outcome is Outcome.PASS


def test_run_pricing_loop_resizes_high_foir_request():
    engine = RulesEngine.from_yaml(RULES_PATH)
    # 50k income, 15k existing obligations -> max total obligations = 25k -> max EMI = 10k
    facts = _facts(
        verified_monthly_income=Decimal("50000"),
        existing_monthly_obligations=Decimal("15000"),
    )
    risk = score_risk(facts)
    result = run_pricing_loop(
        risk,
        facts,
        Decimal("600000"),
        12,
        engine._params,
        engine,
        max_loops=3,
    )
    assert len(result.offers) == 1
    assert engine.evaluate_affordability(facts, result.offers[0]).outcome is Outcome.PASS
    assert result.loop_count > 0
