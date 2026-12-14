from __future__ import annotations

from datetime import UTC, datetime, timedelta
from itertools import count

import pytest

from loan_wizard.onboarding import (
    InMemoryApplicationRepository,
    SubmissionInvalidError,
)
from loan_wizard.rules import RulesEngine
from loan_wizard.schemas import ApplicationStatus, Outcome
from loan_wizard.schemas.identity import IdentitySubmission
from loan_wizard.schemas.onboarding import ApplicationFieldsUpdate, SubmitRequest
from loan_wizard.verification import RuleBasedConsentClassifier, SimulatedLivenessChecker
from loan_wizard.verification.service import VerificationService
from tests.conftest import POLICY_PATH
from tests.flows import identity_payload, make_onboarding, verify_with_service

DETAILS = ApplicationFieldsUpdate(
    full_name="Asha Rao",
    employment_type="salaried",
    monthly_income="80000",
    requested_amount="400000",
    requested_tenure_months=36,
    loan_purpose="Home renovation",
)
ACK = SubmitRequest(demo_acknowledged=True)


class Harness:
    def __init__(self) -> None:
        ticks = count()
        start = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)

        def clock() -> datetime:
            return start + timedelta(seconds=next(ticks))

        self.repository = InMemoryApplicationRepository()
        self.onboarding = make_onboarding(self.repository, clock=clock)
        self.verification = VerificationService(
            self.repository,
            classifier=RuleBasedConsentClassifier(),
            liveness_checker=SimulatedLivenessChecker(),
            clock=clock,
        )

    def ready(self, scenario: str = "C", **identity) -> str:
        app_id = self.onboarding.start(None)[0].application_id
        self.onboarding.update(app_id, DETAILS)
        verify_with_service(self.verification, app_id, scenario)
        if identity:
            self.verification.submit_identity(
                app_id, IdentitySubmission(**identity_payload(scenario, **identity))
            )
        return app_id

    def events(self, app_id: str) -> list[str]:
        return [e.event for e in self.repository.get(app_id).timeline]


@pytest.fixture
def harness() -> Harness:
    return Harness()


# scenario letter -> (eligibility outcome, expected blocking reason codes)
ROUTES = {
    "C": (Outcome.PASS, ()),
    "N": (Outcome.MANUAL_REVIEW, ("PAN_NAME_MISMATCH",)),
    "L": (Outcome.REJECT, ("BUREAU_SCORE_BELOW_MIN",)),
    "M": (Outcome.MANUAL_REVIEW, ("INCOME_MISMATCH",)),
    "S": (Outcome.REJECT, ("FRAUD_SPOOF_DETECTED",)),
    "T": (Outcome.MANUAL_REVIEW, ("DATA_MISSING",)),
    "G": (Outcome.MANUAL_REVIEW, ("GEO_MISMATCH",)),
    "D": (Outcome.MANUAL_REVIEW, ("DEVICE_RISK_ELEVATED",)),
    "B": (Outcome.REJECT, ("FRAUD_DEVICE_BLOCKED",)),
    "F": (Outcome.REJECT, ("KYC_FAILED",)),
}


@pytest.mark.parametrize(("letter", "route"), list(ROUTES.items()))
def test_each_scenario_reaches_the_expected_recommendation(harness, letter, route):
    outcome, blocking = route
    app_id = harness.ready(letter)
    response = harness.onboarding.submit(app_id, ACK)

    state = harness.repository.get(app_id)
    assert state.eligibility.outcome is outcome
    assert state.eligibility.blocking_reason_codes == blocking
    # Every recommendation, even a rejection, waits for a person.
    assert response.status is ApplicationStatus.MANUAL_REVIEW
    assert response.decision_made is False
    assert state.review is not None and state.review.status.value == "pending"
    assert state.audit_log == []


def test_non_overridable_failures_are_carried_onto_the_case(harness):
    app_id = harness.ready("S")
    harness.onboarding.submit(app_id, ACK)
    case = harness.repository.get(app_id).review
    assert case.non_overridable_reason_codes == ("FRAUD_SPOOF_DETECTED",)


def test_review_flags_are_overridable(harness):
    app_id = harness.ready("G")
    harness.onboarding.submit(app_id, ACK)
    assert harness.repository.get(app_id).review.non_overridable_reason_codes == ()


