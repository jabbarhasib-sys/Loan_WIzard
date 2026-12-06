from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from loan_wizard.schemas import (
    ConsentStatus,
    EmploymentType,
    KycStatus,
    LivenessStatus,
)
from loan_wizard.schemas.identity import Scenario
from loan_wizard.verification.names import names_match
from loan_wizard.verification.simulated import (
    SimulatedBureauProvider,
    SimulatedFaceMatchProvider,
    SimulatedIdentityProvider,
    SimulatedIncomeProvider,
    SimulatedSignalProvider,
    SyntheticSubject,
)
from loan_wizard.verification.toolset import FACE_MATCH_THRESHOLD, VerificationToolset

TODAY = date(2026, 10, 20)


def subject(scenario: Scenario = Scenario.CLEAN, **overrides) -> SyntheticSubject:
    base = {
        "scenario": scenario,
        "seed": 1234,
        "claimed_name": "Asha Rao",
        "employment_type": EmploymentType.SALARIED,
        "declared_monthly_income": Decimal("80000"),
        "date_of_birth": date(1995, 4, 12),
        "region": "KA",
    }
    return SyntheticSubject(**(base | overrides))


@pytest.fixture
def toolset() -> VerificationToolset:
    return VerificationToolset(
        SimulatedIdentityProvider(),
        SimulatedFaceMatchProvider(),
        SimulatedBureauProvider(),
        SimulatedIncomeProvider(),
        SimulatedSignalProvider(),
    )


def run(toolset, scenario=Scenario.CLEAN, **overrides):
    return toolset.verify(
        subject(scenario, **overrides), ConsentStatus.GRANTED, LivenessStatus.PASSED, TODAY
    )


def test_clean_scenario_verifies_everything(toolset):
    facts = run(toolset).facts
    assert facts.kyc_status is KycStatus.VERIFIED
    assert facts.age == 31
    assert facts.region == "KA"
    assert facts.pan_name_match is True
    assert facts.spoof_detected is False
    assert facts.geo_match is True
    assert facts.income_mismatch_pct == Decimal("0.00")
    assert facts.verified_monthly_income == Decimal("80000")
    assert facts.bureau_score is not None and facts.bureau_score >= 700
    assert facts.face_match_score is not None and facts.face_match_score >= 0.9
    assert facts.consent_status is ConsentStatus.GRANTED
    assert facts.liveness_status is LivenessStatus.PASSED


@pytest.mark.parametrize(
    ("scenario", "check"),
    [
        (Scenario.NAME_MISMATCH, lambda f: f.pan_name_match is False),
        (Scenario.LOW_BUREAU, lambda f: f.bureau_score is not None and f.bureau_score < 650),
        (Scenario.INCOME_MISMATCH, lambda f: f.income_mismatch_pct == Decimal("40.00")),
        (Scenario.SPOOF, lambda f: f.spoof_detected is True),
        (Scenario.THIN_FILE, lambda f: f.bureau_score is None),
        (Scenario.GEO_MISMATCH, lambda f: f.geo_match is False),
        (Scenario.DEVICE_ELEVATED, lambda f: f.device_risk == 0.70),
        (Scenario.DEVICE_BLOCKED, lambda f: f.device_risk == 0.95),
        (Scenario.FACE_MISMATCH, lambda f: f.kyc_status is KycStatus.FAILED),
        (
            Scenario.FACE_INCONCLUSIVE,
            lambda f: f.kyc_status is KycStatus.PENDING and f.face_match_score is None,
        ),
    ],
)
def test_each_scenario_changes_exactly_what_it_claims(toolset, scenario, check):
    assert check(run(toolset, scenario).facts)


def test_face_match_threshold_is_inclusive(toolset):
    class Borderline(SimulatedFaceMatchProvider):
        def match(self, subject):
            result = super().match(subject)
            return result.model_copy(update={"score": FACE_MATCH_THRESHOLD})

    tool = VerificationToolset(
        SimulatedIdentityProvider(),
        Borderline(),
        SimulatedBureauProvider(),
        SimulatedIncomeProvider(),
        SimulatedSignalProvider(),
    )
    assert run(tool).facts.kyc_status is KycStatus.VERIFIED


def test_same_input_gives_the_same_output(toolset):
    assert run(toolset) == run(toolset)


def test_different_seeds_vary_the_synthetic_numbers(toolset):
    scores = {run(toolset, seed=seed).facts.bureau_score for seed in range(40)}
    assert len(scores) > 5


def test_every_provider_result_is_labelled_simulated(toolset):
    output = run(toolset)
    assert len(output.providers) == 5
    assert {p.provider for p in output.providers} == {"simulated"}
    assert set(output.tool_versions) == {"identity", "face_match", "income", "signals"}
    assert output.bureau_snapshot_id.startswith("bureau-sim-1.0.0-")


def test_provider_summaries_hold_no_identity_numbers(toolset):
    text = " ".join(str(p.summary) for p in run(toolset).providers)
    assert "TST" not in text
    assert "112233445566" not in text


@pytest.mark.parametrize(
    ("born", "expected"),
    [
        (date(1995, 10, 20), 31),  # birthday today
        (date(1995, 10, 21), 30),  # birthday tomorrow
        (date(2000, 2, 29), 26),
    ],
)
def test_age_is_calculated_on_the_as_of_date(toolset, born, expected):
    assert run(toolset, date_of_birth=born).facts.age == expected


def test_income_mismatch_rounds_against_the_applicant(toolset):
    pct = run(toolset, Scenario.INCOME_MISMATCH, declared_monthly_income=Decimal("33333")).facts
    assert pct.income_mismatch_pct == Decimal("40.00")


def test_zero_declared_income_leaves_the_mismatch_unknown(toolset):
    facts = run(toolset, declared_monthly_income=Decimal("0")).facts
    assert facts.income_mismatch_pct is None


@pytest.mark.parametrize(
    ("claimed", "registered", "expected"),
    [
        ("Asha Rao", "asha rao", True),
        ("Rao, Asha", "Asha Rao", True),
        ("Asha  Rao.", "Asha Rao", True),
        ("Asha Rao", "Rohan Verma", False),
        ("Asha", "Asha Rao", False),
        ("", "", False),
        ("Mohammed Khan", "Mohd Khan", False),  # documented limitation
    ],
)
def test_name_matching(claimed, registered, expected):
    assert names_match(claimed, registered) is expected
