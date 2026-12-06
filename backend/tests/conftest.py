from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from loan_wizard.rules import RulesEngine
from loan_wizard.schemas import (
    ConsentStatus,
    EmploymentType,
    KycStatus,
    LivenessStatus,
    OfferTerms,
    VerifiedFacts,
)

POLICY_PATH = (
    Path(__file__).resolve().parent.parent / "src/loan_wizard/rules/policies/rules_v1.yaml"
)
NOW = datetime(2026, 10, 12, 9, 0, tzinfo=UTC)


@pytest.fixture(scope="session")
def engine() -> RulesEngine:
    return RulesEngine.from_yaml(POLICY_PATH)


@pytest.fixture
def clean_facts() -> VerifiedFacts:
    """A salaried applicant who passes every eligibility rule."""
    return VerifiedFacts(
        age=30,
        region="KA",
        employment_type=EmploymentType.SALARIED,
        consent_status=ConsentStatus.GRANTED,
        kyc_status=KycStatus.VERIFIED,
        liveness_status=LivenessStatus.PASSED,
        spoof_detected=False,
        face_match_score=0.95,
        geo_match=True,
        pan_name_match=True,
        device_risk=0.1,
        bureau_score=760,
        verified_monthly_income=Decimal("80000"),
        income_mismatch_pct=Decimal("5"),
        existing_monthly_obligations=Decimal("5000"),
    )


@pytest.fixture
def clean_offer() -> OfferTerms:
    return OfferTerms(
        principal=Decimal("400000"),
        annual_interest_rate_pct=Decimal("12.5"),
        tenure_months=36,
        emi=Decimal("13380"),
        processing_fee=Decimal("4000"),
        apr_pct=Decimal("13.4"),
    )
