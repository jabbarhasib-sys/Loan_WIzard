from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Header, Request

from loan_wizard.onboarding import AdminDisabledError, AdminUnauthorizedError, OnboardingService
from loan_wizard.review import ReviewService
from loan_wizard.verification.service import VerificationService


def get_onboarding_service(request: Request) -> OnboardingService:
    service: OnboardingService = request.app.state.onboarding
    return service


def get_verification_service(request: Request) -> VerificationService:
    service: VerificationService = request.app.state.verification
    return service


def get_review_service(request: Request) -> ReviewService:
    service: ReviewService = request.app.state.review
    return service


def require_admin(
    request: Request,
    x_admin_token: Annotated[str | None, Header(alias="X-Admin-Token")] = None,
) -> None:
    """Admin routes do not exist unless a token is configured; then it must match."""
    configured: str | None = request.app.state.admin_token
    if not configured:
        raise AdminDisabledError
    supplied = (x_admin_token or "").encode()
    if not hmac.compare_digest(supplied, configured.encode()):
        raise AdminUnauthorizedError
