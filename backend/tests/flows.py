"""Shared test flows for completing the verification steps."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from loan_wizard.onboarding import ApplicationRepository, OnboardingService
from loan_wizard.onboarding.pipeline import SubmissionPipeline
from loan_wizard.rules import RulesEngine
from loan_wizard.schemas import Language
from loan_wizard.schemas.identity import IdentitySubmission
from loan_wizard.schemas.verification import ConsentSubmission
from loan_wizard.verification.service import VerificationService
from loan_wizard.verification.simulated import (
    SimulatedBureauProvider,
    SimulatedFaceMatchProvider,
    SimulatedIdentityProvider,
    SimulatedIncomeProvider,
    SimulatedSignalProvider,
)
from loan_wizard.verification.toolset import VerificationToolset
from tests.conftest import POLICY_PATH

CONSENT_TRANSCRIPT = "yes please proceed"

# Synthetic identity. The 5th PAN character picks the scenario (C = clean).
SYNTHETIC_AADHAAR = "112233445566"


def identity_payload(scenario_letter: str = "C", **overrides: str) -> dict[str, str]:
    payload = {
        "pan": f"TSTP{scenario_letter}1234X",
        "aadhaar": SYNTHETIC_AADHAAR,
        "date_of_birth": "1995-04-12",
        "region": "KA",
    }
    return payload | overrides


def make_pipeline(clock: Callable[[], datetime] | None = None) -> SubmissionPipeline:
    toolset = VerificationToolset(
        SimulatedIdentityProvider(),
        SimulatedFaceMatchProvider(),
        SimulatedBureauProvider(),
        SimulatedIncomeProvider(),
        SimulatedSignalProvider(),
    )
    engine = RulesEngine.from_yaml(POLICY_PATH)
    return SubmissionPipeline(toolset, engine, clock or (lambda: datetime.now(UTC)))


def make_onboarding(repository: ApplicationRepository, clock=None, **kwargs) -> OnboardingService:
    extra = {"clock": clock} if clock else {}
    return OnboardingService(repository, make_pipeline(clock), **extra, **kwargs)


def complete_verification(
    client: TestClient, application_id: str, scenario_letter: str = "C"
) -> None:
    """Consent by typing, simulated liveness and synthetic identity, over HTTP."""
    identity = client.put(
        f"/applications/{application_id}/identity", json=identity_payload(scenario_letter)
    )
    assert identity.status_code == 200, identity.text
    consent = client.post(
        f"/applications/{application_id}/consent",
        json={"language": "en", "transcript": CONSENT_TRANSCRIPT, "input_mode": "text"},
    )
    assert consent.status_code == 200, consent.text
    challenge = client.post(f"/applications/{application_id}/liveness/challenge").json()
    result = client.post(
        f"/applications/{application_id}/liveness/result",
        json={"challenge_id": challenge["challenge_id"], "completed_steps": challenge["steps"]},
    )
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "passed"


def verify_with_service(
    service: VerificationService, application_id: str, scenario_letter: str = "C"
) -> None:
    """The same flow against the service directly."""
    service.submit_identity(application_id, IdentitySubmission(**identity_payload(scenario_letter)))
    service.submit_consent(
        application_id,
        ConsentSubmission(
            language=Language.ENGLISH, transcript=CONSENT_TRANSCRIPT, input_mode="text"
        ),
    )
    challenge = service.issue_liveness_challenge(application_id)
    from loan_wizard.schemas.verification import LivenessSubmission

    service.submit_liveness(
        application_id,
        LivenessSubmission(challenge_id=challenge.challenge_id, completed_steps=challenge.steps),
    )
