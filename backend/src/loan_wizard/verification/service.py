from __future__ import annotations

import random
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from loan_wizard.onboarding.errors import StepConflictError, VideoNotConfiguredError
from loan_wizard.onboarding.guards import require_editable
from loan_wizard.onboarding.repository import ApplicationRepository
from loan_wizard.schemas import (
    ConsentResult,
    ConsentStatus,
    GraphState,
    InputMode,
    Language,
    LivenessResult,
    LivenessStatus,
)
from loan_wizard.schemas.identity import (
    IdentitySubmission,
    IdentitySummary,
    claim_from_submission,
    summary_from_claim,
)
from loan_wizard.schemas.verification import (
    ConsentOutcome,
    ConsentScript,
    ConsentSubmission,
    LivenessChallengeView,
    LivenessOutcome,
    LivenessSubmission,
    VideoSessionView,
)
from loan_wizard.verification import consent_scripts, liveness, video
from loan_wizard.verification.consent_classifier import ConsentClassifier
from loan_wizard.verification.liveness import LivenessChecker
from loan_wizard.verification.video import VideoTokenIssuer

COMPONENT = "verification"

# Below this recogniser confidence a transcript is not trusted, whatever it says.
MIN_ASR_CONFIDENCE = 0.6


def _utc_now() -> datetime:
    return datetime.now(UTC)


