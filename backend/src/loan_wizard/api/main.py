from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from loan_wizard import __version__
from loan_wizard.api.admin import router as admin_router
from loan_wizard.api.applications import router as applications_router
from loan_wizard.api.errors import register_error_handlers
from loan_wizard.api.verification import router as verification_router
from loan_wizard.config import Settings
from loan_wizard.onboarding import InMemoryApplicationRepository, OnboardingService
from loan_wizard.onboarding.pipeline import SubmissionPipeline
from loan_wizard.review import ReviewService
from loan_wizard.rules import RulesEngine
from loan_wizard.verification import (
    LiveKitTokenIssuer,
    RuleBasedConsentClassifier,
    SimulatedLivenessChecker,
)
from loan_wizard.verification.service import VerificationService
from loan_wizard.verification.simulated import (
    SimulatedBureauProvider,
    SimulatedFaceMatchProvider,
    SimulatedIdentityProvider,
    SimulatedIncomeProvider,
    SimulatedSignalProvider,
)
from loan_wizard.verification.toolset import VerificationToolset


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    # Fail fast: a malformed policy file must stop the service from booting.
    engine = RulesEngine.from_yaml(settings.rules_path)
    app.state.engine = engine
    app.state.admin_token = _admin_token(settings)
    # Demo storage; swap for a Postgres repository without touching the service.
    repository = InMemoryApplicationRepository()
    toolset = VerificationToolset(
        identity=SimulatedIdentityProvider(),
        face=SimulatedFaceMatchProvider(),
        bureau=SimulatedBureauProvider(),
        income=SimulatedIncomeProvider(),
        signals=SimulatedSignalProvider(),
    )
    app.state.onboarding = OnboardingService(repository, SubmissionPipeline(toolset, engine))
    app.state.review = ReviewService(repository, engine)
    app.state.verification = VerificationService(
        repository,
        classifier=RuleBasedConsentClassifier(),
        liveness_checker=SimulatedLivenessChecker(),
        token_issuer=_token_issuer(settings),
    )
    yield


MIN_ADMIN_TOKEN_LENGTH = 16


def _admin_token(settings: Settings) -> str | None:
    """None disables /admin. A set but short token is a configuration error."""
    if settings.admin_token is None:
        return None
    token = settings.admin_token.get_secret_value()
    if not token:
        return None
    if len(token) < MIN_ADMIN_TOKEN_LENGTH:
        raise ValueError(f"LW_ADMIN_TOKEN must be at least {MIN_ADMIN_TOKEN_LENGTH} characters")
    return token


def _token_issuer(settings: Settings) -> LiveKitTokenIssuer | None:
    """Built only when all three LiveKit settings are present; otherwise video is off."""
    if not settings.video_configured:
        return None
    assert settings.livekit_url and settings.livekit_api_key and settings.livekit_api_secret
    return LiveKitTokenIssuer(
        settings.livekit_url,
        settings.livekit_api_key.get_secret_value(),
        settings.livekit_api_secret.get_secret_value(),
    )


app = FastAPI(title="Loan Wizard", version=__version__, lifespan=lifespan)
register_error_handlers(app)
app.include_router(applications_router)
app.include_router(verification_router)
app.include_router(admin_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/policy")
def policy(request: Request) -> dict[str, object]:
    engine: RulesEngine = request.app.state.engine
    return {"rules_version": engine.rules_version, "rule_ids": engine.rule_ids}