def test_recollect_keeps_the_application_open_and_names_the_step(harness):
    app_id = harness.ready("R")
    with pytest.raises(SubmissionInvalidError) as caught:
        harness.onboarding.submit(app_id, ACK)

    errors = caught.value.field_errors
    assert [e.field for e in errors] == ["identity"]
    assert errors[0].code == "recollect"
    assert "identity details" in errors[0].message

    state = harness.repository.get(app_id)
    assert state.status is ApplicationStatus.IN_PROGRESS  # still editable
    assert state.review is None
    assert state.eligibility.outcome is Outcome.RECOLLECT
    events = harness.events(app_id)
    assert "recollect_requested" in events
    assert "review_case_opened" not in events


def test_recollect_message_does_not_reveal_internal_signals(harness):
    app_id = harness.ready("R")
    with pytest.raises(SubmissionInvalidError) as caught:
        harness.onboarding.submit(app_id, ACK)
    text = caught.value.field_errors[0].message
    for leak in ("face", "score", "spoof", "fraud", "bureau"):
        assert leak not in text.lower()


def test_fixing_the_identity_lets_the_resubmission_through(harness):
    app_id = harness.ready("R")
    with pytest.raises(SubmissionInvalidError):
        harness.onboarding.submit(app_id, ACK)
    harness.verification.submit_identity(app_id, IdentitySubmission(**identity_payload("C")))
    response = harness.onboarding.submit(app_id, ACK)
    assert response.status is ApplicationStatus.MANUAL_REVIEW
    assert harness.repository.get(app_id).eligibility.outcome is Outcome.PASS


def test_submitted_applications_are_read_only(harness):
    app_id = harness.ready()
    harness.onboarding.submit(app_id, ACK)
    from loan_wizard.onboarding import ApplicationLockedError

    with pytest.raises(ApplicationLockedError):
        harness.verification.submit_identity(app_id, IdentitySubmission(**identity_payload()))


class TestIdempotencyAndDeterminism:
    def test_verification_is_not_repeated_for_the_same_inputs(self, harness):
        app_id = harness.ready("R")  # recollect keeps the application open
        for _ in range(3):
            with pytest.raises(SubmissionInvalidError):
                harness.onboarding.submit(app_id, ACK)
        assert harness.events(app_id).count("verification_completed") == 1

    def test_new_identity_forces_a_new_verification_run(self, harness):
        app_id = harness.ready("R")
        with pytest.raises(SubmissionInvalidError):
            harness.onboarding.submit(app_id, ACK)
        harness.verification.submit_identity(app_id, IdentitySubmission(**identity_payload("N")))
        harness.onboarding.submit(app_id, ACK)
        assert harness.events(app_id).count("verification_completed") == 2

    def test_two_applications_with_the_same_inputs_get_the_same_decision(self):
        results = []
        for _ in range(2):
            harness = Harness()
            app_id = harness.ready("M")
            harness.onboarding.submit(app_id, ACK)
            state = harness.repository.get(app_id)
            results.append((state.eligibility, state.verified_facts, state.versions))
        assert results[0] == results[1]


def test_versions_are_recorded_for_replay(harness):
    app_id = harness.ready()
    harness.onboarding.submit(app_id, ACK)
    versions = harness.repository.get(app_id).versions
    engine = RulesEngine.from_yaml(POLICY_PATH)
    assert versions.rules_version == engine.rules_version
    assert set(versions.kyc_tool_versions) == {"identity", "face_match", "income", "signals"}
    assert versions.bureau_mock_snapshot_id.startswith("bureau-sim-1.0.0-")
    assert versions.consent_script_version.startswith("consent-1.0.0+")


def test_timeline_events_in_order(harness):
    app_id = harness.ready()
    harness.onboarding.submit(app_id, ACK)
    events = harness.events(app_id)
    assert events[-7:] == [
        "application_submitted",
        "verification_completed",
        "eligibility_evaluated",
        "risk_scored",
        "pricing_completed",
        "offer_proposed",
        "review_case_opened",
    ]
    state = harness.repository.get(app_id)
    assert state.risk is not None
    assert state.pricing is not None
    assert state.proposed_offer is not None
    assert state.affordability is not None
