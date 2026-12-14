from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from loan_wizard.api.deps import get_onboarding_service, get_verification_service
from loan_wizard.onboarding import OnboardingService
from loan_wizard.schemas import Language
from loan_wizard.schemas.identity import IdentitySubmission
from loan_wizard.schemas.onboarding import ApiError, ApplicationView
from loan_wizard.schemas.verification import (
    ConsentOutcome,
    ConsentScript,
    ConsentSubmission,
    LivenessChallengeView,
    LivenessOutcome,
    LivenessSubmission,
    VideoSessionView,
)
from loan_wizard.verification.service import VerificationService

router = APIRouter(prefix="/applications/{application_id}", tags=["verification"])

Service = Annotated[VerificationService, Depends(get_verification_service)]
ApplicationId = Annotated[str, Path(max_length=64)]

_ERRORS = {
    status.HTTP_404_NOT_FOUND: {"model": ApiError},
    status.HTTP_409_CONFLICT: {"model": ApiError},
}


@router.get("/consent/script", response_model=ConsentScript, responses=_ERRORS)
def get_consent_script(
    application_id: ApplicationId, service: Service, language: Language = Language.ENGLISH
) -> ConsentScript:
    """The exact wording the applicant is asked to answer."""
    return service.consent_script(application_id, language)


@router.post("/consent", response_model=ConsentOutcome, responses=_ERRORS)
def submit_consent(
    application_id: ApplicationId, submission: ConsentSubmission, service: Service
) -> ConsentOutcome:
    """Classify a spoken or typed answer as yes, no or unclear."""
    return service.submit_consent(application_id, submission)


@router.post(
    "/video-session",
    response_model=VideoSessionView,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS | {status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ApiError}},
)
def start_video_session(application_id: ApplicationId, service: Service) -> VideoSessionView:
    """A short-lived token for one LiveKit room. 503 when LiveKit is not configured."""
    return service.start_video_session(application_id)


@router.post(
    "/liveness/challenge",
    response_model=LivenessChallengeView,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
)
def issue_liveness_challenge(
    application_id: ApplicationId, service: Service
) -> LivenessChallengeView:
    """Simulated check: issues guided steps; no video is analysed."""
    return service.issue_liveness_challenge(application_id)


@router.post("/liveness/result", response_model=LivenessOutcome, responses=_ERRORS)
def submit_liveness_result(
    application_id: ApplicationId, submission: LivenessSubmission, service: Service
) -> LivenessOutcome:
    return service.submit_liveness(application_id, submission)


@router.put("/identity", response_model=ApplicationView, responses=_ERRORS)
def submit_identity(
    application_id: ApplicationId,
    submission: IdentitySubmission,
    verification: Service,
    onboarding: Annotated[OnboardingService, Depends(get_onboarding_service)],
) -> ApplicationView:
    """Synthetic PAN, Aadhaar, date of birth and state. Full numbers are never stored."""
    verification.submit_identity(application_id, submission)
    return onboarding.get(application_id)