class VerificationService:
    """Consent, video session and liveness use cases for one application."""

    def __init__(
        self,
        repository: ApplicationRepository,
        classifier: ConsentClassifier,
        liveness_checker: LivenessChecker,
        token_issuer: VideoTokenIssuer | None = None,
        clock: Callable[[], datetime] = _utc_now,
        challenge_id_factory: Callable[[], str] = lambda: uuid4().hex,
        rng: random.Random | None = None,
    ) -> None:
        self._repository = repository
        self._classifier = classifier
        self._checker = liveness_checker
        self._token_issuer = token_issuer
        self._clock = clock
        self._challenge_id = challenge_id_factory
        self._rng = rng or random.SystemRandom()

    # -- consent ---------------------------------------------------------------

    def consent_script(self, application_id: str, language: Language) -> ConsentScript:
        self._repository.get(application_id)  # 404 for unknown applications
        return consent_scripts.get_script(language)

    def submit_consent(self, application_id: str, submission: ConsentSubmission) -> ConsentOutcome:
        def change(state: GraphState) -> GraphState:
            require_editable(state)
            prior = state.consent
            if prior is not None and prior.status in {ConsentStatus.GRANTED, ConsentStatus.DENIED}:
                raise StepConflictError(
                    "consent_already_recorded", "Your consent answer has already been recorded."
                )
            if prior is not None and prior.needs_manual_review:
                raise StepConflictError(
                    "consent_needs_review",
                    "We could not confirm your consent. A person needs to follow up.",
                )

            typed = submission.input_mode is InputMode.TEXT
            confidence = 1.0 if typed else float(submission.asr_confidence or 0.0)
            if confidence < MIN_ASR_CONFIDENCE:
                status = ConsentStatus.UNCLEAR
            else:
                status = self._classifier.classify(submission.transcript, submission.language)

            result = ConsentResult(
                status=status,
                language=submission.language,
                input_mode=submission.input_mode,
                script_version=consent_scripts.SCRIPT_VERSION,
                classifier_version=self._classifier.version,
                attempts=(prior.attempts if prior else 0) + 1,
                transcript_segment=submission.transcript,
                asr_confidence=confidence,
                captured_at=self._clock(),
            )
            return state.model_copy(update={"consent": result}).with_event(
                at=result.captured_at, component=COMPONENT, event=f"consent_{status.value}"
            )

        consent = self._repository.mutate(application_id, change).consent
        assert consent is not None
        remaining = max(0, ConsentResult.MAX_ATTEMPTS - consent.attempts)
        return ConsentOutcome(
            status=consent.status,
            attempts=consent.attempts,
            attempts_remaining=remaining if consent.status is ConsentStatus.UNCLEAR else 0,
            needs_manual_review=consent.needs_manual_review,
            message=self._consent_message(consent),
        )

    @staticmethod
    def _consent_message(consent: ConsentResult) -> str:
        if consent.status is ConsentStatus.GRANTED:
            return "Thanks. Your consent is recorded."
        if consent.status is ConsentStatus.DENIED:
            return "You declined, so this application cannot continue."
        if consent.needs_manual_review:
            return "We still could not confirm your consent. A person will need to follow up."
        if consent.asr_confidence < MIN_ASR_CONFIDENCE:
            return "We could not hear that clearly. Try again, or type your answer."
        return "We could not tell whether you agreed. Please answer yes or no."

    # -- identity ----------------------------------------------------------------

    def submit_identity(
        self, application_id: str, submission: IdentitySubmission
    ) -> IdentitySummary:
        claim = claim_from_submission(submission)  # the full numbers end here

        def change(state: GraphState) -> GraphState:
            require_editable(state)
            # New details invalidate any earlier verification run.
            return state.model_copy(update={"identity": claim, "verification": None}).with_event(
                at=self._clock(), component=COMPONENT, event="identity_submitted"
            )

        self._repository.mutate(application_id, change)
        return summary_from_claim(claim)

    # -- video session ---------------------------------------------------------

    def start_video_session(self, application_id: str) -> VideoSessionView:
        if self._token_issuer is None:
            raise VideoNotConfiguredError
        issuer = self._token_issuer
        now = self._clock()

        def change(state: GraphState) -> GraphState:
            require_editable(state)
            return state.with_event(at=now, component=COMPONENT, event="video_session_started")

        self._repository.mutate(application_id, change)
        identity = video.participant_identity(application_id)
        room = video.room_name(application_id)
        return VideoSessionView(
            server_url=issuer.server_url,
            room_name=room,
            participant_identity=identity,
            participant_token=issuer.issue(room, identity, video.TOKEN_TTL),
            expires_at=now + video.TOKEN_TTL,
        )

    # -- liveness --------------------------------------------------------------

    def issue_liveness_challenge(self, application_id: str) -> LivenessChallengeView:
        def change(state: GraphState) -> GraphState:
            require_editable(state)
            self._require_liveness_open(state.liveness)
            now = self._clock()
            challenge = liveness.new_challenge(now, self._challenge_id(), self._rng)
            return state.model_copy(update={"liveness_challenge": challenge}).with_event(
                at=now, component=COMPONENT, event="liveness_challenge_issued"
            )

        challenge = self._repository.mutate(application_id, change).liveness_challenge
        assert challenge is not None
        return LivenessChallengeView(
            challenge_id=challenge.challenge_id,
            steps=list(challenge.steps),
            expires_at=challenge.expires_at,
        )

    def submit_liveness(
        self, application_id: str, submission: LivenessSubmission
    ) -> LivenessOutcome:
        def change(state: GraphState) -> GraphState:
            require_editable(state)
            self._require_liveness_open(state.liveness)
            challenge = state.liveness_challenge
            if challenge is None or challenge.challenge_id != submission.challenge_id:
                raise StepConflictError(
                    "liveness_challenge_invalid",
                    "That challenge is not active. Start a new one.",
                )
            now = self._clock()
            if now > challenge.expires_at:
                raise StepConflictError(
                    "liveness_challenge_expired", "That challenge expired. Start a new one."
                )
            status = self._checker.check(challenge, submission.completed_steps)
            result = LivenessResult(
                status=status,
                challenge_id=challenge.challenge_id,
                provider=self._checker.provider,
                attempts=(state.liveness.attempts if state.liveness else 0) + 1,
                completed_at=now,
            )
            # Single use: a challenge can never be replayed.
            return state.model_copy(
                update={"liveness": result, "liveness_challenge": None}
            ).with_event(at=now, component=COMPONENT, event=f"liveness_{status.value}")

        result = self._repository.mutate(application_id, change).liveness
        assert result is not None
        retry_left = result.status is LivenessStatus.FAILED and not result.needs_manual_review
        return LivenessOutcome(
            status=result.status,
            attempts=result.attempts,
            attempts_remaining=(LivenessResult.MAX_ATTEMPTS - result.attempts) if retry_left else 0,
            needs_manual_review=result.needs_manual_review,
            message=self._liveness_message(result),
            provider=result.provider,
        )

    @staticmethod
    def _require_liveness_open(current: LivenessResult | None) -> None:
        if current is None:
            return
        if current.status is LivenessStatus.PASSED:
            raise StepConflictError(
                "liveness_already_passed", "The liveness check is already complete."
            )
        if current.needs_manual_review:
            raise StepConflictError(
                "liveness_needs_review",
                "The liveness check did not pass. A person needs to follow up.",
            )

    @staticmethod
    def _liveness_message(result: LivenessResult) -> str:
        if result.status is LivenessStatus.PASSED:
            return "Check complete."
        if result.needs_manual_review:
            return "The check did not pass after three tries. A person will need to follow up."
        return "The steps did not match. Start a new challenge and try again."
