from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from loan_wizard.api.deps import get_review_service, require_admin
from loan_wizard.review import ReviewService
from loan_wizard.schemas.admin import CaseDetail, CaseList, DecisionRequest, QueueFilter
from loan_wizard.schemas.onboarding import ApiError

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses={401: {"model": ApiError}, 404: {"model": ApiError}},
)

Service = Annotated[ReviewService, Depends(get_review_service)]


@router.get("/cases", response_model=CaseList, summary="Review queue")
def list_cases(
    service: Service,
    queue: Annotated[QueueFilter, Query(alias="status")] = QueueFilter.MANUAL_REVIEW,
) -> CaseList:
    return service.list_cases(queue)


@router.get("/cases/{case_id}", response_model=CaseDetail, summary="Case detail")
def get_case(case_id: Annotated[str, Path(max_length=80)], service: Service) -> CaseDetail:
    return service.get_case(case_id)


@router.post(
    "/cases/{case_id}/decision",
    response_model=CaseDetail,
    summary="Record the human decision (single use)",
    responses={409: {"model": ApiError}, 422: {"model": ApiError}},
)
def decide(
    case_id: Annotated[str, Path(max_length=80)],
    request: DecisionRequest,
    service: Service,
) -> CaseDetail:
    return service.decide(case_id, request)
