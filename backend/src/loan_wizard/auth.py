"""Authentication, authorization, rate limiting, and security headers."""

from __future__ import annotations

import os
import secrets
import time
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from fastapi import Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware

from loan_wizard.config import Settings as AppSettings


class TokenPayload(BaseModel):
    sub: str
    type: str
    exp: int
    iat: int
    scopes: list[str] = []


@dataclass
class ApplicantIdentity:
    application_id: str
    scopes: list[str]


@dataclass
class ReviewerIdentity:
    reviewer_id: str
    role: str
    scopes: list[str]


def create_token(payload: dict[str, Any], secret: bytes, algorithm: str = "HS256") -> str:
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_token(token: str, secret: bytes, algorithm: str = "HS256") -> dict[str, Any]:
    return jwt.decode(token, secret, algorithms=[algorithm])


def _require_secret(secret_value: Any, name: str) -> bytes:
    if secret_value is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{name} is not configured",
        )
    return secret_value.get_secret_value().encode()


def create_applicant_token(application_id: str, settings: AppSettings) -> str:
    now = int(time.time())
    payload = {
        "sub": application_id,
        "type": "applicant",
        "iat": now,
        "exp": now + 60 * 24 * 7 * 60,  # 1 week
        "scopes": ["read", "write"],
    }
    return create_token(payload, _require_secret(settings.jwt_secret, "LW_JWT_SECRET"), "HS256")


def create_reviewer_token(reviewer_id: str, role: str, settings: AppSettings) -> str:
    now = int(time.time())
    scopes = ["read"]
    if role in ("supervisor", "admin"):
        scopes.append("write")
    if role == "admin":
        scopes.append("manage_users")
    payload = {
        "sub": reviewer_id,
        "type": "admin",
        "role": role,
        "iat": now,
        "exp": now + 60 * 8 * 60,  # 8 hours
        "scopes": scopes,
    }
    return create_token(
        payload, _require_secret(settings.admin_jwt_secret, "LW_ADMIN_JWT_SECRET"), "HS256"
    )


def verify_applicant_token(token: str, settings: AppSettings) -> ApplicantIdentity:
    secret = _require_secret(settings.jwt_secret, "LW_JWT_SECRET")
    try:
        payload = decode_token(token, secret, "HS256")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
    if payload.get("type") != "applicant":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return ApplicantIdentity(application_id=payload["sub"], scopes=payload.get("scopes", []))


def verify_reviewer_token(token: str, settings: AppSettings) -> ReviewerIdentity:
    secret = _require_secret(settings.admin_jwt_secret, "LW_ADMIN_JWT_SECRET")
    try:
        payload = decode_token(token, secret, "HS256")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc
    if payload.get("type") != "admin":
        raise HTTPException(status_code=401, detail="Invalid token type")
    return ReviewerIdentity(
        reviewer_id=payload["sub"],
        role=payload.get("role", "reviewer"),
        scopes=payload.get("scopes", []),
    )


def get_app_settings() -> AppSettings:
    return AppSettings()


async def get_current_applicant(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    settings: Annotated[AppSettings, Depends(get_app_settings)] = ...,  # type: ignore[assignment]
) -> ApplicantIdentity:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_applicant_token(authorization[7:], settings)


async def get_current_reviewer(
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    settings: Annotated[AppSettings, Depends(get_app_settings)] = ...,  # type: ignore[assignment]
) -> ReviewerIdentity:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_reviewer_token(authorization[7:], settings)


def require_applicant_ownership(
    application_id: str,
    applicant: Annotated[ApplicantIdentity, Depends(get_current_applicant)],
) -> ApplicantIdentity:
    if applicant.application_id != application_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this application",
        )
    return applicant


def require_reviewer_role(required_roles: list[str]):
    def checker(
        reviewer: Annotated[ReviewerIdentity, Depends(get_current_reviewer)],
    ) -> ReviewerIdentity:
        if reviewer.role not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires one of roles: {required_roles}",
            )
        return reviewer

    return checker


class RateLimiter:
    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._pool: Any = None

    async def _get_pool(self) -> Any:
        if self._pool is None:
            import redis.asyncio as redis

            self._pool = redis.ConnectionPool.from_url(self.redis_url, decode_responses=True)
        return self._pool

    async def check_rate_limit(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, dict[str, str]]:
        """Returns (allowed, headers_dict)."""
        import redis.asyncio as redis

        pool = await self._get_pool()
        client = redis.Redis(connection_pool=pool)

        now = int(time.time())
        window_start = now - window_seconds

        pipe = client.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zcard(key)
        pipe.zadd(key, {f"{now}-{secrets.token_hex(4)}": now})
        pipe.expire(key, window_seconds + 1)
        results = await pipe.execute()

        current_count = int(results[1])
        allowed = current_count < limit

        headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(max(0, limit - current_count - (1 if allowed else 0))),
            "X-RateLimit-Reset": str(now + window_seconds),
        }
        return allowed, headers

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.disconnect()
            self._pool = None


_rate_limiter: RateLimiter | None = None


def get_rate_limiter(
    settings: Annotated[AppSettings, Depends(get_app_settings)],
) -> RateLimiter | None:
    global _rate_limiter
    if _rate_limiter is None and settings.redis_url:
        _rate_limiter = RateLimiter(settings.redis_url)
    return _rate_limiter


async def rate_limit_dependency(
    request: Request,
    response: Response,
    limiter: Annotated[RateLimiter | None, Depends(get_rate_limiter)],
) -> None:
    if limiter is None:
        return

    client_host = request.client.host if request.client else "unknown"
    path = request.url.path
    if path.startswith("/applications") and request.method == "POST":
        key = f"ratelimit:applications:{client_host}"
        limit, window = 10, 60
    elif path.startswith("/applications/") and "/submit" in path:
        key = f"ratelimit:submit:{client_host}"
        limit, window = 5, 300
    elif path.startswith("/admin/"):
        key = f"ratelimit:admin:{client_host}"
        limit, window = 100, 60
    else:
        return

    allowed, headers = await limiter.check_rate_limit(key, limit, window)
    for k, v in headers.items():
        response.headers[k] = v

    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers=headers,
        )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, enabled: bool = True) -> None:
        super().__init__(app)
        self.enabled = enabled

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)

        if self.enabled:
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            proto = request.headers.get("x-forwarded-proto", request.url.scheme)
            if proto == "https":
                response.headers["Strict-Transport-Security"] = (
                    "max-age=31536000; includeSubDomains"
                )
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "font-src 'self'; "
                "connect-src 'self' wss:; "
                "frame-ancestors 'none'; "
                "base-uri 'self'; "
                "form-action 'self'"
            )

        return response


def validate_production_config(settings: AppSettings) -> None:
    """Fail fast on missing production configuration."""
    env = os.getenv("ENVIRONMENT") or settings.environment
    if env not in {"local", "test"}:
        if not settings.jwt_secret:
            raise RuntimeError("LW_JWT_SECRET must be set in production")
        if not settings.admin_jwt_secret:
            raise RuntimeError("LW_ADMIN_JWT_SECRET must be set in production")
        if settings.redis_url == "redis://localhost:6379/0":
            raise RuntimeError("LW_REDIS_URL must be configured for production")
