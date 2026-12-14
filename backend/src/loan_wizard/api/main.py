from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from loan_wizard import __version__
from loan_wizard.api.admin import router as admin_router
from loan_wizard.api.applications import router as applications_router
from loan_wizard.api.errors import register_error_handlers
from loan_wizard.api.verification import router as verification_router
from loan_wizard.auth import SecurityHeadersMiddleware, validate_production_config
from loan_wizard.config import Settings
from loan_wizard.observability import (
    ObservabilityMiddleware,
    liveness_probe,
    readiness_probe,
    setup_structured_logging,
)
from loan_wizard.onboarding import InMemoryApplicationRepository, OnboardingService
from loan_wizard.onboarding.pipeline import SubmissionPipeline
from loan_wizard.onboarding.repository import ApplicationRepository
from loan_wizard.repository_sql import SqlAlchemyApplicationRepository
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

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    if settings.environment != "test":
        setup_structured_logging()

    # Fail fast in non-local/non-test environments when required prod config is missing.
    validate_production_config(settings)

    # Fail fast: a malformed policy file must stop the service from booting.
    engine = RulesEngine.from_yaml(settings.rules_path)
    app.state.engine = engine
    app.state.admin_token = _admin_token(settings)

    repository: ApplicationRepository
    if settings.environment != "test" and not settings.database_url.startswith("sqlite"):
        try:
            repository = SqlAlchemyApplicationRepository(settings)
        except Exception as exc:
            if settings.environment != "local":
                raise
            logger.warning(
                "Postgres unavailable in local mode (%s); falling back to in-memory repository",
                exc,
            )
            repository = InMemoryApplicationRepository()
    else:
        repository = InMemoryApplicationRepository()

    app.state.repository = repository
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
    try:
        yield
    finally:
        close_fn = getattr(repository, "close", None)
        if callable(close_fn):
            close_fn()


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

app.add_middleware(ObservabilityMiddleware)
app.add_middleware(SecurityHeadersMiddleware, enabled=True)


@app.get("/health/live", summary="Liveness probe")
async def health_live() -> dict[str, str]:
    return await liveness_probe()


@app.get("/health/ready", summary="Readiness probe")
async def health_ready(request: Request) -> JSONResponse:
    ready, payload = await readiness_probe(request.app)
    code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=payload)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/policy")
def policy(request: Request) -> dict[str, object]:
    engine: RulesEngine = request.app.state.engine
    return {"rules_version": engine.rules_version, "rule_ids": engine.rule_ids}
