from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from loan_wizard.onboarding import (
    ApplicationLockedError,
    ApplicationNotFoundError,
    InMemoryApplicationRepository,
    StepConflictError,
    VideoNotConfiguredError,
)
from loan_wizard.schemas import (
    ConsentStatus,
    InputMode,
    Language,
    LivenessStatus,
    LivenessStep,
)
from loan_wizard.schemas.onboarding import ApplicationFieldsUpdate, SubmitRequest
from loan_wizard.schemas.verification import ConsentSubmission, LivenessSubmission
from loan_wizard.verification import (
    LiveKitTokenIssuer,
    RuleBasedConsentClassifier,
    SimulatedLivenessChecker,
)
from loan_wizard.verification.consent_scripts import SCRIPT_VERSION, get_script
from loan_wizard.verification.service import MIN_ASR_CONFIDENCE, VerificationService
from tests.flows import make_onboarding

SECRET = "unit-test-secret-unit-test-secret-1234"


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 10, 20, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def repository() -> InMemoryApplicationRepository:
    return InMemoryApplicationRepository()


@pytest.fixture
def issuer() -> LiveKitTokenIssuer:
    return LiveKitTokenIssuer("wss://demo.example.livekit.cloud", "devkey", SECRET)


def make_service(repository, clock, issuer=None) -> VerificationService:
    ids = iter(f"challenge-{n}" for n in range(1, 100))
    return VerificationService(
        repository,
        classifier=RuleBasedConsentClassifier(),
        liveness_checker=SimulatedLivenessChecker(),
        token_issuer=issuer,
        clock=clock,
        challenge_id_factory=lambda: next(ids),
        rng=random.Random(7),
    )


@pytest.fixture
def service(repository, clock) -> VerificationService:
    return make_service(repository, clock)


@pytest.fixture
def app_id(repository, clock) -> str:
    onboarding = make_onboarding(repository, clock=clock)
    return onboarding.start(None)[0].application_id


def typed(text: str, language: Language = Language.ENGLISH) -> ConsentSubmission:
    return ConsentSubmission(language=language, transcript=text, input_mode=InputMode.TEXT)


def spoken(text: str, confidence: float) -> ConsentSubmission:
    return ConsentSubmission(
        language=Language.ENGLISH,
        transcript=text,
        input_mode=InputMode.VOICE,
        asr_confidence=confidence,
    )


class TestConsent:
    def test_clear_yes_is_recorded_with_versions(self, service, repository, app_id):
        outcome = service.submit_consent(app_id, typed("yes I agree"))
        assert outcome.status is ConsentStatus.GRANTED
        assert outcome.attempts_remaining == 0
        stored = repository.get(app_id).consent
        assert stored is not None
        assert stored.script_version == SCRIPT_VERSION
        assert stored.classifier_version == RuleBasedConsentClassifier.version
        assert stored.input_mode is InputMode.TEXT
        assert stored.attempts == 1

    def test_no_is_final(self, service, app_id):
        outcome = service.submit_consent(app_id, typed("no"))
        assert outcome.status is ConsentStatus.DENIED
        assert "cannot continue" in outcome.message
        with pytest.raises(StepConflictError) as caught:
            service.submit_consent(app_id, typed("yes"))
        assert caught.value.code == "consent_already_recorded"

    def test_granted_consent_cannot_be_overwritten(self, service, app_id):
        service.submit_consent(app_id, typed("yes"))
        with pytest.raises(StepConflictError) as caught:
            service.submit_consent(app_id, typed("no"))
        assert caught.value.code == "consent_already_recorded"

    def test_unclear_then_clear_counts_attempts(self, service, app_id):
        first = service.submit_consent(app_id, typed("maybe"))
        assert first.status is ConsentStatus.UNCLEAR
        assert (first.attempts, first.attempts_remaining) == (1, 1)
        second = service.submit_consent(app_id, typed("yes"))
        assert (second.status, second.attempts) == (ConsentStatus.GRANTED, 2)

    def test_unclear_twice_goes_to_a_person_and_closes_the_step(self, service, app_id):
        service.submit_consent(app_id, typed("maybe"))
        second = service.submit_consent(app_id, typed("hmm"))
        assert second.needs_manual_review
        assert second.attempts_remaining == 0
        with pytest.raises(StepConflictError) as caught:
            service.submit_consent(app_id, typed("yes"))
        assert caught.value.code == "consent_needs_review"

    def test_low_confidence_speech_is_never_trusted(self, service, app_id):
        outcome = service.submit_consent(app_id, spoken("yes", MIN_ASR_CONFIDENCE - 0.01))
        assert outcome.status is ConsentStatus.UNCLEAR
        assert "could not hear" in outcome.message

    def test_confident_speech_is_classified(self, service, app_id):
        outcome = service.submit_consent(app_id, spoken("haan", 0.93))
        assert outcome.status is ConsentStatus.GRANTED

    def test_typed_answers_ignore_any_supplied_confidence(self, service, repository, app_id):
        submission = ConsentSubmission(
            language=Language.ENGLISH,
            transcript="yes",
            input_mode=InputMode.TEXT,
            asr_confidence=0.0,
        )
        assert service.submit_consent(app_id, submission).status is ConsentStatus.GRANTED
        assert repository.get(app_id).consent.asr_confidence == 1.0

    def test_voice_requires_a_confidence(self):
        with pytest.raises(ValueError, match="confidence"):
            ConsentSubmission(
                language=Language.ENGLISH, transcript="yes", input_mode=InputMode.VOICE
            )

    def test_unknown_application(self, service):
        with pytest.raises(ApplicationNotFoundError):
            service.submit_consent("app_missing", typed("yes"))
        with pytest.raises(ApplicationNotFoundError):
            service.consent_script("app_missing", Language.ENGLISH)

    def test_transcript_never_reaches_the_timeline(self, service, repository, app_id):
        service.submit_consent(app_id, typed("yes absolutely"))
        timeline = json.dumps([e.model_dump(mode="json") for e in repository.get(app_id).timeline])
        assert "absolutely" not in timeline
        assert "consent_granted" in timeline


