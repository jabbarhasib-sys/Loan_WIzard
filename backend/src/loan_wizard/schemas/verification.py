"""Consent, video-session and liveness models (Slice 3).

``LivenessChallenge`` and ``LivenessResult`` are stored on the graph state. The
rest are HTTP contracts. The liveness provider in this slice is *simulated*: it
checks that the guided steps were reported in order, not that a live person
performed them, and its result is labelled that way everywhere.
"""

from __future__ import annotations

from typing import Annotated, ClassVar, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from loan_wizard.schemas.base import ResponseModel
from loan_wizard.schemas.enums import (
    ConsentStatus,
    InputMode,
    Language,
    LivenessStatus,
    LivenessStep,
)

LIVENESS_NOTICE = (
    "Simulated check. This demo does not analyse your video; it only checks the guided steps."
)

VerificationStep = Literal["consent", "liveness", "identity"]
MAX_SUBMITTED_STEPS = 10
Transcript = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# -- stored on GraphState ------------------------------------------------------


class LivenessChallenge(BaseModel):
    model_config = ConfigDict(frozen=True)

    challenge_id: str
    steps: tuple[LivenessStep, ...] = Field(min_length=1)
    issued_at: AwareDatetime
    expires_at: AwareDatetime


class LivenessResult(BaseModel):
    MAX_ATTEMPTS: ClassVar[int] = 3

    model_config = ConfigDict(frozen=True)

    status: LivenessStatus
    challenge_id: str
    provider: Literal["simulated"] = "simulated"
    attempts: int = Field(ge=1)
    completed_at: AwareDatetime

    @property
    def needs_manual_review(self) -> bool:
        """Still failing after the allowed retries goes to a human."""
        return self.status is LivenessStatus.FAILED and self.attempts >= self.MAX_ATTEMPTS


# -- HTTP contracts ------------------------------------------------------------


class ConsentScript(ResponseModel):
    language: Language
    script_version: str
    prompt_text: str
    max_attempts: int


class ConsentSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Language
    transcript: Transcript
    input_mode: InputMode
    # Required for voice (the recogniser's confidence); ignored for typed answers.
    asr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _voice_needs_confidence(self) -> Self:
        if self.input_mode is InputMode.VOICE and self.asr_confidence is None:
            raise ValueError("Voice answers must include the recogniser's confidence.")
        return self


class ConsentOutcome(ResponseModel):
    status: ConsentStatus
    attempts: int
    attempts_remaining: int
    needs_manual_review: bool
    message: str


class VideoSessionView(ResponseModel):
    server_url: str
    room_name: str
    participant_identity: str
    participant_token: str
    expires_at: AwareDatetime


class LivenessChallengeView(ResponseModel):
    challenge_id: str
    steps: list[LivenessStep]
    expires_at: AwareDatetime
    notice: str = LIVENESS_NOTICE


class LivenessSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str = Field(min_length=1, max_length=64)
    completed_steps: list[LivenessStep]

    @field_validator("completed_steps")
    @classmethod
    def _bounded(cls, steps: list[LivenessStep]) -> list[LivenessStep]:
        # Checked here rather than with max_length so the exported schema stays a
        # plain array (a maxItems bound turns into a fixed-length tuple in TypeScript).
        if len(steps) > MAX_SUBMITTED_STEPS:
            raise ValueError("Too many steps submitted.")
        return steps


class LivenessOutcome(ResponseModel):
    status: LivenessStatus
    attempts: int
    attempts_remaining: int
    needs_manual_review: bool
    message: str
    provider: Literal["simulated"] = "simulated"


class VerificationSummary(ResponseModel):
    consent_status: ConsentStatus | None = None
    liveness_status: LivenessStatus | None = None
    missing_steps: list[VerificationStep] = Field(default_factory=list)
