"""Structured logging, metrics, tracing, and health checks."""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

PII_PATTERNS = [
    re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),  # PAN number
    re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"),  # Aadhaar number
    re.compile(r"\b\d{10}\b"),  # Phone numbers / 10-digit IDs
]

SENSITIVE_KEYS = {
    "full_name",
    "date_of_birth",
    "pan",
    "aadhaar",
    "transcript",
    "authorization",
    "x-admin-token",
    "password",
    "secret",
    "income",
}


def scrub_pii(value: Any) -> Any:
    """Recursively scrub PII from dictionaries, lists, and strings."""
    if isinstance(value, dict):
        cleaned: dict[Any, Any] = {}
        for k, v in value.items():
            if any(sk in str(k).lower() for sk in SENSITIVE_KEYS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = scrub_pii(v)
        return cleaned
    if isinstance(value, list):
        return [scrub_pii(item) for item in value]
    if isinstance(value, str):
        text = value
        for pattern in PII_PATTERNS:
            text = pattern.sub("[REDACTED]", text)
        return text
    return value


class JsonFormatter(logging.Formatter):
    """Format log records as structured JSON with PII scrubbing."""

    def format(self, record: logging.LogRecord) -> str:
        log_data: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_pii(record.getMessage()),
        }
        if hasattr(record, "request_id"):
            log_data["request_id"] = record.request_id
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_data)


def setup_structured_logging() -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root_logger.handlers = [handler]


async def liveness_probe() -> dict[str, str]:
    """Basic liveness check confirming the service process is running."""
    return {"status": "alive", "timestamp": datetime.now(UTC).isoformat()}


async def readiness_probe(app: FastAPI) -> tuple[bool, dict[str, Any]]:
    """Readiness check verifying rules engine and configured persistence."""
    checks: dict[str, str] = {}
    ready = True

    engine = getattr(app.state, "engine", None)
    if engine is not None:
        checks["rules_engine"] = "ok"
    else:
        checks["rules_engine"] = "not_initialized"
        ready = False

    repository = getattr(app.state, "repository", None)
    if repository is not None and hasattr(repository, "ping"):
        try:
            repository.ping()
            checks["database"] = "ok"
        except Exception as exc:
            checks["database"] = f"error: {exc}"
            ready = False
    else:
        checks["database"] = "in_memory"

    return ready, {"status": "ready" if ready else "degraded", "checks": checks}


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Response:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id

        start_time = time.time()
        response: Response = await call_next(request)
        duration = time.time() - start_time

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time"] = f"{duration:.4f}s"
        return response