class TestConsentScripts:
    @pytest.mark.parametrize("language", list(Language))
    def test_every_language_has_a_prompt(self, language):
        script = get_script(language)
        assert script.prompt_text
        assert script.script_version == SCRIPT_VERSION
        assert script.max_attempts == 2

    def test_version_carries_a_content_hash(self):
        assert SCRIPT_VERSION.startswith("consent-1.0.0+")
        assert len(SCRIPT_VERSION.split("+")[1]) == 12


class TestVideoSession:
    def test_not_configured(self, service, app_id):
        with pytest.raises(VideoNotConfiguredError):
            service.start_video_session(app_id)

    def test_token_is_scoped_to_one_room_and_expires(self, repository, clock, issuer, app_id):
        service = make_service(repository, clock, issuer)
        session = service.start_video_session(app_id)
        claims = jwt.decode(
            session.participant_token, SECRET, algorithms=["HS256"], options={"verify_aud": False}
        )
        assert claims["iss"] == "devkey"
        assert claims["sub"] == session.participant_identity == f"applicant-{app_id}"
        assert claims["video"] == {
            "roomJoin": True,
            "room": f"lw-{app_id}",
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": False,
        }
        assert claims["exp"] - claims["nbf"] == 15 * 60
        assert session.room_name == f"lw-{app_id}"
        assert session.expires_at == clock.now + timedelta(minutes=15)
        assert session.server_url == "wss://demo.example.livekit.cloud"

    def test_response_never_contains_the_secret(self, repository, clock, issuer, app_id):
        session = make_service(repository, clock, issuer).start_video_session(app_id)
        assert SECRET not in session.model_dump_json()

    def test_unknown_application_gets_no_token(self, repository, clock, issuer):
        with pytest.raises(ApplicationNotFoundError):
            make_service(repository, clock, issuer).start_video_session("app_missing")

    def test_event_is_recorded_without_the_token(self, repository, clock, issuer, app_id):
        session = make_service(repository, clock, issuer).start_video_session(app_id)
        timeline = json.dumps([e.model_dump(mode="json") for e in repository.get(app_id).timeline])
        assert "video_session_started" in timeline
        assert session.participant_token not in timeline


