from __future__ import annotations

from decimal import Decimal

import pytest

from loan_wizard.schemas import (
    ConsentStatus,
    EmploymentType,
    KycStatus,
    LivenessStatus,
    Outcome,
    RuleStatus,
)


def test_clean_applicant_passes(engine, clean_facts):
    result = engine.evaluate_eligibility(clean_facts)
    assert result.outcome is Outcome.PASS
    assert result.failures == ()
    assert result.blocking_reason_codes == ()


@pytest.mark.parametrize(
    ("override", "outcome", "blocking"),
    [
        ({"consent_status": ConsentStatus.DENIED}, Outcome.REJECT, ("CONSENT_DENIED",)),
        ({"consent_status": ConsentStatus.UNCLEAR}, Outcome.RECOLLECT, ("CONSENT_NOT_CONFIRMED",)),
        (
            {"consent_status": ConsentStatus.NOT_CAPTURED},
            Outcome.RECOLLECT,
            ("CONSENT_NOT_CONFIRMED",),
        ),
        ({"kyc_status": KycStatus.FAILED}, Outcome.REJECT, ("KYC_FAILED",)),
        ({"kyc_status": KycStatus.PENDING}, Outcome.RECOLLECT, ("KYC_INCOMPLETE",)),
        (
            {"liveness_status": LivenessStatus.FAILED},
            Outcome.RECOLLECT,
            ("LIVENESS_NOT_PASSED",),
        ),
        ({"spoof_detected": True}, Outcome.REJECT, ("FRAUD_SPOOF_DETECTED",)),
        ({"device_risk": 0.95}, Outcome.REJECT, ("FRAUD_DEVICE_BLOCKED",)),
        ({"device_risk": 0.7}, Outcome.MANUAL_REVIEW, ("DEVICE_RISK_ELEVATED",)),
        ({"geo_match": False}, Outcome.MANUAL_REVIEW, ("GEO_MISMATCH",)),
        ({"pan_name_match": False}, Outcome.MANUAL_REVIEW, ("PAN_NAME_MISMATCH",)),
        ({"age": 20}, Outcome.REJECT, ("AGE_BELOW_MIN",)),
        ({"age": 61}, Outcome.REJECT, ("AGE_ABOVE_MAX",)),
        ({"employment_type": EmploymentType.STUDENT}, Outcome.REJECT, ("EMPLOYMENT_NOT_ELIGIBLE",)),
        ({"region": "AS"}, Outcome.REJECT, ("REGION_NOT_SERVICEABLE",)),
        ({"bureau_score": 640}, Outcome.REJECT, ("BUREAU_SCORE_BELOW_MIN",)),
        (
            {"verified_monthly_income": Decimal("14999")},
            Outcome.REJECT,
            ("INCOME_BELOW_MIN",),
        ),
        ({"income_mismatch_pct": Decimal("40")}, Outcome.MANUAL_REVIEW, ("INCOME_MISMATCH",)),
    ],
)
def test_single_failure_outcomes(engine, clean_facts, override, outcome, blocking):
    facts = clean_facts.model_copy(update=override)
    result = engine.evaluate_eligibility(facts)
    assert result.outcome is outcome
    assert result.blocking_reason_codes == blocking


@pytest.mark.parametrize(
    ("boundary", "value", "outcome"),
    [
        ("age", 21, Outcome.PASS),
        ("age", 60, Outcome.PASS),
        ("bureau_score", 650, Outcome.PASS),
        ("verified_monthly_income", Decimal("15000"), Outcome.PASS),
        ("income_mismatch_pct", Decimal("25"), Outcome.PASS),
        ("device_risk", 0.6, Outcome.PASS),
    ],
)
def test_boundaries_are_inclusive(engine, clean_facts, boundary, value, outcome):
    facts = clean_facts.model_copy(update={boundary: value})
    assert engine.evaluate_eligibility(facts).outcome is outcome


def test_missing_data_fails_closed(engine, clean_facts):
    facts = clean_facts.model_copy(update={"age": None})
    result = engine.evaluate_eligibility(facts)
    assert result.outcome is Outcome.RECOLLECT
    assert result.blocking_reason_codes == ("DATA_MISSING",)
    missing = [o for o in result.outcomes if o.status is RuleStatus.MISSING_DATA]
    assert {o.rule_id for o in missing} == {"ELG-011", "ELG-012"}
    assert all(o.missing_fields == ("facts.age",) for o in missing)


def test_empty_facts_never_pass(engine):
    from loan_wizard.schemas import VerifiedFacts

    result = engine.evaluate_eligibility(VerifiedFacts())
    assert result.outcome is not Outcome.PASS
    assert all(o.status is RuleStatus.MISSING_DATA for o in result.outcomes)


def test_no_bureau_hit_goes_to_human(engine, clean_facts):
    facts = clean_facts.model_copy(update={"bureau_score": None})
    result = engine.evaluate_eligibility(facts)
    assert result.outcome is Outcome.MANUAL_REVIEW
    assert result.blocking_reason_codes == ("DATA_MISSING",)


def test_hard_failure_dominates_other_failures(engine, clean_facts):
    facts = clean_facts.model_copy(
        update={"age": 19, "geo_match": False, "liveness_status": LivenessStatus.PENDING}
    )
    result = engine.evaluate_eligibility(facts)
    assert result.outcome is Outcome.REJECT
    assert result.blocking_reason_codes == ("AGE_BELOW_MIN",)
    # Non-blocking failures stay visible for the audit trail.
    assert set(result.reason_codes) == {"AGE_BELOW_MIN", "GEO_MISMATCH", "LIVENESS_NOT_PASSED"}


def test_recollect_dominates_review(engine, clean_facts):
    facts = clean_facts.model_copy(update={"geo_match": False, "kyc_status": KycStatus.PENDING})
    result = engine.evaluate_eligibility(facts)
    assert result.outcome is Outcome.RECOLLECT


def test_denied_consent_blocks_with_denial_not_recollect(engine, clean_facts):
    facts = clean_facts.model_copy(update={"consent_status": ConsentStatus.DENIED})
    result = engine.evaluate_eligibility(facts)
    assert result.blocking_reason_codes == ("CONSENT_DENIED",)
    assert "CONSENT_NOT_CONFIRMED" in result.reason_codes
