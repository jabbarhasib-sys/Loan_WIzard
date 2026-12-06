from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Response, status

from loan_wizard.api.deps import get_onboarding_service
from loan_wizard.onboarding import OnboardingService
from loan_wizard.schemas.onboarding import (
    ApiError,
    ApplicationFieldsUpdate,
    ApplicationView,
    SubmitRequest,
    SubmitResponse,
)

router = APIRouter(prefix="/applications", tags=["onboarding"])

Service = Annotated[OnboardingService, Depends(get_onboarding_service)]
ApplicationId = Annotated[str, Path(max_length=64)]
IdempotencyKey = Annotated[
    str | None,
    Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{1,128}$"),
]

_NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ApiError}}
_LOCKED = {status.HTTP_409_CONFLICT: {"model": ApiError}}


@router.post(
    "",
    response_model=ApplicationView,
    status_code=status.HTTP_201_CREATED,
    summary="Start a demo application",
    responses={status.HTTP_200_OK: {"model": ApplicationView}},
)
def start_application(
    service: Service, response: Response, idempotency_key: IdempotencyKey = None
) -> ApplicationView:
    """Create a draft. Repeating the same ``Idempotency-Key`` returns the same draft (200)."""
    view, created = service.start(idempotency_key)
    if not created:
        response.status_code = status.HTTP_200_OK
    return view


@router.get(
    "/{application_id}",
    response_model=ApplicationView,
    summary="Read an application",
    responses=_NOT_FOUND,
)
def get_application(application_id: ApplicationId, service: Service) -> ApplicationView:
    return service.get(application_id)


@router.patch(
    "/{application_id}",
    response_model=ApplicationView,
    summary="Save or correct fields",
    responses=_NOT_FOUND | _LOCKED,
)
def update_application(
    application_id: ApplicationId, update: ApplicationFieldsUpdate, service: Service
) -> ApplicationView:
    return service.update(application_id, update)


@router.post(
    "/{application_id}/submit",
    response_model=SubmitResponse,
    summary="Submit for review (no decision is made)",
    responses=_NOT_FOUND | _LOCKED,
)
def submit_application(
    application_id: ApplicationId, request: SubmitRequest, service: Service
) -> SubmitResponse:
    return service.submit(application_id, request)