class TestLiveness:
    def test_challenge_has_three_distinct_steps_and_a_short_life(self, service, clock, app_id):
        challenge = service.issue_liveness_challenge(app_id)
        assert len(challenge.steps) == 3
        assert len(set(challenge.steps)) == 3
        assert challenge.expires_at == clock.now + timedelta(seconds=90)
        assert "Simulated" in challenge.notice

    def test_correct_steps_in_order_pass(self, service, repository, app_id):
        challenge = service.issue_liveness_challenge(app_id)
        outcome = service.submit_liveness(
            app_id,
            LivenessSubmission(
                challenge_id=challenge.challenge_id, completed_steps=challenge.steps
            ),
        )
        assert outcome.status is LivenessStatus.PASSED
        assert outcome.provider == "simulated"
        stored = repository.get(app_id)
        assert stored.liveness.provider == "simulated"
        assert stored.liveness_challenge is None  # single use

    def test_wrong_order_fails_and_allows_a_retry(self, service, app_id):
        challenge = service.issue_liveness_challenge(app_id)
        outcome = service.submit_liveness(
            app_id,
            LivenessSubmission(
                challenge_id=challenge.challenge_id,
                completed_steps=list(reversed(challenge.steps)),
            ),
        )
        assert outcome.status is LivenessStatus.FAILED
        assert (outcome.attempts, outcome.attempts_remaining) == (1, 2)
        assert not outcome.needs_manual_review

    def test_a_challenge_cannot_be_replayed(self, service, app_id):
        challenge = service.issue_liveness_challenge(app_id)
        submission = LivenessSubmission(
            challenge_id=challenge.challenge_id, completed_steps=[LivenessStep.SMILE]
        )
        service.submit_liveness(app_id, submission)  # fails, consumes the challenge
        with pytest.raises(StepConflictError) as caught:
            service.submit_liveness(app_id, submission)
        assert caught.value.code == "liveness_challenge_invalid"

    def test_reissuing_invalidates_the_previous_challenge(self, service, app_id):
        old = service.issue_liveness_challenge(app_id)
        service.issue_liveness_challenge(app_id)
        with pytest.raises(StepConflictError) as caught:
            service.submit_liveness(
                app_id,
                LivenessSubmission(challenge_id=old.challenge_id, completed_steps=old.steps),
            )
        assert caught.value.code == "liveness_challenge_invalid"

    def test_expired_challenge_is_rejected_without_using_an_attempt(
        self, service, repository, clock, app_id
    ):
        challenge = service.issue_liveness_challenge(app_id)
        clock.advance(seconds=91)
        with pytest.raises(StepConflictError) as caught:
            service.submit_liveness(
                app_id,
                LivenessSubmission(
                    challenge_id=challenge.challenge_id, completed_steps=challenge.steps
                ),
            )
        assert caught.value.code == "liveness_challenge_expired"
        assert repository.get(app_id).liveness is None

    def test_submitting_without_a_challenge(self, service, app_id):
        with pytest.raises(StepConflictError) as caught:
            service.submit_liveness(
                app_id, LivenessSubmission(challenge_id="nope", completed_steps=[])
            )
        assert caught.value.code == "liveness_challenge_invalid"

    def test_three_failures_go_to_a_person_and_close_the_step(self, service, app_id):
        for expected_attempts in (1, 2, 3):
            challenge = service.issue_liveness_challenge(app_id)
            outcome = service.submit_liveness(
                app_id,
                LivenessSubmission(challenge_id=challenge.challenge_id, completed_steps=[]),
            )
            assert outcome.attempts == expected_attempts
        assert outcome.needs_manual_review
        assert outcome.attempts_remaining == 0
        with pytest.raises(StepConflictError) as caught:
            service.issue_liveness_challenge(app_id)
        assert caught.value.code == "liveness_needs_review"

    def test_passed_check_is_final(self, service, app_id):
        challenge = service.issue_liveness_challenge(app_id)
        service.submit_liveness(
            app_id,
            LivenessSubmission(
                challenge_id=challenge.challenge_id, completed_steps=challenge.steps
            ),
        )
        with pytest.raises(StepConflictError) as caught:
            service.issue_liveness_challenge(app_id)
        assert caught.value.code == "liveness_already_passed"

    def test_challenges_are_unpredictable_across_applications(self, repository, clock):
        onboarding = make_onboarding(repository, clock=clock)
        service = make_service(repository, clock)
        orders = set()
        for _ in range(12):
            application_id = onboarding.start(None)[0].application_id
            orders.add(tuple(service.issue_liveness_challenge(application_id).steps))
        assert len(orders) > 1


class TestSubmittedApplicationsAreReadOnly:
    def test_every_verification_action_is_locked_after_submit(self, repository, clock, issuer):
        from tests.flows import verify_with_service

        onboarding = make_onboarding(repository, clock=clock)
        service = make_service(repository, clock, issuer)
        application_id = onboarding.start(None)[0].application_id
        onboarding.update(
            application_id,
            ApplicationFieldsUpdate(
                full_name="Asha Rao",
                employment_type="salaried",
                monthly_income="80000",
                requested_amount="400000",
                requested_tenure_months=36,
                loan_purpose="Home renovation",
            ),
        )
        verify_with_service(service, application_id)
        onboarding.submit(application_id, SubmitRequest(demo_acknowledged=True))

        with pytest.raises(ApplicationLockedError):
            service.submit_consent(application_id, typed("yes"))
        with pytest.raises(ApplicationLockedError):
            service.issue_liveness_challenge(application_id)
        with pytest.raises(ApplicationLockedError):
            service.start_video_session(application_id)
